"""Copies that are cut short and evidence that is damaged: what was read is kept, what was not is said."""
import hashlib
import json
import os
import stat
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from dfc import api, config, datasets, db, disk, engines, imaging, jobs, labfactory, safety, services, winplat
from dfc.artifacts import windows
from dfc.engines import adapters

c = TestClient(api.app, base_url="http://127.0.0.1", raise_server_exceptions=False)
ddrescue = pytest.mark.skipif(not engines.detect("ddrescue")["available"], reason="ddrescue not installed")
open_files = pytest.mark.skipif(not (winplat.IS_WINDOWS or os.path.exists("/proc/self/fd")), reason="cannot look up open files here")


def file_of(fd):
    """Path behind an open file descriptor, None when there is none."""
    try:
        if not winplat.IS_WINDOWS:
            return os.readlink(f"/proc/self/fd/{fd}")
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            return None
        import ctypes
        import msvcrt
        name = ctypes.create_unicode_buffer(32768)
        ctypes.windll.kernel32.GetFinalPathNameByHandleW(ctypes.c_void_p(msvcrt.get_osfhandle(fd)), name, len(name), 0)
        return winplat.strip_extended(name.value)
    except OSError:
        return None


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
    assert r["bad_sectors"] == [[136, 1]]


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


def test_what_older_versions_left_is_not_replaced(src, in_case, tmp_path):
    """v0.3.1 died before its first map. After a head crash that half may be all there is of the disk."""
    for place in (in_case, tmp_path):
        (place / "copy.dd").write_bytes(b"\1" * 1000)
        with pytest.raises(imaging.NotContinued):
            imaging.image(imaging.FileReader(src), place / "copy.dd", src)
        assert (place / "copy.dd").read_bytes() == b"\1" * 1000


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


