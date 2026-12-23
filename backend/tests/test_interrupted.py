"""Copies that are cut short and evidence that is damaged: what was read is kept, what was not is said."""
import hashlib
import json
import os
import subprocess
import sys

import pytest
from fastapi.testclient import TestClient

from dfc import api, config, datasets, disk, engines, imaging, jobs, labfactory, safety
from dfc.artifacts import windows
from dfc.engines import adapters

c = TestClient(api.app, base_url="http://127.0.0.1", raise_server_exceptions=False)
ddrescue = pytest.mark.skipif(not engines.detect("ddrescue")["available"], reason="ddrescue not installed")


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def add(path):
    cid = c.post("/api/cases", json={"name": "interrupted"}).json()["id"]
    r = c.post(f"/api/cases/{cid}/evidence", json={"path": str(path)}).json()
    jobs.wait(r["hash_job"])
    return cid, r["id"]


def run(kind, cid, eid, **params):
    return jobs.wait(c.post("/api/jobs", json={"kind": kind, "case_id": cid, "params": {"evidence_id": eid, **params}}).json()["id"])


@pytest.fixture
def src(tmp_path):
    p = tmp_path / "src.img"
    p.write_bytes(os.urandom(400_000))
    return p


@pytest.fixture
def in_case(tmp_path):
    d = config.DATA_DIR / "cases" / f"test-{tmp_path.name}"
    d.mkdir(parents=True)
    return d


# ---------------- imaging ----------------
class Short(imaging.FileReader):
    """A disk with one bad sector that answers like the kernel does: the part before it, without an error."""
    BAD = 100_352  # 196 * 512

    def pread(self, off, n):
        if off == self.BAD:
            raise OSError(5, "I/O error")
        return super().pread(off, min(n, self.BAD - off) if off < self.BAD else n)


def test_a_short_read_is_not_taken_for_a_complete_one(src, tmp_path):
    """The rest used to stay zero in an image that was reported as fully read."""
    out = tmp_path / "o.dd"
    r = imaging.image(Short(src), out, src)
    assert r["bad_sectors"] == [[196, 1]] and r["rescued"] == 400_000 - 512
    want = bytearray(src.read_bytes())
    want[Short.BAD:Short.BAD + 512] = bytes(512)
    assert out.read_bytes() == want


def test_the_last_partial_sector_is_copied_or_marked(src, tmp_path):
    src.write_bytes(src.read_bytes()[:70_000])  # 136 sectors and 368 bytes
    r = imaging.image(imaging.SimulatedBadReader(src, [{"lba": 136, "count": 1}]), tmp_path / "o.dd", src)
    assert (r["rescued"], r["bad_bytes"], (tmp_path / "o.dd").stat().st_size) == (136 * 512, 368, 70_000)


KILLED = """
import sys, time
sys.path.insert(0, sys.argv[1])
from dfc import imaging
n = 0
class Slow(imaging.FileReader):
    def pread(self, off, k):
        global n
        n += 1
        if n > 3:
            print("copying", flush=True)
            time.sleep(60)
        return super().pread(off, k)
imaging.image(Slow(sys.argv[2]), sys.argv[3], sys.argv[2])
"""


@pytest.mark.parametrize("place", ["case", "own folder"])
def test_a_copy_goes_on_after_dfc_was_killed(src, in_case, tmp_path, place):
    """Killed before the first map was written, every later run refused its own leftover as 'an existing file'."""
    out = (in_case if place == "case" else tmp_path) / "copy.dd"
    p = subprocess.Popen([sys.executable, "-c", KILLED, str(config.ROOT / "backend"), str(src), str(out)], stdout=subprocess.PIPE)
    try:
        assert p.stdout.readline().strip() == b"copying"
    finally:
        p.kill()
        p.wait()
        p.stdout.close()
    assert out.exists()
    r = imaging.image(imaging.FileReader(src), out, src)
    assert r["status"] == "done" and r["sha256"] == sha(src) == sha(out)


def test_what_older_versions_left_is_only_replaced_in_the_case_folder(src, in_case, tmp_path):
    for place in (in_case, tmp_path):
        (place / "copy.dd").write_bytes(b"\0" * 1000)  # v0.3.1 died before its first map
    assert imaging.image(imaging.FileReader(src), in_case / "copy.dd", src)["sha256"] == sha(src)
    with pytest.raises(safety.SafetyError):
        imaging.image(imaging.FileReader(src), tmp_path / "copy.dd", src)
    assert (tmp_path / "copy.dd").read_bytes() == b"\0" * 1000


