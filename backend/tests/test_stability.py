"""Regression tests for the 2026-12 stability review: honest job/integrity state and clear input errors."""
import os
import shutil
import sqlite3
import threading
import time

import pytest
from fastapi.testclient import TestClient

from dfc import api, config, db, jobs, services

c = TestClient(api.app, base_url="http://127.0.0.1", raise_server_exceptions=False)


def _case():
    return c.post("/api/cases", json={"name": "stability"}).json()["id"]


def _sample(name, size=1 << 20):
    p = config.DATA_DIR / "samples" / name
    p.parent.mkdir(parents=True, exist_ok=True)
    with open(p, "wb") as f:
        f.truncate(size)  # sparse: big but cheap
    return p


def _ev(cid, path):
    r = c.post(f"/api/cases/{cid}/evidence", json={"path": str(path)})
    assert r.status_code == 200, r.text
    return r.json()


def test_reverify_that_cannot_read_is_not_shown_as_match():
    cid = _case()
    p = _sample("gone.dd")
    r = _ev(cid, p)
    assert jobs.wait(r["hash_job"])["status"] == "done"
    p.unlink()
    v = jobs.wait(c.post(f"/api/evidence/{r['id']}/verify").json()["job"])
    assert v["status"] == "failed"
    e = c.get(f"/api/evidence/{r['id']}").json()
    assert e["verify_ok"] is None                      # not "match" any more
    assert e["custody"][-1]["action"] == "verify failed"
    rep = c.get(f"/api/cases/{cid}/report.html").text
    assert "확인 못 함" in rep and ">OK<" not in rep


def test_stop_really_stops_hashing_and_records_nothing():
    cid = _case()
    p = _sample("big.dd", 3 << 30)
    r = _ev(cid, p)
    time.sleep(0.3)
    assert c.post(f"/api/jobs/{r['hash_job']}/cancel").status_code == 200
    j = jobs.wait(r["hash_job"])
    assert j["status"] == "cancelled"
    e = c.get(f"/api/evidence/{r['id']}").json()
    assert e["sha256"] is None and [x["action"] for x in e["custody"]] == ["acquire/register"]


def test_stop_is_refused_for_a_job_that_cannot_stop():
    jobs.KINDS["_slow"] = lambda params, ctx: (time.sleep(0.6), ({}, {}))[1]
    try:
        jid = jobs.submit("_slow", {})
        assert jobs.get(jid)["cancellable"] is False
        assert c.post(f"/api/jobs/{jid}/cancel").status_code == 409
        assert jobs.wait(jid)["status"] == "done"
    finally:
        jobs.KINDS.pop("_slow")


def test_finished_jobs_leave_no_stop_signal_behind_and_resumed_ones_can_still_be_stopped():
    """Each signal is an operating-system handle on Windows: one per job, kept for ever, adds up in a long session."""
    def until_stopped(params, ctx):
        while not ctx.should_stop():
            time.sleep(0.005)
        return {}, {}
    jobs.KINDS["_loop"], jobs.CANCELLABLE["_loop"] = until_stopped, True
    before = set(jobs._stops)
    try:
        jid = jobs.submit("_loop", {})
        for _ in range(20):  # resumed the moment it stopped: the old run must not take the new run's signal away
            while jobs.get(jid)["status"] != "running":
                time.sleep(0.005)
            assert jobs.cancel(jid)
            while jobs.get(jid)["status"] != "cancelled":
                time.sleep(0.001)
            jobs.resume(jid)
        while jobs.get(jid)["status"] != "running":
            time.sleep(0.005)
        assert jobs.cancel(jid) and jobs.wait(jid)["status"] == "cancelled"
    finally:
        del jobs.KINDS["_loop"], jobs.CANCELLABLE["_loop"]
    end = time.time() + 5
    while set(jobs._stops) - before and time.time() < end:
        time.sleep(0.02)
    assert not set(jobs._stops) - before


