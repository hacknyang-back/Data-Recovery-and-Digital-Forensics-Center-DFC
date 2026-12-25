"""Nothing DFC does may write to evidence, or to the disk it lies on: not the content, not its times, not through a tool that DFC starts."""
import hashlib
import json
import os
import shutil
import struct
import subprocess
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from dfc import api, db, disk, engines, jobs, labfactory, safety, services, winplat
from dfc.artifacts import browser
from dfc.engines import adapters, readonly

c = TestClient(api.app, base_url="http://127.0.0.1", raise_server_exceptions=False)
LONG_AGO = 1_000_000_000 * 10**9  # an access time that any read would replace (relatime)
linux_only = pytest.mark.skipif(winplat.IS_WINDOWS, reason="Linux behaviour")


def landlock():
    import ctypes
    return not winplat.IS_WINDOWS and ctypes.CDLL(None, use_errno=True).syscall(444, None, 0, 1) >= 1


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def case(name="untouched"):
    return c.post("/api/cases", json={"name": name}).json()["id"]


def add(cid, path):
    r = c.post(f"/api/cases/{cid}/evidence", json={"path": str(path)}).json()
    return r["id"], jobs.wait(r["hash_job"])


def run(kind, cid, eid, **params):
    return jobs.wait(c.post("/api/jobs", json={"kind": kind, "case_id": cid, "params": {"evidence_id": eid, **params}}).json()["id"])


def forget_reading(p):
    os.utime(p, ns=(LONG_AGO, os.stat(p).st_mtime_ns))


def notes_reading(folder):
    """Whether this file system notes the time of access at all."""
    p = folder / "probe"
    p.write_bytes(b"x")
    forget_reading(p)
    p.read_bytes()
    return os.stat(p).st_atime_ns != LONG_AGO


def journal(entries):
    """A journal file with the given {field: value} entries, as systemd lays them out."""
    head, body, at = 208, b"", {}
    for e in entries:
        items = []
        for k, v in e.items():
            raw = f"{k}={v}".encode()
            if raw not in at:
                at[raw] = head + len(body)
                body += struct.pack("<BB6xQ48x", 1, 0, 64 + len(raw)) + raw
                body += b"\0" * (-len(body) % 8)
            items.append(at[raw])
        body += struct.pack("<BB6xQQQQ16xQ", 3, 0, 64 + 16 * len(items), 1, 1_700_000_000_000_000, 1, 0)
        body += b"".join(struct.pack("<QQ", i, 0) for i in items)
    h = bytearray(head)
    h[:8] = b"LPKSHHRH"
    struct.pack_into("<QQ", h, 88, head, len(body))
    return bytes(h) + body


# ---------------- DFC's own reading ----------------
@linux_only
def test_reading_evidence_does_not_change_its_access_time(tmp_path):
    """Every read used to leave the time of access on the disk of the evidence: a write to it, and a wrong time in a later examination."""
    if not notes_reading(tmp_path):
        pytest.skip("this file system does not note the time of access")
    img, m = labfactory.build(labfactory.load_recipe("lab-fat-basic"), tmp_path)
    log = tmp_path / "system.journal"
    log.write_bytes(journal([{"MESSAGE": "hello", "_COMM": "test"}]))
    cid, left = case(), []

    def look(what, p):
        if os.stat(p).st_atime_ns != LONG_AGO:
            left.append(what)
        forget_reading(p)
    for p in (img, log):
        forget_reading(p)
        eid, j = add(cid, p)
        assert j["status"] == "done", j
        look(f"registering {p.name}", p)
        if p is log:
            assert run("artifacts", cid, eid)["status"] == "done"
            look("reading the journal", p)
            continue
        off = next(f["offset"] for f in c.get(f"/api/evidence/{eid}/fs").json()["filesystems"] if f["fs"])
        look("file systems", p)
        for path in (f"files?offset={off}", f"deleted?offset={off}", "hex?start=0&length=512", "search_bytes?q=FAT", "triage"):
            assert c.get(f"/api/evidence/{eid}/{path}").status_code == 200, path
            look(path, p)
        for kind, params in (("recover_deleted", {"offset": off}), ("carve", {}), ("image", {}), ("timeline", {}), ("artifacts", {}), ("hash_evidence", {})):
            j = run(kind, cid, eid, **params)
            assert j["status"] == "done", (kind, j["message"])
            look(kind, p)
    assert left == []
    assert sha(img) == m["image_sha256"]