def test_one_engine_does_not_replace_the_copy_of_the_other(src, in_case):
    out = in_case / "copy.dd"
    out.write_bytes(b"by ddrescue")
    (in_case / "copy.dd.ddrescue.map").write_text("0x0 +\n", encoding="utf-8")
    with pytest.raises(safety.SafetyError):
        imaging.image(imaging.FileReader(src), out, src)
    assert out.read_bytes() == b"by ddrescue"


def test_a_case_from_v031_that_was_copied_with_ddrescue(src):
    """That version gave the copies of both engines one name; the DFC imager must not refuse for ever because of it."""
    cid, eid = add(src)
    old = config.DATA_DIR / "cases" / str(cid) / "images" / f"ev{eid}.dd"
    old.parent.mkdir(parents=True, exist_ok=True)
    old.write_bytes(src.read_bytes())
    old.with_name(old.name + ".ddrescue.map").write_text("0x0 +\n0x0 0x61A80 +\n", encoding="utf-8")
    j = run("image", cid, eid)
    assert j["status"] == "done", j
    assert j["result"]["sha256"] == sha(src) and j["result"]["dest"] != str(old) and old.read_bytes() == src.read_bytes()


def engine(name):
    if name == "ddrescue":
        return lambda src, out: (adapters.ddrescue_image(src, out), sha(out))[1], ".ddrescue.map"
    return lambda src, out: imaging.image(imaging.FileReader(src), out, src)["sha256"], ".map.json"


