"""No output job may damage a file that DFC did not write itself: other evidence, the database, the user's own files."""
import hashlib
import json
import os
import re

import pytest
from fastapi.testclient import TestClient

from dfc import api, config, disk, engines, imaging, jobs, labfactory, safety, services, winplat
from dfc.engines import adapters

c = TestClient(api.app, base_url="http://127.0.0.1", raise_server_exceptions=False)
windows_only = pytest.mark.skipif(not winplat.IS_WINDOWS, reason="Win32 behaviour")


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def add(cid, path):
    r = c.post(f"/api/cases/{cid}/evidence", json={"path": str(path)}).json()
    jobs.wait(r["hash_job"])
    return r["id"]


def run(kind, cid, **params):
    return jobs.wait(c.post("/api/jobs", json={"kind": kind, "case_id": cid, "params": params}).json()["id"])


@pytest.fixture
def two(tmp_path):
    """Two registered evidence files in one case."""
    a, b = tmp_path / "ev1.dd", tmp_path / "ev2.dd"
    a.write_bytes(os.urandom(100_000))
    b.write_bytes(os.urandom(100_000))
    cid = c.post("/api/cases", json={"name": "protection"}).json()["id"]
    before = sha(a), sha(b)
    yield cid, a, b, add(cid, a), add(cid, b)
    assert (sha(a), sha(b)) == before


@pytest.mark.parametrize("engine", ["", "ddrescue", "e01"])
def test_an_image_job_never_overwrites_other_evidence_or_foreign_files(two, tmp_path, engine):
    if engine and not engines.detect("ewf_tools" if engine == "e01" else engine)["available"]:
        pytest.skip(f"{engine} not installed")
    cid, a, b, e1, _ = two
    mine = tmp_path / "letter.txt"
    mine.write_bytes(b"the user's own file")
    database = config.DB_PATH.read_bytes()[:16]
    for dest in (b, mine, config.DB_PATH):
        j = run("image", cid, evidence_id=e1, dest=str(dest), engine=engine)
        assert engine == "e01" or j["status"] == "failed", (dest, j)  # E01 swaps the suffix: it writes ev2.E01 beside it
    assert mine.read_bytes() == b"the user's own file"
    assert config.DB_PATH.read_bytes()[:16] == database == b"SQLite format 3\0"


def test_evidence_with_the_name_of_a_progress_map_is_kept(two, tmp_path):
    cid, _, _, e1, _ = two
    for name in ("disk.dd.map.json", "disk.dd.map.json.part"):
        taken = tmp_path / name
        taken.write_bytes(b"evidence of its own")
        add(cid, taken)
        assert run("image", cid, evidence_id=e1, dest=str(tmp_path / "disk.dd"))["status"] == "failed"
        assert taken.read_bytes() == b"evidence of its own"


@pytest.mark.parametrize("engine, head", [("", b"EVF\x09\r\n\xff\x00"), ("ddrescue", b"EVF\x09\r\n\xff\x00"), ("e01", b"EVF\x09\r\n\xff\x00"),
                                          ("", b"EVF2\r\n\x81\x00")], ids=["dfc", "ddrescue", "ewfacquire", "Ex01"])
def test_an_e01_is_not_copied_as_if_it_were_a_disk(tmp_path, engine, head):
    """ev1.dd held the bytes of the container: "same hash as the source", no file system in it, and its .E02 was missing."""
    src = tmp_path / "ev.E01"
    src.write_bytes(head + os.urandom(5000))
    cid = c.post("/api/cases", json={"name": "container"}).json()["id"]
    j = run("image", cid, evidence_id=add(cid, src), engine=engine)
    assert j["status"] == "failed" and "copy already" in j["message"]


def test_recovery_and_carving_do_not_replace_existing_files(tmp_path):
    img, m = labfactory.build(labfactory.load_recipe("lab-fat-basic"), tmp_path)
    cid = c.post("/api/cases", json={"name": "existing"}).json()["id"]
    eid = add(cid, img)
    out = tmp_path / "out"
    first = run("carve", cid, evidence_id=eid, out_dir=str(out))
    assert first["status"] == "done" and first["result"]["files"]
    again = run("carve", cid, evidence_id=eid, out_dir=str(out), types=None)
    assert again["status"] == "done"  # same content: nothing is rewritten
    victim = next(out.iterdir())
    victim.write_bytes(b"something else that happens to have this name")
    j = run("carve", cid, evidence_id=eid, out_dir=str(out), custom=None)
    assert j["status"] == "failed" and victim.name in j["message"]
    assert victim.read_bytes().startswith(b"something else")