def test_a_job_that_cannot_store_its_end_is_not_shown_as_running(monkeypatch):
    """Seen on a really full disk: the result, and then the word 'failed', could not be written; the job ran for ever."""
    real, full = db.ex, threading.Event()

    def ex(sql, args=()):
        if full.is_set():
            raise sqlite3.OperationalError("database or disk is full")
        return real(sql, args)

    def fills_the_disk(params, ctx):
        full.set()
        raise OSError(28, "No space left on device")
    monkeypatch.setattr(db, "ex", ex)
    monkeypatch.setitem(jobs.KINDS, "_full", fills_the_disk)
    jid = jobs.submit("_full", {})
    j = jobs.wait(jid, 5)
    assert j["status"] == "failed" and "No space" in j["message"]
    assert c.get(f"/api/jobs/{jid}").json()["status"] == "failed"
    assert db.one("SELECT status FROM jobs WHERE id=?", (jid,))["status"] == "running"  # nothing could be stored yet
    full.clear()
    end = time.time() + 10
    while not db.q("SELECT 1 FROM audit WHERE action='job.finish' AND detail LIKE ?", (f'%"job": {jid},%',)) and time.time() < end:
        time.sleep(0.05)
    assert db.one("SELECT status FROM jobs WHERE id=?", (jid,))["status"] == "failed" and jid not in jobs._unsaved


def test_a_failed_write_releases_the_database_and_keeps_the_old_timeline():
    cid = _case()
    services.replace_events(cid, 9001, ("fs",), [(1.0, "fs", "file.M", "old", None)])
    pages = db.conn().execute("PRAGMA page_count").fetchone()[0]
    db.conn().execute(f"PRAGMA max_page_count={pages + 20}")  # SQLite's own "disk full"
    try:
        with pytest.raises(sqlite3.OperationalError, match="full"):
            services.replace_events(cid, 9001, ("fs",), ((2.0, "fs", "file.M", "x" * 4000, None) for _ in range(500)))
        assert not db.conn().in_transaction
        with pytest.raises(sqlite3.OperationalError, match="full"):
            db.ex("INSERT INTO notes(case_id, ts, kind, body) VALUES(?,?,?,?)", (cid, 1.0, "note", "x" * 4_000_000))
        assert not db.conn().in_transaction
    finally:
        db.conn().execute("PRAGMA max_page_count=1073741823")
    assert [e["description"] for e in db.q("SELECT description FROM events WHERE evidence_id=9001")] == ["old"]
    t = threading.Thread(target=lambda: db.ex("INSERT INTO notes(case_id, ts, kind, body) VALUES(?,?,?,?)", (cid, 1.0, "note", "after")))
    t.start()
    t.join(5)
    assert not t.is_alive() and db.q("SELECT 1 FROM notes WHERE body='after'")


def test_finished_before_noticing_stop_is_done_not_cancelled():
    gate = threading.Event()
    jobs.KINDS["_quick"] = lambda params, ctx: (gate.wait(5), ({"ok": 1}, {}))[1]
    jobs.CANCELLABLE["_quick"] = True
    try:
        jid = jobs.submit("_quick", {})
        jobs.cancel(jid)
        gate.set()
        assert jobs.wait(jid)["status"] == "done"      # the work ran to the end and its result stands
    finally:
        jobs.KINDS.pop("_quick"), jobs.CANCELLABLE.pop("_quick")


def test_same_job_twice_returns_the_running_one():
    cid = _case()
    p = _sample("dup.dd", 2 << 30)
    r = _ev(cid, p)
    jobs.wait(r["hash_job"], 300)
    body = {"kind": "carve", "case_id": cid, "params": {"evidence_id": r["id"], "types": ["jpg"]}}
    a, b = c.post("/api/jobs", json=body).json(), c.post("/api/jobs", json=body).json()
    assert a["id"] == b["id"] and b.get("existing") is True
    c.post(f"/api/jobs/{a['id']}/cancel")
    assert jobs.wait(a["id"], 300)["status"] == "cancelled"