DAMAGE = [lambda b: b[:len(b) // 2 - 7], lambda b: b"", lambda b: b"\0" * len(b)]
both_engines = pytest.mark.parametrize("name", ["dfc", pytest.param("ddrescue", marks=ddrescue)])


@both_engines
@pytest.mark.parametrize("damage", DAMAGE)
def test_a_copy_with_a_damaged_progress_map_is_kept(src, tmp_path, name, damage):
    copy, suffix = engine(name)
    out = tmp_path / "copy.dd"
    assert copy(src, out) == sha(src)
    m = tmp_path / f"copy.dd{suffix}"
    m.write_bytes(damage(m.read_bytes()))
    with pytest.raises(imaging.NotContinued, match="damaged"):
        copy(src, out)
    assert sha(out) == sha(src)


@both_engines
@pytest.mark.parametrize("what", ["damaged map", "no map"])
def test_a_copy_that_cannot_be_continued_is_kept_and_a_new_one_made(src, name, what):
    """Whatever is at the evidence path now was written over a good copy of the disk that was there before."""
    cid, eid = add(src)
    first = src.read_bytes()
    old = run("image", cid, eid, engine=name)["result"]
    old_file, old_map = Path(old["dest"]), Path(old["map_file"])
    if what == "no map":
        old_map.unlink()
    else:
        old_map.write_text(old_map.read_text()[:9])
    src.write_bytes(os.urandom(len(first)))
    j = run("image", cid, eid, engine=name)
    assert j["status"] == "done", j
    new = Path(j["result"]["dest"])
    assert new != old_file and new.read_bytes() == src.read_bytes() and old_file.read_bytes() == first
    assert old_file.name in j["result"]["kept"][0]
    again = run("image", cid, eid, engine=name)["result"]
    assert again["dest"] == str(new)  # the new one is the copy from now on


def test_a_map_that_says_more_than_the_image_holds_is_not_believed(src, tmp_path):
    out = tmp_path / "o.dd"
    imaging.image(imaging.FileReader(src), out, src)
    os.truncate(out, 100_000)
    with pytest.raises(imaging.NotContinued):
        imaging.image(imaging.FileReader(src), out, src)


def test_a_file_that_was_exchanged_is_noticed_even_with_the_same_time(src, tmp_path):
    out, n, when = tmp_path / "o.dd", iter(range(3)), src.stat().st_mtime_ns
    reader = imaging.FileReader(src)
    assert imaging.image(reader, out, src, should_stop=lambda: next(n, None) is None)["status"] == "paused"
    reader.close()  # Windows does not delete an open file
    src.unlink()
    src.write_bytes(os.urandom(400_000))
    os.utime(src, ns=(when, when))
    with pytest.raises(safety.SafetyError):
        imaging.image(imaging.FileReader(src), out, src)


class PowerCut(BaseException):
    pass


@open_files
@pytest.mark.parametrize("cut", [1, 3, 5])
def test_after_a_power_cut_nothing_is_missing(src, tmp_path, monkeypatch, cut):
    """The map reached the disk before the image did: the missing part stayed zero in a copy reported as complete.
    What survives here: of a file its size, of its content only what was synced, and the newest map."""
    out, on_disk = tmp_path / "o.dd", {}
    fsync = os.fsync

    def synced(fd):
        fsync(fd)
        p = file_of(fd)
        if p and os.path.isfile(p):
            on_disk[p] = open(p, "rb").read()

    class Pulled(imaging.FileReader):
        n = 0

        def pread(self, off, k):
            self.n += 1
            if self.n > cut:
                raise PowerCut
            return super().pread(off, k)
    monkeypatch.setattr(os, "fsync", synced)
    monkeypatch.setattr(imaging, "SAVE_EVERY", -1)  # after every block
    with pytest.raises(PowerCut):
        imaging.image(Pulled(src), out, src)
    monkeypatch.undo()
    out.write_bytes(on_disk.get(str(out), b"").ljust(out.stat().st_size, b"\0"))
    assert sum(b - a for a, b, t in json.loads((tmp_path / "o.dd.map.json").read_text())["map"] if t == "+") == cut * 65536
    r = imaging.image(imaging.FileReader(src), out, src)
    assert r["status"] == "done" and r["sha256"] == sha(src) == sha(out)


def test_output_that_is_lost_later_ends_the_job(src, tmp_path, monkeypatch):
    """A stick that takes the data and fails when it is really written: only a sync tells."""
    def lost(fd):
        raise OSError(5, "I/O error")
    monkeypatch.setattr(os, "fsync", lost)
    with pytest.raises(OSError):
        imaging.image(imaging.FileReader(src), tmp_path / "o.dd", src)


class Losing:
    """An output disk that takes the data and fails when it is really written. The kernel tells each open file once: ddrescue hears
    of it and says nothing, and a file that is opened afterwards never hears of it."""

    def __init__(self, monkeypatch):
        self.listening, real_run, real_fsync = None, adapters.run_on, os.fsync

        def files():
            fds = range(3, 1024) if winplat.IS_WINDOWS else map(int, os.listdir("/proc/self/fd"))
            return {fd: p for fd in fds if (p := file_of(fd))}

        def run_on(src, cmd, **kw):
            before = files()
            r = real_run(src, cmd, **kw)
            self.listening = before
            return r

        def fsync(fd):
            if self.listening and str(self.out) == self.listening.get(fd):
                raise OSError(5, "I/O error")
            real_fsync(fd)
        monkeypatch.setattr(adapters, "run_on", run_on)
        monkeypatch.setattr(os, "fsync", fsync)


@ddrescue
@open_files
def test_ddrescue_output_that_is_lost_later_ends_the_job(src, tmp_path, monkeypatch):
    disk_ = Losing(monkeypatch)
    disk_.out = out = tmp_path / "o.dd"
    with pytest.raises(OSError):
        adapters.ddrescue_image(src, out)
    monkeypatch.undo()
    with pytest.raises(imaging.NotContinued):  # its map calls everything copied: never to be believed again
        adapters.ddrescue_image(src, out)


@both_engines
def test_a_disk_that_failed_and_is_read_only_now_says_what_happened(src, tmp_path, monkeypatch, name):
    """Linux mounts a disk read-only after such an error. Cleaning up fails there too, and hid the reason."""
    out, failed, unlink = tmp_path / "o.dd", [], Path.unlink

    def fsync(fd):
        if failed or os.fstat(fd).st_size == src.stat().st_size:
            failed.append(fd)
            raise OSError(5, "I/O error")

    def refuse(self, missing_ok=False):
        if failed:
            raise OSError(30, "Read-only file system")
        unlink(self, missing_ok)
    monkeypatch.setattr(os, "fsync", fsync)
    monkeypatch.setattr(Path, "unlink", refuse)
    with pytest.raises(OSError, match="could not write it"):
        adapters.ddrescue_image(src, out) if name == "ddrescue" else imaging.image(imaging.FileReader(src), out, src)


@ddrescue
@open_files
def test_a_finished_ddrescue_copy_survives_a_power_cut(src, tmp_path, monkeypatch):
    """Map and note were still in memory only: empty after a power cut, and the good copy was made all over again."""
    synced, fsync = set(), os.fsync
    monkeypatch.setattr(os, "fsync", lambda fd: (fsync(fd), synced.add(file_of(fd))))
    adapters.ddrescue_image(src, tmp_path / "o.dd")
    assert {str(tmp_path / f"o.dd{x}") for x in ("", ".ddrescue.map", ".source.json")} <= synced


def test_a_disk_that_was_full_from_the_start(src, tmp_path, monkeypatch):
    """An empty .part file stayed behind, and every later run failed with FileNotFoundError because of it."""
    (tmp_path / "o.dd.map.json.part").write_bytes(b"")
    assert imaging.image(imaging.FileReader(src), tmp_path / "o.dd", src)["sha256"] == sha(src)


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


@pytest.fixture
def device(src, tmp_path, monkeypatch):
    """/dev/sdb is whatever was plugged in last. `copy(content, serial, stop)` plugs a disk in and presses 'start'."""
    monkeypatch.setattr(safety, "is_block_device", lambda p: str(p) == str(src))
    monkeypatch.setattr(safety, "check_output_dir", lambda d, s: d)
    out = tmp_path / "o.dd"

    def copy(content, serial, stop=99, reader=imaging.FileReader):
        src.write_bytes(content)
        monkeypatch.setattr(imaging, "_serial", lambda p: serial)
        n = iter(range(stop))
        return imaging.image(reader(src), out, src, should_stop=lambda: next(n, None) is None)["status"]
    copy.out = out
    return copy


def test_another_serial_number_asks_for_a_full_comparison(src, device):
    """Another disk, or the same one behind another USB adapter. Only the content tells, all of it."""
    first = src.read_bytes()
    assert device(first, "A1", stop=5) == "paused"
    other = bytearray(first)
    other[200_000] ^= 1
    with pytest.raises(safety.SafetyError):
        device(bytes(other), "B2")

    class Weaker(imaging.FileReader):
        def pread(self, off, n):
            if off < 4096:
                raise OSError(5, "I/O error")
            return super().pread(off, n)
    assert device(first, "B2", reader=Weaker) == "done" and device.out.read_bytes() == first  # a place that failed since tells nothing


def test_a_clone_with_a_few_other_files_is_another_disk(src, device):
    """Two disks made from one master image are alike in most places."""
    first = os.urandom(24 << 20)
    other = bytearray(first)
    other[17_000_000:17_030_000] = bytes(30_000)
    assert device(first, None, stop=330) == "paused"
    with pytest.raises(safety.SafetyError):
        device(bytes(other), None, stop=9999)


def test_comparing_gives_up_on_a_disk_that_fails_everywhere(src, device):
    """Each failed read of a dying disk can take many seconds."""
    reads = []

    class Failing(imaging.FileReader):
        def pread(self, off, n):
            reads.append(off)
            if off >= 4096:
                raise OSError(5, "I/O error")
            return super().pread(off, n)
    first = os.urandom(24 << 20)
    assert device(first, None, stop=330) == "paused"
    reads.clear()
    device(first, None, stop=30, reader=Failing)
    assert len(reads) < 300


def test_a_disk_that_was_unplugged_is_not_full_of_bad_sectors(src, tmp_path):
    """Every read fails from then on. The rest was marked as bad, the job was "done", and nothing ever tried it again."""
    class Unplugged(imaging.FileReader):
        gone = False

        def pread(self, off, n):
            if self.gone or off >= 200_000:
                self.gone = True
                raise OSError(5, "I/O error")
            return super().pread(off, n)
    out = tmp_path / "o.dd"
    with pytest.raises(OSError, match="no longer answers"):
        imaging.image(Unplugged(src), out, src)
    r = imaging.image(imaging.FileReader(src), out, src)
    assert r["bad_bytes"] == 0 and r["sha256"] == sha(src)


def test_an_unplugged_disk_is_noticed_in_the_second_pass_too(src, tmp_path):
    class Worse(imaging.FileReader):
        n = 0

        def pread(self, off, n):
            self.n += off < 65536 and n == 512
            if self.n > 20 or off < 65536 and n > 512:
                raise OSError(5, "I/O error")
            return super().pread(off, n)
    out = tmp_path / "o.dd"
    with pytest.raises(OSError, match="no longer answers"):
        imaging.image(Worse(src), out, src)
    r = imaging.image(imaging.FileReader(src), out, src)
    assert r["bad_bytes"] == 0 and r["sha256"] == sha(src)


@pytest.mark.parametrize("made_by", ["this version", "v0.3.1"])
def test_a_copy_without_the_end_of_the_disk_says_so_and_goes_on(tmp_path, monkeypatch, made_by):
    """An image file on a disk that hangs, behind a program that answers from its own memory (ntfs-3g): it looks like a disk with a
    dead end. The copy was called finished, and starting again gave the same one back."""
    src = tmp_path / "src.img"
    src.write_bytes(os.urandom(3 << 20))
    cid, eid = add(src)
    real, asked = imaging.FileReader.pread, []

    def pread(self, off, n):
        if off + n > 1 << 20:
            asked.append(off)
            raise OSError(5, "I/O error")
        return real(self, off, n)
    monkeypatch.setattr(imaging.FileReader, "pread", pread)
    j = run("image", cid, eid)
    assert j["status"] == "done" and j["result"]["bad_bytes"] == 2 << 20 and "start again" in j["result"]["limits"][0]
    dest = Path(j["result"]["dest"])
    if made_by == "v0.3.1":
        m = dest.with_name(dest.name + ".map.json")
        m.write_text(json.dumps({k: v for k, v in json.loads(m.read_text()).items() if k != "source"}))
    asked.clear()
    again = run("image", cid, eid)["result"]  # still dead: the same copy, without asking for all of it again
    assert again["sha256"] == j["result"]["sha256"] and len(again["limits"]) == 1 and len(asked) <= 3
    monkeypatch.setattr(imaging.FileReader, "pread", real)
    r = run("image", cid, eid)["result"]
    assert r["dest"] == str(dest) and r["bad_bytes"] == 0 and r["source_match"] is True and not r["limits"]


@pytest.mark.parametrize("rows, end", [([[0, 4 << 20, "+"]], 0), ([[0, 1 << 20, "+"], [1 << 20, 4 << 20, "B"]], 3 << 20),
                                       ([[0, 1 << 20, "+"], [1 << 20, 2 << 20, "-"], [2 << 20, 4 << 20, "B"]], 3 << 20),
                                       ([[0, 1 << 20, "B"], [1 << 20, 4 << 20, "+"]], 0), ([[0, 4 << 20, "B"]], 4 << 20)])
def test_the_part_at_the_end_that_was_not_read(rows, end):
    assert imaging.summary({"size": 4 << 20, "map": rows})["unread_end"] == end


@pytest.mark.parametrize("serial", [None, "DOCK"])
@pytest.mark.parametrize("start", ["different", "blank", "same first sector, different files", "erased flash"])
def test_another_disk_is_noticed_whatever_the_dock_says(src, device, serial, start):
    """A USB dock can report its own serial number for every disk in it, and the start of a disk is often empty."""
    first, other = bytearray(os.urandom(400_000)), bytearray(os.urandom(400_000))
    if start == "blank":
        first[:300_000] = bytes(300_000)
    if start == "erased flash":
        first[:300_000] = b"\xff" * 300_000
        other[:100_000] = b"\xff" * 100_000
    if start.startswith("same"):
        for d, name in ((first, b"A"), (other, b"B")):
            d[512:300_000] = bytes(299_488)
            d[70_000:70_010] = name * 10
        other[:512] = first[:512]
    assert device(bytes(first), serial, stop=4) == "paused"
    with pytest.raises(safety.SafetyError):
        device(bytes(other), serial)
    assert device(bytes(first), serial) == "done" and device.out.read_bytes() == first
    with pytest.raises(safety.SafetyError):  # a finished copy is not the copy of the other disk either
        device(bytes(other), serial)


def test_the_same_data_so_far_is_the_same_copy(src, device):
    """Two disks that are alike in everything that was copied: whichever is there now, the result is its copy."""
    first, other = bytes(300_000) + os.urandom(100_000), bytes(300_000) + os.urandom(100_000)
    assert device(first, None, stop=3) == "paused"
    assert device(other, None) == "done" and device.out.read_bytes() == other


@pytest.mark.parametrize("start", [os.urandom(200_000), bytes(200_000)])
def test_a_place_that_failed_since_does_not_end_the_copy(src, device, start):
    """It was copied while it could be read. The message used to say that this is another disk, for ever."""
    first = start + os.urandom(200_000)

    class Weaker(imaging.FileReader):
        def pread(self, off, n):
            if off < 4096:
                raise OSError(5, "I/O error")
            return super().pread(off, n)

    class Dead(imaging.FileReader):
        def pread(self, off, n):
            raise OSError(5, "I/O error")
    assert device(first, "A1", stop=3) == "paused"
    with pytest.raises(safety.SafetyError, match="cannot be read"):
        device(first, "A1", reader=Dead)
    assert device(first, "A1", reader=Weaker) == "done" and device.out.read_bytes() == first


@pytest.mark.parametrize("serial", ["A1", "B2"], ids=["same dock", "another dock"])
@pytest.mark.parametrize("dead", [9, 20])
def test_a_disk_whose_start_has_died_since(src, device, serial, dead):
    """The rest is as it was. The first places asked were all in the dead part, and the copy could never be continued."""
    first, other, places = os.urandom(24 << 20), os.urandom(24 << 20), []

    class Weaker(imaging.FileReader):
        def pread(self, off, n):
            if off < dead << 20:
                raise OSError(5, "I/O error")
            places.append(off) if n == imaging.PIECE else None
            return super().pread(off, n)
    assert device(first, "A1", stop=350) == "paused"
    with pytest.raises(imaging.NameTaken):
        device(other, serial, stop=9999, reader=Weaker)
    places.clear()
    assert device(first, serial, stop=9999, reader=Weaker) == "done" and device.out.read_bytes() == first
    assert len(places) > 1, places  # one place that is the same would be weak evidence


def test_comparing_a_long_blank_copy_can_be_stopped(src, device):
    first = bytes(400_000)
    assert device(first, None, stop=5) == "paused"
    before = device.out.with_name("o.dd.map.json").read_bytes()
    assert device(first, None, stop=0) == "paused" and device.out.with_name("o.dd.map.json").read_bytes() == before


def test_comparing_a_copy_of_v031_shows_progress(tmp_path):
    """The release notes ask for exactly this: hours with a large disk, at 0 % and without a way to stop it."""
    src, out, seen = tmp_path / "src.img", tmp_path / "o.dd", []
    src.write_bytes(os.urandom(4 << 20))
    imaging.image(imaging.FileReader(src), out, src)
    m = tmp_path / "o.dd.map.json"
    m.write_text(json.dumps({k: v for k, v in json.loads(m.read_text()).items() if k != "source"}))
    imaging.image(imaging.FileReader(src), out, src, progress=seen.append)
    assert len(seen) == 5 and seen == sorted(seen) and 0 < seen[1] < 1 == seen[-1]


@ddrescue
@pytest.mark.skipif(not safety.REAL_DEVICES, reason="devices are refused here")
def test_an_interrupted_ddrescue_copy_of_a_device_is_continued(src, tmp_path, monkeypatch):
    """ddrescue lets the copy grow as it writes: a file shorter than the disk is not a copy of another disk."""
    monkeypatch.setattr(safety, "is_block_device", lambda p: str(p) == str(src))
    monkeypatch.setattr(safety, "check_output_dir", lambda d, s: d)
    monkeypatch.setattr(imaging, "_serial", lambda p: "A1")
    out, m = tmp_path / "o.dd", tmp_path / "o.dd.ddrescue.map"
    adapters.ddrescue_image(src, out)
    os.truncate(out, 102_400)
    m.write_text("0x19000 ?\n0x0 0x19000 +\n0x19000 0x48A80 ?\n")  # 102,400 of 400,000 bytes
    first = src.read_bytes()
    src.write_bytes(os.urandom(400_000))  # another disk in the same dock
    with pytest.raises(safety.SafetyError):
        adapters.ddrescue_image(src, out)
    src.write_bytes(first)
    adapters.ddrescue_image(src, out)
    assert sha(out) == sha(src)


@ddrescue
def test_ddrescue_is_not_left_waiting_for_an_answer(src, tmp_path, monkeypatch):
    """When the map cannot be written (full disk) ddrescue asks what to do and reads the answer from standard input. Without one
    it asked again and again, for up to a day."""
    if winplat.IS_WINDOWS:
        asks = tmp_path / "ddrescue.cmd"
        asks.write_text('@echo off\nset /p a=\nif "%a%"=="q" (echo Error writing mapfile>&2 & exit /b 1)\nping -n 60 127.0.0.1 >nul\n')
    else:
        asks = tmp_path / "ddrescue"
        asks.write_text('#!/bin/sh\nread a; [ "$a" = q ] && { echo "Error writing mapfile" >&2; exit 1; }; sleep 60\n')
    asks.chmod(0o755)
    monkeypatch.setattr(adapters, "require", lambda name: {"path": str(asks)})
    with pytest.raises(RuntimeError, match="Error writing mapfile"):
        adapters.ddrescue_image(src, tmp_path / "o.dd", timeout=5)


@ddrescue
def test_a_ddrescue_copy_is_as_long_as_the_disk(src, tmp_path, monkeypatch):
    """Unreadable sectors at the very end: ddrescue ends the file before them, and the image was smaller than the disk."""
    out = tmp_path / "o.dd"

    def run_on(_, cmd, **kw):
        out.write_bytes(src.read_bytes()[:399_360])
        (tmp_path / "o.dd.ddrescue.map").write_text("0x61800 +\n0x0 0x61800 +\n0x61800 0x280 -\n")
        return subprocess.CompletedProcess(cmd, 0, "", "")
    monkeypatch.setattr(adapters, "run_on", run_on)
    rows, _, _ = adapters.ddrescue_image(src, out)
    assert rows[-1] == [399_360, 400_000, "B"] and out.read_bytes() == src.read_bytes()[:399_360] + bytes(640)


@both_engines
def test_a_finished_copy_is_compared_with_the_registered_hash(src, name):
    """The last net: whatever went wrong on the way, a complete copy has the hash the evidence was registered with."""
    cid, eid = add(src)
    r = run("image", cid, eid, engine=name)["result"]
    assert r["source_match"] is True and not r.get("limits")
    out = Path(r["dest"])
    data = bytearray(out.read_bytes())
    data[300_000] ^= 1
    out.write_bytes(data)
    j = run("image", cid, eid, engine=name)
    assert j["result"]["source_match"] is False and j["gaps"] == 1 and "the output disk lost data" in j["result"]["limits"][0]
    j = run("image", cid, eid, engine=name, fresh=True)  # the button beside it
    assert j["result"]["source_match"] is True and j["result"]["dest"] != r["dest"]
    assert out.read_bytes() == data


def test_an_e01_is_compared_with_the_registered_hash_too(src):
    """It was compared with what the source holds now: "matches the source" for a file that was changed since."""
    if not engines.detect("ewf_tools")["available"]:
        pytest.skip("ewf-tools not installed")
    src.write_bytes(os.urandom(409_600))  # whole sectors: ewfverify fails on others
    cid, eid = add(src)
    j = run("image", cid, eid, engine="e01")
    assert j["result"]["md5_match"] and not j["gaps"]
    src.write_bytes(os.urandom(409_600))
    j = run("image", cid, eid, engine="e01", fresh=True)
    assert j["status"] == "done" and j["gaps"] == 1 and "registered" in j["result"]["limits"][0]


@pytest.mark.skipif(not safety.REAL_DEVICES, reason="devices are refused here")
def test_a_copy_continued_on_a_disk_with_bad_sectors_says_what_was_compared(src, monkeypatch):
    """Without a hash to compare, a clone that took the place of the disk would go unnoticed: say so."""
    cid, eid = add(src)
    monkeypatch.setattr(safety, "is_block_device", lambda p: str(p) == str(src))
    monkeypatch.setattr(safety, "check_output_dir", lambda d, s: Path(d))
    real, stop = imaging.FileReader.pread, []

    def pread(self, off, n):
        if off < 100_000 < off + n:
            raise OSError(5, "I/O error")
        if off >= 200_000 and not stop:
            stop.append([e.set() for e in jobs._stops.values()])
        return real(self, off, n)
    monkeypatch.setattr(imaging.FileReader, "pread", pread)
    assert run("image", cid, eid)["status"] == "cancelled"
    for _ in range(2):  # and when the finished copy is asked for again
        r = run("image", cid, eid)["result"]
        assert r["source_match"] is None and r["bad_bytes"] == 512 and len(r["limits"]) == 1 and "places" in r["limits"][0]


@both_engines
def test_a_changed_source_can_be_copied_anew(src, name):
    """Plugged in between stop and start, a desktop mounts the disk and changes it. There was no way on from the refusal."""
    cid, eid = add(src)
    first = run("image", cid, eid, engine=name)["result"]["dest"]
    old = Path(first).read_bytes()
    src.write_bytes(os.urandom(400_000))
    j = run("image", cid, eid, engine=name)
    assert j["status"] == "failed" and j["message"].startswith("NameTaken")
    j = run("image", cid, eid, engine=name, fresh=True)
    new = j["result"]["dest"]
    assert j["status"] == "done" and new != first and Path(new).read_bytes() == src.read_bytes() and Path(first).read_bytes() == old
    db.ex("UPDATE jobs SET status='interrupted' WHERE id=?", (j["id"],))
    c.post(f"/api/jobs/{j['id']}/resume")
    assert jobs.wait(j["id"])["result"]["dest"] == new  # resumed: the same new file, not one more
    assert run("image", cid, eid, engine=name)["result"]["dest"] == new


@both_engines
def test_the_copy_of_the_right_disk_is_found_again(src, name):
    """"New file" was pressed while the wrong disk was connected. Only the newest file was looked at, so the first copy, hours of
    work on a failing disk, could not be continued any more."""
    cid, eid = add(src)
    right, wrong = src.read_bytes(), os.urandom(400_000)
    first = run("image", cid, eid, engine=name)["result"]["dest"]
    src.write_bytes(wrong)
    other = run("image", cid, eid, engine=name, fresh=True)["result"]["dest"]
    src.write_bytes(right)
    j = run("image", cid, eid, engine=name)
    assert j["status"] == "done" and j["result"]["dest"] == first and Path(first).read_bytes() == right
    src.write_bytes(wrong)
    assert run("image", cid, eid, engine=name)["result"]["dest"] == other and Path(other).read_bytes() == wrong
    src.write_bytes(os.urandom(400_000))  # a third one: neither
    j = run("image", cid, eid, engine=name)
    assert j["status"] == "failed" and j["message"].startswith("NameTaken")
    assert Path(first).read_bytes() == right and Path(other).read_bytes() == wrong


@both_engines
def test_a_stopped_copy_that_became_evidence_is_kept(src, name):
    """Somebody registers the unfinished copy to look inside. It must not change, and the copy must still be possible."""
    cid, eid = add(src)
    dest = Path(run("image", cid, eid, engine=name)["result"]["dest"])
    os.truncate(dest, 200_704)
    if name == "dfc":
        m = dest.with_name(dest.name + ".map.json")
        m.write_text(json.dumps({**json.loads(m.read_text()), "phase": 1, "map": [[0, 200_704, "+"], [200_704, 400_000, "?"]]}))
    else:
        dest.with_name(dest.name + ".ddrescue.map").write_text("0x31000 ?\n0x0 0x31000 +\n0x31000 0x30A80 ?\n")
    c.post(f"/api/cases/{cid}/evidence", json={"path": str(dest)})
    before = sha(dest)
    j = run("image", cid, eid, engine=name)
    assert j["status"] == "done" and j["result"]["sha256"] == sha(src) and j["result"]["dest"] != str(dest) and sha(dest) == before


@ddrescue
def test_a_finished_ddrescue_copy_can_be_evidence(src):
    cid, eid = add(src)
    dest = run("image", cid, eid, engine="ddrescue")["result"]["dest"]
    c.post(f"/api/cases/{cid}/evidence", json={"path": dest})
    j = run("image", cid, eid, engine="ddrescue")
    assert j["status"] == "done" and j["result"]["dest"] == dest and j["result"]["sha256"] == sha(src)


def test_two_jobs_do_not_write_to_one_file(src, tmp_path, monkeypatch):
    other = tmp_path / "other.img"
    other.write_bytes(os.urandom(400_000))
    (cid, eid), (cid2, eid2) = add(src), add(other)
    real, together = imaging.FileReader.pread, threading.Event()
    monkeypatch.setattr(imaging.FileReader, "pread", lambda self, off, n: (together.wait(5), real(self, off, n))[1])
    dest = str(tmp_path / "same.dd")
    first = jobs.submit("image", {"evidence_id": eid, "dest": dest}, cid)
    while not Path(dest).exists():
        time.sleep(0.01)
    j = jobs.wait(jobs.submit("image", {"evidence_id": eid2, "dest": dest}, cid2))
    together.set()
    assert j["status"] == "failed" and jobs.wait(first)["result"]["sha256"] == sha(src) == sha(Path(dest))


@both_engines
def test_deleting_an_older_copy_changes_nothing(src, name):
    """To make room. The numbers were counted up to the first one that is missing, and the newest copy was forgotten."""
    cid, eid = add(src)
    dest = [Path(run("image", cid, eid, engine=name, fresh=i > 0)["result"]["dest"]) for i in range(3)]
    for f in dest[1].parent.glob(dest[1].name + "*"):
        f.unlink()
    assert run("image", cid, eid, engine=name)["result"]["dest"] == str(dest[2])
    assert run("image", cid, eid, engine=name, fresh=True)["result"]["dest"] not in map(str, dest)


def test_new_file_pressed_twice_makes_one_file(src, monkeypatch):
    """The second press took the file of the first for an old copy, and a failing disk was read twice at the same time."""
    cid, eid = add(src)
    first = Path(run("image", cid, eid)["result"]["dest"])
    real, go = imaging.FileReader.pread, threading.Event()
    monkeypatch.setattr(imaging.FileReader, "pread", lambda self, off, n: (go.wait(5), real(self, off, n))[1])
    j = jobs.submit("image", {"evidence_id": eid, "fresh": True}, cid)
    while not first.with_name(f"ev{eid}.dfc.dd").exists():
        time.sleep(0.01)
    second = run("image", cid, eid, fresh=True)
    plain = run("image", cid, eid)
    go.set()
    assert jobs.wait(j)["status"] == "done" and "another job" in second["message"] and "another job" in plain["message"]
    assert not any(x["message"].startswith("NameTaken") for x in (second, plain))  # there is nothing to decide, only to wait
    assert sorted(p.name for p in first.parent.glob("*.dd")) == [f"ev{eid}.dd", f"ev{eid}.dfc.dd"]


def test_a_file_name_of_your_own_and_a_new_file_exclude_each_other(src, tmp_path):
    cid, eid = add(src)
    j = run("image", cid, eid, dest=str(tmp_path / "mine.dd"), fresh=True)
    assert j["status"] == "failed" and "another name" in j["message"] and not (tmp_path / "mine.dd").exists()


@pytest.mark.skipif(not engines.detect("ewf_tools")["available"], reason="ewf-tools not installed")
def test_an_e01_can_be_made_during_a_copy(src, monkeypatch):
    """They share the stem of the name, not the file."""
    cid, eid = add(src)
    real, go = imaging.FileReader.pread, threading.Event()
    monkeypatch.setattr(imaging.FileReader, "pread", lambda self, off, n: (go.wait(5), real(self, off, n))[1])
    j = jobs.submit("image", {"evidence_id": eid}, cid)
    while not (services.case_dir(cid) / "images" / f"ev{eid}.dd").exists():
        time.sleep(0.01)
    e01 = run("image", cid, eid, engine="e01")
    go.set()
    assert e01["status"] == "done", e01
    assert jobs.wait(j)["status"] == "done"


def test_a_hash_that_was_finished_during_the_copy_is_compared(src, monkeypatch):
    """Imaging started right after registering: the first hash was still running, and the comparison was left out silently."""
    cid, eid = add(src)
    want = services.evidence(eid)["sha256"]
    db.ex("UPDATE evidence SET sha256=NULL WHERE id=?", (eid,))
    real = imaging.image
    monkeypatch.setattr(imaging, "image", lambda *a, **k: (db.ex("UPDATE evidence SET sha256=? WHERE id=?", (want, eid)), real(*a, **k))[1])
    assert run("image", cid, eid)["result"]["source_match"] is True


def test_a_copy_with_gaps_has_no_hash_to_compare(src):
    cid, eid = add(src)
    real = imaging.FileReader.pread
    try:
        imaging.FileReader.pread = lambda self, off, n: real(self, off, n) if off // 512 != 100 and not off <= 51_200 < off + n else b""
        r = run("image", cid, eid)["result"]
    finally:
        imaging.FileReader.pread = real
    assert r["bad_bytes"] == 512 and r["source_match"] is None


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
