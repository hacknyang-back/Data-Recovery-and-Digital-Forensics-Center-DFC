"""Damaged-disk imaging in the GNU ddrescue style: fast pass skipping errors, then sector retries, with a
resumable JSON map. Uses ddrescue itself when installed (adapter), else this built-in imager."""
import hashlib
import json
import os
import time
from pathlib import Path

from . import safety, winplat

SECTOR = 512
SAVE_EVERY = 5  # seconds between writes of the progress map


class SimulatedBadReader:
    """Lab-only source that fails reads touching the manifest's bad sectors (no real hardware needed)."""

    def __init__(self, path, bad):
        self.f = open(path, "rb")
        self.size = os.path.getsize(path)
        self.bad = [(b["lba"] * SECTOR, (b["lba"] + b["count"]) * SECTOR) for b in bad]

    def pread(self, off, n):
        for lo, hi in self.bad:
            if off < hi and off + n > lo:
                raise OSError(5, "simulated I/O error")
        self.f.seek(off)
        return self.f.read(n)

    def close(self):
        self.f.close()


class OldCopyDiffers(safety.SafetyError):
    """A copy that v0.3.1 started does not match the source. That version noted neither which source a copy belongs to nor
    reads that came back incomplete, so this can be another disk or a gap it reported as read."""


class FileReader:
    def __init__(self, path):
        safety.unchanged_link(path)
        # never anything but read-only on the source; O_BINARY because Windows would translate line ends otherwise
        self.fd = os.open(path, os.O_RDONLY | getattr(os, "O_BINARY", 0))
        self.size = os.lseek(self.fd, 0, os.SEEK_END)

    def pread(self, off, n):
        if hasattr(os, "pread"):
            return os.pread(self.fd, n, off)
        os.lseek(self.fd, off, os.SEEK_SET)  # Windows: one reader per job, so the shared position is safe
        return os.read(self.fd, n)

    def close(self):
        if self.fd is not None:
            os.close(self.fd)
            self.fd = None


def _merge(m):
    m.sort()
    out = []
    for a, b, s in m:
        if out and out[-1][2] == s and out[-1][1] == a:
            out[-1][1] = b
        else:
            out.append([a, b, s])
    return out


def _read(reader, off, n):
    """Exactly `n` bytes or OSError. A disk that fails in the middle of a request returns the part before the bad sector
    without an error; taken as complete, the rest would be zeros in an image that claims to have been read."""
    data = reader.pread(off, n)
    if len(data) != n:
        raise OSError(5, f"short read at {off}: {len(data)} of {n} bytes")
    return data


def _serial(path):
    """Serial number of the disk behind a Linux device as udev recorded it, None when unknown. Nothing is read from the disk."""
    try:
        dev = os.stat(path).st_rdev
        with open(f"/run/udev/data/b{os.major(dev)}:{os.minor(dev)}", encoding="utf-8", errors="replace") as f:
            return next((ln[12:].strip() for ln in f if ln.startswith("E:ID_SERIAL=")), None)
    except (OSError, AttributeError):  # no udev; os.major does not exist on Windows
        return None


def source_id(path, size):
    """What a progress map belongs to. Cheap on purpose: a failing disk must not be read again just to be recognised."""
    who = {"path": winplat.strip_extended(str(path)), "size": size, "mtime_ns": None}
    if safety.is_block_device(path):
        return {**who, "serial": _serial(path)}
    try:
        who["mtime_ns"] = os.stat(path).st_mtime_ns
    except OSError:
        pass
    return who