def test_resume_needs_an_existing_job_and_cancel_too():
    assert c.post("/api/jobs/999999/cancel").status_code == 404
    assert c.post("/api/jobs/999999/resume").status_code == 404


@pytest.mark.parametrize("make, code", [("dir", 400), ("unreadable", 403), ("missing", 404)])
def test_bad_evidence_paths_get_a_clear_error(make, code, tmp_path):
    p = tmp_path / "x"
    if make == "dir":
        p.mkdir()
    elif make == "unreadable":
        p.write_bytes(b"\0" * 512)
        os.chmod(p, 0)
        if os.access(p, os.R_OK):
            pytest.skip("Windows has no chmod 000; test_windows.py covers a locked, unreadable file instead" if os.name == "nt"
                        else "running as root: permissions are not enforced")
    r = c.post(f"/api/cases/{_case()}/evidence", json={"path": str(p)})
    assert r.status_code == code and r.json()["detail"]
    os.chmod(p, 0o700) if p.exists() else None


def test_case_and_note_input_errors():
    assert c.post("/api/cases", json={}).status_code == 400
    assert c.post("/api/cases", json={"name": "  "}).status_code == 400
    assert c.post("/api/cases/999999/notes", json={"body": "x"}).status_code == 404


def test_network_engine_runs_with_the_dfc_tool_environment(monkeypatch):
    from dfc import engines, network
    seen = {}

    def fake_run(args, timeout=600, **kw):
        seen["args"] = args

        class R:
            returncode, stdout, stderr = 0, "", ""
        return R()
    monkeypatch.setattr(engines, "require", lambda _id: {"path": "/x/tshark"})
    monkeypatch.setattr(engines, "run", fake_run)
    network._tshark("/x.pcap", "-q")
    at = seen["args"].index("/x/tshark")  # on Linux behind the command that takes its right to write away
    assert seen["args"][at:at + 2] == ["/x/tshark", "-n"]


@pytest.mark.skipif(not __import__("dfc.engines", fromlist=["which"]).which("testdisk"), reason="TestDisk not installed")
def test_testdisk_cross_check_works_on_a_long_evidence_path(tmp_path):
    from dfc import labfactory
    from dfc.engines import adapters
    d = tmp_path / ("case-folder-" * (5 if os.name == "nt" else 12))  # Windows: past 260 characters is in test_windows.py
    d.mkdir()
    path, _ = labfactory.build(labfactory.load_recipe("lab-fat-partition"), d)
    assert len(str(path)) > 130
    found, cmd, _ = adapters.testdisk_analyze(path)
    assert found and cmd[3] == str(path.resolve())  # provenance keeps the real path


def test_file_preview_serves_case_outputs_only():
    st = c.post("/api/edu/practice/p-deleted-basic/start").json()
    jobs.wait(c.get(f"/api/cases/{st['case_id']}").json()["jobs"][-1]["id"])
    for p in (config.DATA_DIR / "labs" / "lab-fat-basic.manifest.json", config.DB_PATH):  # answer key, database
        assert p.exists() and c.get("/api/files", params={"path": str(p)}).status_code == 403
    out = config.DATA_DIR / "cases" / str(st["case_id"]) / "recovered" / "probe.txt"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("x")
    assert c.get("/api/files", params={"path": str(out)}).status_code == 200


def test_timeline_exports_are_complete():
    from dfc import db
    cid = _case()
    db.conn().executemany("INSERT INTO events(case_id, ts, source, type, description) VALUES(?,?,?,?,?)",
                          [(cid, 1e9 + i, "fs", "file.M", f"e{i}") for i in range(6001)])
    db.conn().commit()
    assert len(c.get(f"/api/cases/{cid}/timeline.csv").text.strip().splitlines()) == 6002
    assert len(c.get(f"/api/cases/{cid}/export.json").json()["timeline"]) == 6001


