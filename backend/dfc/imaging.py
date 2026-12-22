"""Damaged-disk imaging in the GNU ddrescue style: fast pass skipping errors, then sector retries, with a
resumable JSON map. Uses ddrescue itself when installed (adapter), else this built-in imager."""
import hashlib
import json
import os
from pathlib import Path

from . import safety, winplat

SECTOR = 512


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


def source_id(path, size):
    """What a progress map belongs to. Cheap on purpose: a failing disk must not be read again just to be recognised."""
    try:
        mtime = None if safety.is_block_device(path) else os.stat(path).st_mtime_ns
    except OSError:
        mtime = None
    return {"path": winplat.strip_extended(str(path)), "size": size, "mtime_ns": mtime}


def check_same_source(saved, source_path, reader, dest, rows):
    """A copy in progress may only be continued from the source it was started with; otherwise the result would be a mix
    of two disks that is reported as a good image. Maps without that note (before v0.3.1 for Windows) are compared by content."""
    if saved and saved == source_id(source_path, reader.size):
        return
    same = os.path.getsize(dest) in (0, reader.size) and max((b for _, b, _ in rows), default=0) <= reader.size
    try:
        with open(dest, "rb") as f:
            for a, b, s in rows:
                while same and s == "+" and a < b:
                    n = min(1 << 20, b - a)
                    f.seek(a)
                    same = f.read(n) == reader.pread(a, n)
                    a += n
    except OSError:
        same = False
    if not same:
        raise safety.SafetyError("이 파일에는 다른 원본의 복제본이 들어 있어 이어서 쓰지 않습니다. 다른 이름으로 저장하세요 / "
                                 f"holds a copy of a different source, choose another name: {Path(dest).name}")


def refuse_foreign_output(dest, mpath):
    """A file without a progress map was not written by the imager: never replace it."""
    if dest.exists() and dest.stat().st_size and not mpath.exists():
        raise safety.SafetyError("이미 있는 파일은 덮어쓰지 않습니다. 다른 이름으로 저장하세요 / "
                                 f"will not replace an existing file, choose another name: {dest.name}")


def image(reader, dest, source_path, block=64 * 1024, progress=None, should_stop=None):
    """Image `reader` to `dest` with map `dest.map.json`. Resumes if the map exists. Returns summary."""
    dest = safety.check_output_file(dest, source_path)
    mpath = safety.check_output_file(dest.with_suffix(dest.suffix + ".map.json"), source_path)
    size = reader.size
    refuse_foreign_output(dest, mpath)
    if mpath.exists() and dest.exists():
        state = json.loads(mpath.read_text(encoding="utf-8"))
        check_same_source(state.get("source"), source_path, reader, dest, state["map"])
    else:  # no map, or the image itself was deleted: start over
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
    size = reader.size
    mode = "r+b" if dest.exists() else "wb"
    with open(dest, mode) as out:
        out.truncate(size)

        def save():
            state["map"] = _merge(state["map"])
            mpath.write_text(json.dumps(state), encoding="utf-8")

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

        # Phase 1: copy untried areas in big blocks; on error mark block '-' (to retry) and skip ahead
        if state["phase"] == 1:
            for x, y, t in [r[:] for r in state["map"] if r[2] == "?"]:
                off = x
                while off < y:
                    if should_stop and should_stop():
                        save()
                        return False
                    n = min(block, y - off)
                    try:
                        out.seek(off)
                        out.write(reader.pread(off, n))
                        mark(off, off + n, "+")
                    except OSError:
                        mark(off, off + n, "-")
                    off += n
                    if progress:
                        progress(0.9 * done_bytes() / size)
                save()
            state["phase"] = 2
            save()
        # Phase 2: retry failed blocks sector by sector to shrink the unreadable area
        for x, y, t in [r[:] for r in state["map"] if r[2] == "-"]:
            for off in range(x, y, SECTOR):
                if should_stop and should_stop():
                    save()
                    return False
                try:
                    out.seek(off)
                    out.write(reader.pread(off, SECTOR))
                    mark(off, off + SECTOR, "+")
                except OSError:
                    mark(off, off + SECTOR, "B")  # confirmed bad sector, left zero-filled in the image
            save()
        state["phase"] = 3
        save()
    return True


def summary(state):
    bad = [(x, y) for x, y, t in state["map"] if t in "B-"]
    return {"size": state["size"], "rescued": sum(y - x for x, y, t in state["map"] if t == "+"),
            "bad_bytes": sum(y - x for x, y in bad), "bad_sectors": [[x // SECTOR, (y - x) // SECTOR] for x, y in bad],
            "map": state["map"]}