@linux_only
def test_every_part_of_an_e01_is_read_without_a_trace(tmp_path):
    if not shutil.which("ewfacquire") or not notes_reading(tmp_path):
        pytest.skip("needs ewfacquire, and a file system that notes the time of access")
    first, second = e01(tmp_path)
    for p in (first, second):
        forget_reading(p)
    img = disk.open_image(str(first))
    assert len(img.read(0, img.get_size())) == img.get_size()
    img.close()
    assert [os.stat(p).st_atime_ns for p in (first, second)] == [LONG_AGO] * 2


@linux_only
def test_evidence_of_another_account_can_still_be_read(tmp_path, monkeypatch):
    """Reading without a trace is only allowed to the owner of the file. DFC then reads as before."""
    p, real = tmp_path / "ev.dd", os.open
    p.write_bytes(b"abc")

    def only_the_owner(path, flags, *a, **k):
        if flags & os.O_NOATIME:
            raise PermissionError(1, "Operation not permitted")
        return real(path, flags, *a, **k)
    monkeypatch.setattr(safety.os, "open", only_the_owner)
    assert disk.hash_file(p)["sha256"] == hashlib.sha256(b"abc").hexdigest()


# ---------------- the tools that DFC starts ----------------
@pytest.mark.skipif(not landlock(), reason="this kernel has no Landlock")
def test_no_tool_can_write_to_the_evidence(tmp_path):
    """The tools read files that somebody else made. Whatever a hole in one of them lets happen, the evidence stays as it is."""
    ev, out = tmp_path / "ev.dd", tmp_path / "out"
    ev.write_bytes(b"evidence")
    out.mkdir()
    r = engines.run_on(ev, ["/bin/sh", "-c", 'echo changed > "$0"; echo x > "$1/result"; echo x > "$2/elsewhere"; true', str(ev), str(out), str(tmp_path)],
                       timeout=20, writes=out)
    assert ev.read_bytes() == b"evidence" and r.stderr.count("Permission denied") == 2
    assert (out / "result").exists() and not (tmp_path / "elsewhere").exists()
    engines.run_on(ev, ["/bin/sh", "-c", 'echo changed > "$0"; rm -f "$0"; true', str(ev)], timeout=20)
    assert ev.read_bytes() == b"evidence"


@pytest.mark.skipif(not winplat.IS_WINDOWS, reason="Win32 behaviour")
def test_nobody_writes_to_the_evidence_while_a_tool_reads_it(tmp_path):
    import sys
    ev = tmp_path / "ev.dd"
    ev.write_bytes(b"evidence")
    code = "import sys\ntry: open(sys.argv[1], 'r+b').write(b'changed')\nexcept OSError as x: print(type(x).__name__)"
    r = engines.run_on(ev, [sys.executable, "-c", code, str(ev)], timeout=60)
    assert ev.read_bytes() == b"evidence" and "PermissionError" in r.stdout


@linux_only
def test_testdisk_does_not_run_when_it_could_write(tmp_path, monkeypatch):
    """It opens the evidence for writing even to list partitions. Without Landlock nothing would stop it."""
    ev, started = tmp_path / "ev.dd", []
    ev.write_bytes(bytes(1 << 20))
    monkeypatch.setattr(readonly, "possible", lambda: False, raising=False)
    monkeypatch.setattr(adapters, "require", lambda name: {"path": "/bin/true", "version": "0"})
    monkeypatch.setattr(adapters, "run", lambda a, **k: started.append(a))
    with pytest.raises(RuntimeError, match="Landlock"):
        adapters.testdisk_analyze(str(ev))
    assert not started
    ev.chmod(0o400)
    if os.geteuid():  # nobody can write to it now, TestDisk neither
        with pytest.raises(RuntimeError, match="could not read"):
            adapters.testdisk_analyze(str(ev))
        assert started