@pytest.mark.parametrize("failed", ["windows.pslist", "windows.psscan"])
def test_memory_hidden_check_needs_both_lists(monkeypatch, failed):
    from dfc.artifacts import memory
    procs = [{"PID": 4, "PPID": 0, "ImageFileName": "System", "ExitTime": None}]
    monkeypatch.setattr(memory, "vol", lambda dump, p, timeout=1800: ([] if p == failed else procs, ["vol", p],
                                                                      "plugin failed" if p == failed else None))
    r = memory.analyze("/x.mem", "windows", plugins=["windows.pslist", "windows.psscan"])
    assert r["results"]["hidden"] is None and failed in r["errors"]


def test_non_browser_sqlite_is_not_a_crash():
    import sqlite3
    p = config.DATA_DIR / "samples" / "Cookies"
    p.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(p) as db_:
        db_.execute("CREATE TABLE cookies(host TEXT)")
    cid = _case()
    r = _ev(cid, p)
    jobs.wait(r["hash_job"])
    j = jobs.wait(c.post("/api/jobs", json={"kind": "artifacts", "case_id": cid, "params": {"evidence_id": r["id"]}}).json()["id"])
    assert j["status"] == "done" and j["result"]["browser"] == []


def test_double_reverify_and_resume_do_not_start_a_second_copy():
    cid = _case()
    r = _ev(cid, _sample("twice.dd", 3 << 30))
    first = r["hash_job"]
    time.sleep(0.2)
    assert c.post(f"/api/jobs/{first}/cancel").status_code == 200 and jobs.wait(first)["status"] == "cancelled"
    a = c.post(f"/api/evidence/{r['id']}/verify").json()["job"]
    assert c.post(f"/api/evidence/{r['id']}/verify").json()["job"] == a   # double click on Re-verify
    res = c.post(f"/api/jobs/{first}/resume")                            # the same hash is already running
    assert res.status_code == 409 and f"#{a}" in res.json()["detail"]
    c.post(f"/api/jobs/{a}/cancel")
    jobs.wait(a)


def test_stopping_a_finished_job_says_it_finished():
    jobs.KINDS["_done"] = lambda params, ctx: ({}, {})
    jobs.CANCELLABLE["_done"] = True
    try:
        jid = jobs.submit("_done", {})
        jobs.wait(jid)
        r = c.post(f"/api/jobs/{jid}/cancel")
        assert r.status_code == 409 and "finished" in r.json()["detail"]
    finally:
        jobs.KINDS.pop("_done"), jobs.CANCELLABLE.pop("_done")


def test_memory_hidden_check_is_skipped_when_a_list_was_not_run(monkeypatch):
    from dfc.artifacts import memory
    procs = [{"PID": 4, "PPID": 0, "ImageFileName": "System", "ExitTime": None}]
    monkeypatch.setattr(memory, "vol", lambda dump, p, timeout=1800: (procs, ["vol", p], None))
    assert memory.analyze("/x.mem", "windows", plugins=["windows.pslist"])["results"]["hidden"] is None


def test_testdisk_reads_an_e01_through_the_short_link(tmp_path):
    from dfc import datasets
    from dfc.engines import adapters
    src = datasets.path("plaso-image.E01")
    if not src.exists() or not adapters.detect("testdisk")["available"]:
        pytest.skip("needs TestDisk and the Plaso E01 sample")
    d = tmp_path / ("case-folder-" * (5 if os.name == "nt" else 12))  # Windows: past 260 characters is in test_windows.py
    d.mkdir()
    if os.name == "nt":  # symlinks need a privilege on Windows; the point here is the long path, not the link
        shutil.copyfile(src, d / src.name)
    else:
        (d / src.name).symlink_to(src)
    try:
        adapters.testdisk_analyze(d / src.name)
    except RuntimeError as e:  # the user-level TestDisk build has no libewf: it must still see EWF through the link and say so
        assert "EWF format detected" in str(e)