@pytest.mark.parametrize("name", ["dfc", pytest.param("ddrescue", marks=ddrescue)])
@pytest.mark.parametrize("damage", [lambda b: b[:len(b) // 2 - 7], lambda b: b"", lambda b: b"\0" * len(b)])
def test_a_damaged_progress_map(src, in_case, tmp_path, name, damage):
    copy, suffix = engine(name)
    for place in (in_case, tmp_path):
        out = place / "copy.dd"
        assert copy(src, out) == sha(src)
        m = place / f"copy.dd{suffix}"
        m.write_bytes(damage(m.read_bytes()))
        if place == in_case:
            assert copy(src, out) == sha(src)  # nobody knows what was copied: copied again
        else:
            with pytest.raises(safety.SafetyError, match="damaged"):
                copy(src, out)


def test_a_full_disk_is_not_recorded_as_bad_sectors(src, tmp_path, monkeypatch):
    out, real = tmp_path / "o.dd", open

    class Full:
        def __init__(self, f):
            self.f, self.n = f, 0

        def write(self, b):
            self.n += 1
            if self.n > 2:
                raise OSError(28, "No space left on device")
            return self.f.write(b)

        def __getattr__(self, k):
            return getattr(self.f, k)

        def __enter__(self):
            return self

        def __exit__(self, *a):
            self.f.close()
    monkeypatch.setattr(imaging, "open", lambda p, mode="r", **k: Full(real(p, mode, **k)) if "b" in mode and mode != "rb" else real(p, mode, **k),
                        raising=False)
    with pytest.raises(OSError, match="No space"):
        imaging.image(imaging.FileReader(src), out, src)
    monkeypatch.undo()
    r = imaging.image(imaging.FileReader(src), out, src)  # with space again: complete, no invented damage
    assert r["bad_bytes"] == 0 and r["sha256"] == sha(src)


def test_a_device_is_recognised_by_its_serial_number_or_its_content(src, tmp_path, monkeypatch):
    """/dev/sdb is whatever was plugged in last. The path and the size alone used to be enough to continue a copy."""
    monkeypatch.setattr(safety, "is_block_device", lambda p: str(p) == str(src))
    monkeypatch.setattr(safety, "disk_of_source", lambda p: "x")
    monkeypatch.setattr(safety, "check_output_dir", lambda d, s: d)
    first, other, out = src.read_bytes(), os.urandom(400_000), tmp_path / "o.dd"

    def attempt(content, serial, stop=99):
        src.write_bytes(content)
        monkeypatch.setattr(imaging, "_serial", lambda p: serial)
        n = iter(range(stop))
        return imaging.image(imaging.FileReader(src), out, src, should_stop=lambda: next(n, None) is None)["status"]
    assert attempt(first, None, stop=3) == "paused"
    with pytest.raises(safety.SafetyError):  # another stick of the same size: compared by samples
        attempt(other, None)
    assert attempt(first, "A1", stop=1) == "paused"
    with pytest.raises(safety.SafetyError):
        attempt(first, "B2")
    assert attempt(first, "A1") == "done" and out.read_bytes() == first


@ddrescue
@pytest.mark.skipif(not safety.REAL_DEVICES, reason="devices are refused here")
def test_an_interrupted_ddrescue_copy_of_a_device_is_continued(src, tmp_path, monkeypatch):
    """ddrescue lets the copy grow as it writes: a file shorter than the disk is not a copy of another disk."""
    monkeypatch.setattr(safety, "is_block_device", lambda p: str(p) == str(src))
    monkeypatch.setattr(safety, "disk_of_source", lambda p: "x")
    monkeypatch.setattr(safety, "check_output_dir", lambda d, s: d)
    monkeypatch.setattr(imaging, "_serial", lambda p: "A1")
    out, m = tmp_path / "o.dd", tmp_path / "o.dd.ddrescue.map"
    adapters.ddrescue_image(src, out)
    os.truncate(out, 102_400)
    m.write_text("0x19000 ?\n0x0 0x19000 +\n0x19000 0x48A80 ?\n")  # 102,400 of 400,000 bytes
    adapters.ddrescue_image(src, out)
    assert sha(out) == sha(src)


# ---------------- damaged evidence ----------------
@pytest.fixture(scope="module")
def lab(tmp_path_factory):
    names = ["A.JPG", "B.JPG", "C.PDF"]
    img, _ = labfactory.build({"id": "three", "seed": 4, "fs": "ntfs", "size_mb": 24, "ops": [
        *({"op": "add", "path": n, "gen": "jpeg" if n.endswith("JPG") else "pdf", "size": 40_000} for n in names),
        *({"op": "delete", "path": n} for n in names)]}, tmp_path_factory.mktemp("lab"))
    return img.read_bytes(), next(f["offset"] for f in disk.filesystems(disk.open_image(img))["filesystems"] if f["fs"])


def test_an_image_that_was_cut_off_still_gives_what_is_left(lab, tmp_path):
    """One deleted file beyond the end used to end the deleted-files screen and the whole recovery."""
    data, off = lab
    whole = tmp_path / "whole.img"
    whole.write_bytes(data)
    files = {d["inode"]: d["runs"] for d in disk.deleted_with_recoverability(disk.open_image(whole), off) if d["grade"] == "A" and d["runs"]}
    ends = sorted((max(a + n for a, n in r), i) for i, r in files.items())
    assert len(ends) >= 2, ends
    (end, gone), first = ends[-1], min(a for a, _ in files[ends[-1][1]])
    kept = [i for m, i in ends if m <= first]
    cut = tmp_path / "cut.img"
    cut.write_bytes(data[:off + (end - 1) * 4096])  # the last block of the last file is gone
    before = sha(cut)
    cid, eid = add(cut)
    now = {d["inode"]: d for d in c.get(f"/api/evidence/{eid}/deleted?offset={off}").json()}
    assert now[gone]["grade"] in "BD" and kept and all(now[i]["grade"] == "A" for i in kept)
    j = run("recover_deleted", cid, eid, offset=off, inodes=[gone, *kept])
    assert j["status"] == "done", j
    assert len(j["result"]["limits"]) >= 1 and {f["inode"] for f in j["result"]["files"]} >= set(kept)
    t = run("timeline", cid, eid)
    assert t["status"] == "done" and t["result"]["events"] > 0
    assert sha(cut) == before


def test_recovery_of_nothing_is_a_failure(lab, tmp_path):
    img = tmp_path / "a.img"
    img.write_bytes(lab[0])
    j = run("recover_deleted", *add(img), offset=lab[1], inodes=[99_999_999])
    assert j["status"] == "failed" and "99999999" in j["message"]


def test_an_unreadable_folder_is_named(tmp_path):
    """Its files are missing from every list; that used to go unsaid."""
    img, _ = labfactory.build({"id": "dirs", "seed": 3, "fs": "ext4", "size_mb": 16, "ops": [
        {"op": "mkdir", "path": "keep"}, {"op": "mkdir", "path": "lost"},
        {"op": "add", "path": "keep/a.txt", "gen": "text", "size": 3000}, {"op": "add", "path": "lost/b.txt", "gen": "text", "size": 3000}]}, tmp_path)
    im = disk.open_image(img)
    off = next(f["offset"] for f in disk.filesystems(im)["filesystems"] if f["fs"])
    inode = next(x["inode"] for x in disk.list_files(im, off) if x["path"] == "/lost")
    real = disk.pytsk3.File.as_directory
    limits = []

    class Broken:
        def __init__(self, f):
            self.f, self.info = f, f.info

        def as_directory(self):
            if self.info.meta.addr == inode:
                raise OSError("damaged directory")
            return real(self.f)
    fs = disk.pytsk3.FS_Info(im, offset=off)

    class Fs:
        info = fs.info

        @staticmethod
        def open_dir(**k):
            return map(Broken, fs.open_dir(**k))
    names = [p for p, _ in disk.walk(Fs, limits=limits)]
    assert "/keep/a.txt" in names and "/lost/b.txt" not in names
    assert len(limits) == 1 and "/lost" in limits[0]


def test_a_block_count_beyond_the_image_does_not_hang(tmp_path):
    """A damaged superblock claimed 3 TB for a 16 MB image; drawing the block map then took hours."""
    img, _ = labfactory.build({"id": "sb", "seed": 3, "fs": "ext4", "size_mb": 16, "ops": [
        {"op": "add", "path": "a.txt", "gen": "text", "size": 3000}]}, tmp_path)
    off = next(f["offset"] for f in disk.filesystems(disk.open_image(img))["filesystems"] if f["fs"])
    good = disk.block_map(disk.open_image(img), off, 256, image_path=img)
    with open(img, "r+b") as f:
        f.seek(off + 1024 + 4)  # s_blocks_count_lo
        f.write((770_000_000).to_bytes(4, "little"))
    m = disk.block_map(disk.open_image(img), off, 256, image_path=img)
    assert m["block_count"] <= good["block_count"] + 1 and len(m["cells"]) <= 256


def test_a_damaged_block_map_cache_is_computed_again(lab, tmp_path):
    img = tmp_path / "a.img"
    img.write_bytes(lab[0])
    _, eid = add(img)
    url = f"/api/evidence/{eid}/blockmap?offset={lab[1]}"
    good = c.get(url).json()
    cache = [f for f in (config.DATA_DIR / "cache").glob("blockmap-*.json") if json.loads(f.read_text(encoding="utf-8")) == good]
    assert cache
    for f in cache:
        f.write_text(f.read_text(encoding="utf-8")[:50], encoding="utf-8")
    assert c.get(url).json() == good


# ---------------- event logs ----------------
@pytest.fixture(scope="module")
def evtx():
    p = datasets.path("system.evtx")
    if not datasets.available("system.evtx"):
        pytest.skip("public sample not downloaded")
    return p.read_bytes(), windows.evtx(p)


def test_a_damaged_block_of_an_event_log_costs_only_its_own_records(evtx, tmp_path):
    data, whole = evtx
    assert whole["parse_errors"] == whole["lost_chunks"] == 0
    p = tmp_path / "Damaged.evtx"
    b = bytearray(data)
    at = 4096 + 65536 + 512 + 3000  # in the middle of the second block
    b[at:at + 40_000] = b"\xff" * 40_000
    p.write_bytes(b)
    r = windows.evtx(p)
    assert r["parse_errors"] > 1 and r["count"] + r["parse_errors"] == whole["count"]  # used to say "1" for all of them
    j = run("artifacts", *add(p))
    assert j["status"] == "done" and any(f"{r['parse_errors']:,} unreadable records" in x for x in j["result"]["limits"])


def test_an_event_log_that_was_cut_off_says_so(evtx, tmp_path):
    data, whole = evtx
    p = tmp_path / "Cut.evtx"
    p.write_bytes(data[:4096 + 3 * 65536 + 100])
    r = windows.evtx(p)
    assert 0 < r["count"] < whole["count"] and r["lost_chunks"] == int.from_bytes(data[42:44], "little") - 3
    j = run("artifacts", *add(p))
    assert j["status"] == "done" and any("cut off or damaged" in x for x in j["result"]["limits"])