def _same_samples(reader, dest, rows, most=16, n=4096):
    """Compare a few already copied places that hold data. /dev/sdb is whatever disk was plugged in last, and two sticks of
    one model have the same size: the name does not say that it is still the same disk."""
    good = [r for r in rows if r[2] == "+" and r[1] - r[0] >= n]
    total, left = sum(b - a for a, b, _ in good), most
    with open(dest, "rb") as f:
        for a, b, _ in good:
            for at in range(a, b - n + 1, max(n, total // 256 // 512 * 512)):
                f.seek(at)
                ours = f.read(n)
                if ours.strip(b"\0"):  # empty areas are alike on every disk
                    if ours != _read(reader, at, n):
                        return False
                    left -= 1
                    if not left:
                        return True
    return True


def check_same_source(saved, source_path, reader, dest, rows):
    """A copy in progress may only be continued from the source it was started with; otherwise the result would be a mix
    of two disks that is reported as a good image. Maps without that note (v0.3.1) are compared by content."""
    now, device = source_id(source_path, reader.size), safety.is_block_device(source_path)
    if saved and not device and saved == now:
        return
    # the map always covers the whole source; the copy itself grows while ddrescue writes it
    same = os.path.getsize(dest) <= reader.size == max((b for _, b, _ in rows), default=0)
    try:
        if saved and device and saved.get("serial") and now["serial"]:
            same = same and saved["serial"] == now["serial"]
        elif saved and device:
            same = same and _same_samples(reader, dest, rows)
        else:
            with open(dest, "rb") as f:
                for a, b, s in rows:
                    while same and s == "+" and a < b:
                        n = min(1 << 20, b - a)
                        f.seek(a)
                        same = f.read(n) == _read(reader, a, n)
                        a += n
    except OSError:
        same = False
    if not same:
        raise (safety.SafetyError if saved else OldCopyDiffers)(
            "이 파일에는 다른 원본의 복제본이 들어 있어 이어서 쓰지 않습니다. 다른 이름으로 저장하세요 / "
            f"holds a copy of a different source, choose another name: {Path(dest).name}")


def refuse_foreign_output(dest, mpath):
    """A file without a progress map was not written by the imager: never replace it. In DFC's own case folder it is what
    an interrupted copy left before the first map (v0.3.1), unless the other imaging engine keeps a map for it."""
    if dest.exists() and dest.stat().st_size and not mpath.exists() and not (
            safety.in_cases(dest) and not any(Path(f"{dest}{x}").exists() for x in (".map.json", ".ddrescue.map"))):
        raise safety.SafetyError("이미 있는 파일은 덮어쓰지 않습니다. 다른 이름으로 저장하세요 / "
                                 f"will not replace an existing file, choose another name: {dest.name}")


def _load_map(mpath):
    try:
        state = json.loads(mpath.read_text(encoding="utf-8"))
        return {**state, "size": int(state["size"]), "phase": int(state["phase"]), "map": [[int(a), int(b), str(s)] for a, b, s in state["map"]]}
    except (ValueError, KeyError, TypeError):
        return damaged_map(mpath)


def _save_map(mpath, state):
    text = json.dumps(state)
    part = safety.check_output_file(str(mpath) + ".part", mpath.with_name(mpath.name.removesuffix(".map.json")))
    part.write_text(text, encoding="utf-8")
    try:
        os.replace(part, mpath)  # complete or as before: a crash right here must not cost the progress of hours
    except PermissionError:  # Windows: another program is looking at the old map
        mpath.write_text(text, encoding="utf-8")
        part.unlink(missing_ok=True)


def damaged_map(mpath):
    """Cut off by a crash or a full disk. Nobody knows what was copied: in DFC's own case folder copy everything again (None)."""
    if safety.in_cases(mpath):
        return None
    raise safety.SafetyError("진행 기록이 손상되어 어디까지 읽었는지 알 수 없습니다. 다른 이름으로 새로 저장하세요 / "
                             f"the progress map is damaged, start again under another name: {mpath.name}")


def image(reader, dest, source_path, block=64 * 1024, progress=None, should_stop=None):
    """Image `reader` to `dest` with map `dest.map.json`. Resumes if the map exists. Returns summary."""
    dest = safety.check_output_file(dest, source_path)
    mpath = safety.check_output_file(dest.with_suffix(dest.suffix + ".map.json"), source_path)
    size = reader.size
    refuse_foreign_output(dest, mpath)
    state = _load_map(mpath) if mpath.exists() and dest.exists() else None
    if state:
        check_same_source(state.get("source"), source_path, reader, dest, state["map"])
    else:  # no usable map, or the image itself was deleted: start over
        state = {"size": size, "phase": 1, "map": [[0, size, "?"]]}
    state["source"] = source_id(source_path, size)
    if state["phase"] < 3:  # a finished copy is only read again: it may be registered as evidence by now
        safety.refuse_protected(dest)
        done = _copy(reader, dest, mpath, state, block, progress, should_stop)
        if not done:
            return {"status": "paused", **summary(state)}
    h = hashlib.sha256()
    with open(dest, "rb") as f:
        while b := f.read(4 << 20):
            h.update(b)
    if progress:
        progress(1.0)
    return {"status": "done", "sha256": h.hexdigest(), "map_file": str(mpath), **summary(state)}


def _copy(reader, dest, mpath, state, block, progress, should_stop):
    """Both passes. False when it was asked to stop; the map then holds what is left."""
    size, saved_at = reader.size, 0.0
    _save_map(mpath, state)  # before the image exists: without a map the next run would take it for somebody else's file
    mode = "r+b" if dest.exists() else "wb"
    with open(dest, mode) as out:
        out.truncate(size)

        def save():
            nonlocal saved_at
            out.flush()  # the map must never be ahead of the image
            state["map"] = _merge(state["map"])
            _save_map(mpath, state)
            saved_at = time.monotonic()

        def mark(a, b, s):
            new = []
            for x, y, t in state["map"]:
                if y <= a or x >= b:
                    new.append([x, y, t])
                    continue
                if x < a:
                    new.append([x, a, t])
                if y > b:
                    new.append([b, y, t])
            new.append([a, b, s])
            state["map"] = _merge(new)

        def done_bytes():
            return sum(y - x for x, y, t in state["map"] if t != "?")

        def copy(off, n, failed):
            """Only a failed read says something about the source. A failed write (disk full) ends the job."""
            try:
                data = _read(reader, off, n)
            except OSError:
                mark(off, off + n, failed)
                return
            out.seek(off)
            out.write(data)
            mark(off, off + n, "+")

        # Phase 1: copy untried areas in big blocks; on error mark block '-' (to retry) and skip ahead
        if state["phase"] == 1:
            for x, y, t in [r[:] for r in state["map"] if r[2] == "?"]:
                off = x
                while off < y:
                    if should_stop and should_stop():
                        save()
                        return False
                    n = min(block, y - off)
                    copy(off, n, "-")
                    off += n
                    if progress:
                        progress(0.9 * done_bytes() / size)
                    if time.monotonic() - saved_at > SAVE_EVERY:  # a crash or power cut costs seconds, not the whole copy
                        save()
                save()
            state["phase"] = 2
            save()
        # Phase 2: retry failed blocks sector by sector to shrink the unreadable area
        for x, y, t in [r[:] for r in state["map"] if r[2] == "-"]:
            for off in range(x, y, SECTOR):
                if should_stop and should_stop():
                    save()
                    return False
                copy(off, min(SECTOR, y - off), "B")  # B: confirmed bad sector, left zero-filled in the image
            save()
        state["phase"] = 3
        save()
    return True


def summary(state):
    bad = [(x, y) for x, y, t in state["map"] if t in "B-"]
    return {"size": state["size"], "rescued": sum(y - x for x, y, t in state["map"] if t == "+"),
            "bad_bytes": sum(y - x for x, y in bad), "bad_sectors": [[x // SECTOR, (y - x) // SECTOR] for x, y in bad],
            "map": state["map"]}
