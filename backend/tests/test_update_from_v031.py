"""A data folder of v0.3.1 in this version: copies that were begun there are continued when they are right, never destroyed when not."""
import hashlib
import json
import os
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from dfc import api, db, engines, imaging, jobs, services

c = TestClient(api.app, base_url="http://127.0.0.1", raise_server_exceptions=False)
SIZE = 400 * 512
ddrescue = pytest.mark.skipif(not engines.detect("ddrescue")["available"], reason="ddrescue not installed")


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


@pytest.fixture
def case(tmp_path):
    src = tmp_path / "src.img"
    src.write_bytes(os.urandom(SIZE))
    cid = c.post("/api/cases", json={"name": "from v0.3.1"}).json()["id"]
    r = c.post(f"/api/cases/{cid}/evidence", json={"path": str(src)}).json()
    jobs.wait(r["hash_job"])
    old = services.case_dir(cid) / "images" / f"ev{r['id']}.dd"  # v0.3.1: this name for both engines
    old.parent.mkdir(parents=True)
    return cid, r["id"], src, old


def copy(cid, eid, engine=None):
    j = jobs.wait(c.post("/api/jobs", json={"kind": "image", "case_id": cid, "params": {"evidence_id": eid, "engine": engine}}).json()["id"])
    assert j["status"] == "done", j
    return j["result"]


def old_dfc_copy(old, data, phase, rows):
    old.write_bytes(data)
    old.with_name(old.name + ".map.json").write_text(json.dumps({"size": SIZE, "phase": phase, "map": rows}))


def test_a_stopped_copy_is_continued_in_its_file(case):
    cid, eid, src, old = case
    old_dfc_copy(old, src.read_bytes()[:65536] + bytes(SIZE - 65536), 1, [[0, 65536, "+"], [65536, SIZE, "?"]])
    r = copy(cid, eid)
    assert r["dest"] == str(old) and r["sha256"] == sha(src) == sha(old)


def test_a_finished_copy_is_compared_once_and_then_known(case):
    cid, eid, src, old = case
    old_dfc_copy(old, src.read_bytes(), 3, [[0, SIZE, "+"]])
    before = old.stat().st_mtime_ns
    assert copy(cid, eid)["dest"] == str(old) and old.stat().st_mtime_ns == before
    assert json.loads(old.with_name(old.name + ".map.json").read_text())["source"]["path"] == str(src)


@pytest.mark.parametrize("phase, rows", [(1, [[0, 131072, "+"], [131072, SIZE, "?"]]), (3, [[0, SIZE, "+"]])], ids=["stopped", "finished"])
def test_a_copy_with_a_gap_that_was_reported_as_read_is_made_anew(case, phase, rows):
    """v0.3.1 took a short read for a complete one: zeros that its map calls copied. Asking for the copy again must give a right
    one without a file name to choose (the screen has none), and must leave the old file for comparison."""
    cid, eid, src, old = case
    wrong = bytearray(src.read_bytes())
    wrong[60_000:65_536] = bytes(5_536)
    old_dfc_copy(old, bytes(wrong), phase, rows)
    before = sha(old)
    r = copy(cid, eid)
    assert r["dest"] == str(old.with_name(f"ev{eid}.dfc.dd")) and r["sha256"] == sha(src) and sha(old) == before
    assert copy(cid, eid)["dest"] == r["dest"]  # from now on this one


@ddrescue
def test_an_interrupted_ddrescue_copy_is_continued_in_its_file(case):
    cid, eid, src, old = case
    old.write_bytes(src.read_bytes()[:102_400])
    old.with_name(old.name + ".ddrescue.map").write_text("# Mapfile. Created by GNU ddrescue\n0x00019000     ?               1\n"
                                                         "0x00000000  0x00019000  +\n0x00019000  0x00019000  ?\n")
    r = copy(cid, eid, "ddrescue")
    assert r["dest"] == str(old) and r["sha256"] == sha(src) and r["bad_bytes"] == 0
    assert copy(cid, eid, "ddrescue")["dest"] == str(old)
    assert copy(cid, eid)["dest"] == str(old.with_name(f"ev{eid}.dfc.dd")) and sha(old) == sha(src)  # the other engine keeps off


@ddrescue
def test_a_ddrescue_copy_is_continued_on_a_disk_that_got_worse(case, monkeypatch):
    """ddrescue never took a short read for a complete one. A place that can no longer be read is no reason to give up a good copy."""
    cid, eid, src, old = case
    old.write_bytes(src.read_bytes()[:102_400])
    old.with_name(old.name + ".ddrescue.map").write_text("0x00019000 ? 1\n0x00000000 0x00019000 +\n0x00019000 0x00019000 ?\n")
    real = imaging.FileReader.pread

    def pread(self, off, n):
        if off < 5_000 < off + n:
            raise OSError(5, "I/O error")
        return real(self, off, n)
    monkeypatch.setattr(imaging.FileReader, "pread", pread)
    r = copy(cid, eid, "ddrescue")
    assert r["dest"] == str(old) and r["sha256"] == sha(src)


@ddrescue
def test_a_file_that_both_engines_wrote_to_is_left_alone(case):
    cid, eid, src, old = case
    old_dfc_copy(old, b"\1" * SIZE, 3, [[0, SIZE, "+"]])
    old.with_name(old.name + ".ddrescue.map").write_text(f"0x0 +\n0x0 {SIZE:#x} +\n")
    names = {Path(copy(cid, eid, e)["dest"]).name for e in (None, "ddrescue")}
    assert names == {f"ev{eid}.dfc.dd", f"ev{eid}.ddrescue.dd"} and old.read_bytes() == b"\1" * SIZE
    assert all(sha(old.with_name(n)) == sha(src) for n in names)


def test_errors_that_v031_stored_without_showing_them_are_counted(case):
    cid, eid, *_ = case
    result = {"partitions": [{"fs": "NTFS", "offset": 0, "windows": {"errors": ["/A.LNK: damaged"], "lnk": []}}]}
    jid = db.ex("INSERT INTO jobs(case_id, kind, params, status, result) VALUES(?,'artifacts',?,'done',?)", (cid, json.dumps({"evidence_id": eid}), json.dumps(result)))
    assert c.get(f"/api/jobs/{jid}").json()["gaps"] == 1
    assert "/A.LNK: damaged" in c.get(f"/api/cases/{cid}/report.html").text