@linux_only
def test_photorec_results_are_only_taken_from_its_own_folder(tmp_path, monkeypatch):
    """The names in its report can come from inside the evidence: "../../secret" would be shown as a recovered file."""
    fake, ev, secret = tmp_path / "photorec", tmp_path / "ev.dd", tmp_path / "secret.txt"
    ev.write_bytes(b"x" * 512)
    secret.write_text("not a recovered file")
    fake.write_text(f"""#!/bin/sh
mkdir recup.1 && cd recup.1 && echo good > f0.txt && ln -s {secret} f1.txt
row() {{ echo "<fileobject><filename>$1</filename><filesize>4</filesize><byte_runs><byte_run offset='0' img_offset='0' len='4'/></byte_runs></fileobject>"; }}
(echo "<dfxml>"; row f0.txt; row f1.txt; row ../../secret.txt; row {secret}; echo "</dfxml>") > report.xml
""")
    fake.chmod(0o755)
    monkeypatch.setattr(adapters, "require", lambda name: {"path": str(fake), "version": "0"})
    files, _ = adapters.photorec_carve(str(ev), tmp_path / "out")
    assert [Path(f["out"]).name for f in files] == ["f0.txt"]


# ---------------- files that DFC makes itself and that become evidence ----------------
def test_a_lab_image_that_is_evidence_is_not_built_again(monkeypatch):
    """A new version of DFC with a changed recipe wrote over the registered image: its hash no longer matched, and nobody had done anything wrong."""
    recipe = json.loads(json.dumps(labfactory.load_recipe("lab-fat-basic")))
    path, _ = labfactory.build(recipe)
    eid, _ = add(case(), path)
    before = sha(path), os.stat(path).st_mtime_ns
    changed = {**recipe, "seed": 4711}
    monkeypatch.setattr(labfactory, "load_recipe", lambda rid: changed)
    j = jobs.wait(c.post("/api/jobs", json={"kind": "build_lab", "case_id": services.evidence(eid)["case_id"], "params": {"recipe": "lab-fat-basic"}}).json()["id"])
    assert (sha(path), os.stat(path).st_mtime_ns) == before, j
    assert j["status"] == "done" and j["result"]["sha256"] == before[0]


def test_a_lab_image_appears_complete_or_not_at_all(tmp_path, monkeypatch):
    recipe = labfactory.load_recipe("lab-fat-basic")
    path, m = labfactory.build(recipe, tmp_path)
    real = Path.write_text

    def full_disk(self, *a, **k):
        if "manifest" in self.name or self.name.endswith(".json"):
            raise OSError(28, "No space left on device")
        return real(self, *a, **k)
    monkeypatch.setattr(Path, "write_text", full_disk)
    with pytest.raises(OSError):
        labfactory.build({**recipe, "seed": 4711}, tmp_path)
    assert sha(path) == m["image_sha256"]  # the image and its answers still belong together
    assert sorted(p.name for p in tmp_path.iterdir()) == [path.name, path.with_suffix(".manifest.json").name]


@pytest.mark.parametrize("bad", ["../evil", "..\\evil", "/etc/passwd", "", "a/b", "x" * 200])
def test_the_name_of_a_lab_is_not_a_path(bad):
    with pytest.raises(ValueError):
        labfactory.load_recipe(bad)


# ---------------- an E01 in several files ----------------
def e01(folder):
    raw = folder / "raw.dd"
    raw.write_bytes(os.urandom(3 << 20))
    r = subprocess.run(["ewfacquire", "-u", "-c", "none", "-S", "1500000", "-t", str(folder / "ev"), str(raw)], capture_output=True, text=True)
    parts = sorted(folder.glob("ev.E*"))
    assert len(parts) >= 2, r.stdout + r.stderr
    return parts[:2]