def test_recovered_file_that_became_evidence_is_protected_inside_the_case_folder(two):
    cid, a, _, e1, _ = two
    folder = services.case_dir(cid) / "recovered"
    folder.mkdir(parents=True, exist_ok=True)
    f = folder / "found.bin"
    f.write_bytes(b"recovered")
    safety.write_result(f, b"newer", a)  # DFC's own output may be replaced ...
    f.write_bytes(b"recovered")
    add(cid, f)
    with pytest.raises(safety.SafetyError):  # ... until it is registered as evidence
        safety.write_result(f, b"newer", a)
    assert safety.write_result(f, b"recovered", a).read_bytes() == b"recovered"


def test_a_copy_is_only_continued_from_its_own_source(tmp_path):
    a, b, out = tmp_path / "a.img", tmp_path / "b.img", tmp_path / "out.dd"
    a.write_bytes(os.urandom(300_000))
    b.write_bytes(os.urandom(300_000))
    read = lambda p: imaging.SimulatedBadReader(p, [])
    steps = iter([False, False, True])
    assert imaging.image(read(a), out, a, should_stop=lambda: next(steps, True))["status"] == "paused"
    with pytest.raises(safety.SafetyError):
        imaging.image(read(b), out, b)
    done = imaging.image(read(a), out, a)
    assert done["status"] == "done" and done["sha256"] == sha(a) == sha(out)
    with pytest.raises(safety.SafetyError):  # used to answer "done" with the hash of the first disk
        imaging.image(read(b), out, b)
    assert sha(out) == sha(a)
    # Maps of older versions carry no source: the content decides
    mp = out.with_suffix(".dd.map.json")
    old = json.loads(mp.read_text(encoding="utf-8"))
    del old["source"]
    mp.write_text(json.dumps(old), encoding="utf-8")
    with pytest.raises(safety.SafetyError):
        imaging.image(read(b), out, b)
    assert imaging.image(read(a), out, a)["status"] == "done"
    out.unlink()  # the map alone must not pass for a finished copy
    assert imaging.image(read(a), out, a)["sha256"] == sha(a) == sha(out)


def test_a_finished_copy_can_be_evidence_and_the_job_run_again(two):
    cid, a, _, e1, _ = two
    j = run("image", cid, evidence_id=e1)
    dest = j["result"]["dest"]
    assert j["status"] == "done" and not dest.startswith("\\\\?\\") and sha(a) == j["result"]["sha256"]
    add(cid, dest)
    assert run("image", cid, evidence_id=e1)["result"]["sha256"] == sha(a)


@pytest.mark.skipif(not engines.detect("ddrescue")["available"], reason="ddrescue not installed")
def test_ddrescue_only_continues_its_own_copy(tmp_path):
    a, b, out = tmp_path / "a.img", tmp_path / "b.img", tmp_path / "out.dd"
    a.write_bytes(os.urandom(200_000))
    b.write_bytes(os.urandom(200_000))
    adapters.ddrescue_image(a, out)
    adapters.ddrescue_image(a, out)
    with pytest.raises(safety.SafetyError):
        adapters.ddrescue_image(b, out)
    assert sha(out) == sha(a)
    out.unlink()  # the map alone must not pass for a finished copy
    adapters.ddrescue_image(a, out)
    assert sha(out) == sha(a)


def test_files_taken_out_of_an_image_obey_the_same_rule(tmp_path, monkeypatch):
    """The analysis stores registry hives and logs in the case folder. It never asked which disk that folder is on."""
    img, _ = labfactory.build({"id": "hive", "seed": 4, "fs": "ntfs", "size_mb": 24, "ops": [
        {"op": "add", "path": "A.LNK", "gen": "pdf", "size": 4_000}]}, tmp_path)
    cid = c.post("/api/cases", json={"name": "derived"}).json()["id"]
    eid = add(cid, img)

    def same_disk(folder, source):
        raise safety.SafetyError("same disk")
    monkeypatch.setattr(safety, "check_output_dir", same_disk)
    j = run("artifacts", cid, evidence_id=eid)
    assert j["status"] == "failed" and "same disk" in j["message"]
    assert not list(services.case_dir(cid).rglob("*.LNK"))