@pytest.mark.skipif(not shutil.which("ewfacquire"), reason="ewfacquire not installed")
@pytest.mark.parametrize("registered_before", [False, True], ids=["new evidence", "evidence of an older version"])
def test_a_change_in_the_second_file_of_an_e01_is_found(tmp_path, registered_before):
    """Only ev.E01 was hashed: a change in ev.E02, where most of the disk is, passed the check."""
    first, second = e01(tmp_path)
    cid = case()
    eid, j = add(cid, first)
    assert j["status"] == "done"
    assert services.evidence(eid)["sha256"] == sha(first)  # what `sha256sum ev.E01` says, as before
    if registered_before:
        db.ex("DELETE FROM evidence_parts")
        j = run("hash_evidence", cid, eid)
        assert j["result"]["verify"] is True and "ev.E02" in json.dumps(c.get(f"/api/evidence/{eid}").json(), ensure_ascii=False)
        assert j["result"]["limits"]  # says that an earlier change cannot be told
    assert run("hash_evidence", cid, eid)["result"]["verify"] is True
    b = bytearray(second.read_bytes())
    b[len(b) // 2] ^= 1
    second.write_bytes(b)
    j = run("hash_evidence", cid, eid)
    assert j["result"]["verify"] is False and "ev.E02" in json.dumps(j["result"])


# ---------------- what is saved ----------------
def test_a_result_that_does_not_fit_leaves_nothing_behind(tmp_path, monkeypatch):
    """A file system in the evidence can claim any size for a file. It was collected in memory first, and then filled the disk."""
    src = tmp_path / "ev.dd"
    src.write_bytes(b"x")
    out = tmp_path / "out"
    out.mkdir()
    monkeypatch.setattr(safety.shutil, "disk_usage", lambda p: type("Usage", (), {"free": (5 << 20) - sum(x.stat().st_size for x in out.iterdir())}))
    asked = []

    def endless():
        while True:
            asked.append(1)
            yield bytes(1 << 20)
    with pytest.raises(OSError, match="No space"):
        safety.save_result(out / "big.bin", endless(), src)
    assert len(asked) <= 6 and list(out.iterdir()) == []


def test_a_recovered_file_is_not_collected_in_memory(tmp_path):
    if winplat.IS_WINDOWS or not shutil.which("mkfs.ext4"):
        pytest.skip("needs mkfs.ext4")
    import tracemalloc
    folder, img = tmp_path / "in", tmp_path / "ev.img"
    folder.mkdir()
    with open(folder / "sparse.bin", "wb") as f:
        f.truncate(96 << 20)
    subprocess.run(["mkfs.ext4", "-q", "-d", str(folder), str(img), "32M"], check=True, capture_output=True)
    i = disk.open_image(str(img))
    ino = next(f.info.meta.addr for p, f in disk.walk(disk.pytsk3.FS_Info(i)) if p.endswith("sparse.bin"))
    tracemalloc.start()
    r = disk.recover(i, 0, [ino], tmp_path / "out", str(img))
    peak = tracemalloc.get_traced_memory()[1]
    tracemalloc.stop()
    assert r[0]["size"] == 96 << 20 and Path(r[0]["out"]).stat().st_size == 96 << 20
    assert peak < 24 << 20, f"{peak >> 20} MiB"


def test_a_copy_that_was_only_partly_written_is_an_error(monkeypatch):
    """os.write() may store a part and say so only in its answer: the browser history was then read as if it had ended there."""
    real = os.write
    monkeypatch.setattr(browser.os, "write", lambda fd, b: real(fd, bytes(b)[:len(b) // 2 or 1]))
    data = bytes(range(256)) * 40
    p = browser._temp_copy(data, ".sqlite")
    try:
        assert Path(p).read_bytes() == data
    finally:
        os.unlink(p)


def test_the_block_map_of_a_file_without_a_time(monkeypatch):
    """The map answered with "internal error" for images whose deleted entries have no times left."""
    img, _ = labfactory.build(labfactory.load_recipe("lab-fat-basic"))
    eid, _ = add(case(), img)
    off = next(f["offset"] for f in c.get(f"/api/evidence/{eid}/fs").json()["filesystems"] if f["fs"])
    real = disk.deleted_with_recoverability

    def no_times(*a, **k):
        return [{x: v for x, v in d.items() if x != "mtime"} for d in real(*a, **k)]
    monkeypatch.setattr(disk, "deleted_with_recoverability", no_times)
    assert c.get(f"/api/evidence/{eid}/blockmap?offset={off}").status_code == 200