@pytest.mark.skipif(not engines.detect("ewf_tools")["available"], reason="ewfacquire not installed")
def test_an_e01_names_what_could_not_be_read(tmp_path, monkeypatch):
    img = tmp_path / "a.img"
    img.write_bytes(os.urandom(102_400))
    cid = c.post("/api/cases", json={"name": "e01"}).json()["id"]
    eid = add(cid, img)
    assert run("image", cid, evidence_id=eid, engine="e01", dest=str(tmp_path / "x.dd"))["gaps"] == 0
    real = adapters.ewf_acquire
    said = "\nErrors reading device:\n\ttotal number: 2\n\tat sector(s): 2048 - 2176 number: 128 (offset: 0x00100000 of size: 65536)" \
           "\n\tat sector(s): 4096 - 4224 number: 128 (offset: 0x00200000 of size: 65536)\n"
    monkeypatch.setattr(adapters, "ewf_acquire", lambda *a, **k: (lambda e01, out, cmd: (e01, out + said, cmd))(*real(*a, **k)))
    j = run("image", cid, evidence_id=eid, engine="e01", dest=str(tmp_path / "y.dd"))
    assert j["gaps"] == 1 and "256" in j["result"]["limits"][0]


@pytest.mark.skipif(not engines.detect("photorec")["available"], reason="PhotoRec not installed")
def test_a_resumed_photorec_job_reads_the_newest_report(tmp_path):
    img, _ = labfactory.build(labfactory.load_recipe("lab-fat-basic"), tmp_path)
    out = tmp_path / "out"
    full, _ = adapters.photorec_carve(img, out)
    report = next(out.glob("recup*/report.xml"))
    report.write_text(re.sub(r"<fileobject>.*</fileobject>", "", report.read_text(encoding="utf-8"), flags=re.S), encoding="utf-8")
    again, _ = adapters.photorec_carve(img, out)
    assert full and [f["sha256"] for f in again] == [f["sha256"] for f in full]


# ---------------- Windows ----------------
@windows_only
def test_testdisk_cannot_get_write_access_to_the_evidence(tmp_path):
    img, _ = labfactory.build(labfactory.load_recipe("lab-fat-partition"), tmp_path)
    before = sha(img), img.stat().st_mtime_ns
    found, _, log = adapters.testdisk_analyze(img)
    assert "(RO), sector size=" in log and found
    img.chmod(0o444)  # read-only attribute, as many examiners set it
    try:
        assert adapters.testdisk_analyze(img)[0] == found
    finally:
        img.chmod(0o666)
    assert (sha(img), img.stat().st_mtime_ns) == before


@windows_only
def test_deny_writes_holds_and_lets_go(tmp_path):
    p = tmp_path / "e.img"
    p.write_bytes(b"x" * 100)
    with winplat.deny_writes(p):
        assert p.read_bytes() == b"x" * 100
        with pytest.raises(PermissionError):
            open(p, "r+b")
    with open(p, "r+b") as f:
        with pytest.raises(OSError):  # somebody is writing to the evidence right now: do not analyse it
            with winplat.deny_writes(p):
                pass
        f.write(b"y")


@windows_only
@pytest.mark.parametrize("name", ["C:PRN.z", "C:CON", "c:nul", "C:aux.dd"])
def test_device_names_relative_to_a_drive_are_refused(name, tmp_path):
    src = tmp_path / "e.img"
    src.write_bytes(b"x")
    with pytest.raises(safety.SafetyError):
        safety.check_output_file(name, src)
    with pytest.raises(safety.SafetyError):
        safety.check_output_dir(name, src)


@windows_only
def test_evidence_swapped_for_a_link_is_not_followed(tmp_path, monkeypatch):
    p = tmp_path / "e.img"
    p.write_bytes(b"x" * 512)
    monkeypatch.setattr(os.path, "islink", lambda q: str(q) == str(p))  # creating a file symlink needs a privilege
    for call in (disk.open_image, disk.hash_file, imaging.FileReader):
        with pytest.raises(safety.SafetyError):
            call(p)


@windows_only
@pytest.mark.parametrize("url", ["/aux", "/con", "/nul.js", "/COM3", "/assets/lpt1.css"])
def test_device_names_in_an_address_are_never_looked_up(url):
    assert c.get(url).status_code == 400


def test_a_nul_byte_in_an_output_path_is_refused():
    assert c.get("/api/files", params={"path": str(config.DATA_DIR / "cases") + "\0x"}).status_code == 403
