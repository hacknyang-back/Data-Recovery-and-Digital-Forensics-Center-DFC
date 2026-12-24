"""Damaged-disk imaging in the GNU ddrescue style: fast pass skipping errors, then sector retries, with a
resumable JSON map. Uses ddrescue itself when installed (adapter), else this built-in imager."""
import ctypes
import hashlib
import json
import os
import random
import time
from pathlib import Path

from . import safety, winplat

SECTOR = 512
RWF_NOWAIT = 8  # Linux, include/uapi/linux/fs.h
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


class NotContinued(safety.SafetyError):
    """The file at the destination is a copy that nobody can vouch for: its progress map is damaged or gone, or v0.3.1 started
    it and it does not match the source. That version noted neither which source a copy belongs to nor reads that came back
    incomplete, so it can be another disk or a gap reported as read. The file stays as it is, a new copy needs a new name."""

    def __init__(self, name, ko, en):
        super().__init__(f"{ko}. 다른 이름으로 새로 저장하세요 / {en}, choose another name: {name}")
        self.why = f"{ko} / {en}"


class NameTaken(safety.SafetyError):
    """The file at the destination belongs to something else, and only the user can tell whether to go on under a new name
    (the job parameter `fresh`)."""


class Busy(safety.SafetyError):
    def __init__(self, name):
        super().__init__(f"다른 작업이 지금 이 파일에 쓰고 있습니다. 끝난 뒤에 다시 하세요 / another job is writing to this file: {name}")


class _Stopped(Exception):
    pass


def forget(f):
    """Let the next reads of an open file come from the disk instead of from memory, where data can look fine that the disk lost.
    Windows can only do that with a closed file: forget_closed()."""
    if hasattr(os, "posix_fadvise"):
        os.posix_fadvise(f.fileno(), 0, 0, os.POSIX_FADV_DONTNEED)


def forget_closed(path):
    """The same for a file that is about to be opened (Linux: forget() after opening does it)."""
    if winplat.IS_WINDOWS:
        winplat.forget(path)


def sync(f):
    """From memory to the disk. Only this tells when a disk took data that it cannot keep."""
    try:
        os.fsync(f.fileno())
    except OSError as x:
        raise OSError(x.errno, "저장 디스크가 받은 데이터를 실제로 쓰지 못했습니다. 고장 났거나 실제 용량이 모자랄 수 있으니 다른 디스크에 저장하세요 / "
                               f"the output disk took the data but could not write it, use another disk ({x.strerror or x})") from x


def to_disk(path):
    """Really write a file that another program made."""
    with open(path, "r+b") as f:
        sync(f)
        forget(f)
    forget_closed(path)


def discard(path):
    """Delete after an error. A disk that has just failed may be read-only by now, and the first error is the one to report."""
    try:
        path.unlink(missing_ok=True)
    except OSError:
        pass


def names_to_disk(folder):
    try:  # where a folder can be synced
        fd = os.open(folder, os.O_RDONLY)
    except OSError:
        return
    try:
        os.fsync(fd)
    except OSError:
        pass
    finally:
        os.close(fd)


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

    def fileno(self):
        return self.fd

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
    name = winplat.strip_extended(str(path))
    if safety.is_block_device(path):
        return {"path": name, "size": size, "serial": _serial(path)}
    st = os.stat(path)  # the second time cannot be set, so an exchanged file does not pass for the old one
    changed = winplat.change_time(path) if winplat.IS_WINDOWS else st.st_ctime_ns
    return {"path": name, "size": size, "mtime_ns": st.st_mtime_ns, "ctime_ns": changed}


HEAD, PLACES, PIECE, FAILS = 8 << 20, 1024, 4096, 16


def _same(reader, at, ours):
    """Whether the source holds these bytes at `at`; None when it cannot be read there now, which tells nothing."""
    try:
        return ours == _read(reader, at, len(ours))
    except OSError:
        if len(ours) <= PIECE:
            return None
    step = max(PIECE, len(ours) // FAILS)  # a few places instead of all: every failed read can take seconds
    parts = {_same(reader, at + x, ours[x:x + PIECE]) for x in range(0, len(ours), step)}
    return False if False in parts else True if True in parts else None


def _blank(b):
    return b.count(b[:1]) == len(b)  # empty, erased or formatted: alike on every disk


def _samples(good):
    """Places spread over what was copied, blank ones too, and the start (partition table, volume ids). The places come in no
    order: where a part of the disk has died since, the first few already reach the rest."""
    head, left = [], HEAD
    for a, b in good:
        if left > 0:
            head.append((a, min(b, a + left)))
            left -= b - a
    step = max(PIECE, sum(b - a for a, b in good) // PLACES // SECTOR * SECTOR)
    places = [(at, min(b, at + PIECE)) for a, b in good for at in range(a, b, step)]
    random.Random(0).shuffle(places)
    return places + head


def _is_other_disk(reader, dest, good, tick):
    """Compare what was copied with the disk that is there now. /dev/sdb is whatever was plugged in last, two sticks of one model
    have the same size, and a USB dock may report its own serial number for every disk. A failing disk should not be read all
    over again, so this takes samples. When nothing but blank areas could be compared, everything that was copied is."""
    other, told, _ = _compare(reader, dest, _samples(good), tick)
    return other or bool(good) and not told and _compare(reader, dest, good, tick, known=True)[0]


def _compare(reader, dest, ranges, tick, known=False):
    """(a place differs, a place that holds data is the same, every place was asked). One that cannot be read now tells nothing,
    and after many of those nothing more is asked of the disk, later while few have answered. An error when none has, unless some
    did before (`known`)."""
    done, total, answered, failed, told = 0, sum(b - a for a, b in ranges) or 1, 0, 0, False
    pieces = ((at, min(b, at + (1 << 20))) for a, b in ranges for at in range(a, b, 1 << 20))
    forget_closed(dest)
    with open(dest, "rb") as f:
        forget(f)
        for a, b in pieces:
            if failed >= (FAILS if known or answered >= FAILS else 4 * FAILS):
                break
            tick(done / total)
            done += b - a
            f.seek(a)
            ours = f.read(b - a)
            same = _same(reader, a, ours)
            if same is False:
                return True, told, False
            answered += same is not None
            failed += same is None
            told = told or bool(same) and not _blank(ours)
    if failed and not answered and not known:
        raise safety.SafetyError("원본을 읽을 수 없어 복제하던 그 디스크인지 확인할 수 없습니다. 연결을 확인하세요 / "
                                 "the source cannot be read: nobody can tell whether it is the disk this copy belongs to")
    return False, told, failed < FAILS


def _has_gaps(reader, dest, rows, tick):
    """A copy of v0.3.1's own imager, compared as a whole. What cannot be read now counts too: it reported such gaps as read."""
    forget_closed(dest)
    with open(dest, "rb") as f:
        forget(f)
        for a, b, s in rows:
            for at in range(a, b if s == "+" else a, 1 << 20):
                tick(at / reader.size)
                f.seek(at)
                ours = f.read(min(1 << 20, b - at))
                try:
                    if ours != _read(reader, at, len(ours)):
                        return True
                except OSError:
                    return True
    return False


def check_same_source(saved, source_path, reader, dest, rows, tick=lambda part: None, short_reads=True):
    """A copy in progress may only be continued from the source it was started with; otherwise the result would be a mix
    of two disks that is reported as a good image. Maps without that note (v0.3.1) are compared by content; `short_reads`: they
    can call gaps copied. True when only a part was compared."""
    name = Path(dest).name
    # the map always covers the whole source; the copy itself grows while ddrescue writes it
    if max((b for _, b, s in rows if s == "+"), default=0) > os.path.getsize(dest):
        raise NotContinued(name, "복제본이 진행 기록보다 짧습니다", "the copy is shorter than its progress map says")
    now, device, partly = source_id(source_path, reader.size), safety.is_block_device(source_path), False
    if saved and not device and now["ctime_ns"] and all(saved.get(k) == v for k, v in now.items()):
        return False
    other = not os.path.getsize(dest) <= reader.size == max((b for _, b, _ in rows), default=0)
    copied = [(a, b) for a, b, s in rows if s == "+" and a < b]
    if other:
        pass
    elif not saved and short_reads:
        other = _has_gaps(reader, dest, rows, tick)
    elif saved and device and len({saved.get("serial"), now["serial"]} - {None}) < 2:
        other = _is_other_disk(reader, dest, copied, tick)
        partly = not other
    else:  # another serial number can be another USB adapter, another time a file that was moved: only all of the content tells
        other, _, all_asked = _compare(reader, dest, _samples(copied) + copied, tick)
        partly = not all_asked
    if other and not saved:
        raise NotContinued(name, "v0.3.1에서 만든 복제본이 지금 연결된 원본과 다릅니다. 빠진 곳이 있거나 다른 디스크의 복제본입니다",
                           "this copy made by v0.3.1 does not match the connected source, it has gaps or is a copy of another disk")
    if other:
        raise NameTaken(
            "이 복제본은 지금 연결된 원본과 내용이 달라 이어서 쓰지 않습니다. 다른 디스크가 연결됐거나, 그 사이에 원본이 바뀌었습니다"
            "(마운트만 해도 바뀝니다). 등록한 원본을 연결하고 다시 하거나, 새 파일로 처음부터 복제하세요 / "
            f"holds a copy of a different source, or the source changed since: connect the registered one or start a new file: {name}")
    return partly


def refuse_foreign_output(dest, mpath):
    """A file without a progress map is not ours to continue, and never replaced: somebody else's, or what v0.3.1 left when it
    was interrupted before its first map."""
    if dest.exists() and dest.stat().st_size and not mpath.exists():
        raise NotContinued(dest.name, "이미 있는 파일은 덮어쓰지 않습니다. 진행 기록이 없어 이어서 쓸 수도 없습니다",
                           "will not replace an existing file, and without a progress map it cannot be continued")


def _load_map(mpath):
    try:
        state = json.loads(mpath.read_text(encoding="utf-8"))
        return {**state, "size": int(state["size"]), "phase": int(state["phase"]), "map": [[int(a), int(b), str(s)] for a, b, s in state["map"]]}
    except (ValueError, KeyError, TypeError):
        return damaged_map(mpath)


def _save_map(mpath, state, source_path, waits=(0.05, 0.2, 0.5, 1, 2)):
    """Complete or as before: a crash right here must not cost the progress of hours. On the disk, not only in memory."""
    part = safety.check_output_file(str(mpath) + ".part", source_path)
    try:
        with open(part, "w", encoding="utf-8") as f:
            json.dump(state, f)
            f.flush()
            sync(f)
    except OSError:
        discard(part)
        raise
    try:
        for wait in (*waits, 0):
            try:
                os.replace(part, mpath)
                break
            except PermissionError:  # Windows: another program is looking at the old map, mostly for a moment (virus scanner)
                if not wait or not winplat.IS_WINDOWS:
                    raise
                time.sleep(wait)
    except OSError:  # the old map stays: it says less than was copied, never more. Writing into it could leave half a map
        discard(part)
        raise
    names_to_disk(mpath.parent)


def damaged_map(mpath):
    """Cut off by a crash or a full disk. Nobody knows what was copied, or from which disk: the copy is neither continued nor
    replaced."""
    raise NotContinued(mpath.name, "진행 기록이 손상되어 어디까지 읽었는지 알 수 없습니다", "the progress map is damaged")


def image(reader, dest, source_path, block=64 * 1024, progress=None, should_stop=None):
    """Image `reader` to `dest` with map `dest.map.json`. Resumes if the map exists. Returns summary."""
    dest = safety.check_output_file(dest, source_path)
    mpath = safety.check_output_file(dest.with_suffix(dest.suffix + ".map.json"), source_path)
    size = reader.size
    refuse_foreign_output(dest, mpath)
    for p in (mpath, f"{mpath}.part"):  # a file of that name can be evidence too
        safety.refuse_protected(p)

    def tick(part):  # comparing can mean reading the whole disk
        if should_stop and should_stop():
            raise _Stopped
        if progress:
            progress(0.9 * min(1, part))
    state = _load_map(mpath) if mpath.exists() and dest.exists() else None
    if state:
        try:
            partly = check_same_source(state.get("source"), source_path, reader, dest, state["map"], tick)
        except _Stopped:
            return {"status": "paused", **summary(state)}
        left = {t for _, _, t in state["map"]}  # the map counts, whatever phase it names
        state["phase"] = 1 if "?" in left else min(state["phase"], 2) if "-" in left else state["phase"]
        end = unread_end(state)
        if state["phase"] == 3 and end and _answers(reader, (size - end, size - end // 2, size - 1)):
            state["phase"], state["map"] = 1, [r for r in state["map"] if r[1] <= size - end] + [[size - end, size, "?"]]
        if partly and state["phase"] < 3:  # noted in the map: it stays true for the finished copy
            state["partly_compared"] = True
    else:  # no map yet, or the image itself was deleted: start over
        state = {"size": size, "phase": 1, "map": [[0, size, "?"]]}
    known, state["source"] = state.get("source"), source_id(source_path, size)
    if state["phase"] == 3 and not known:  # v0.3.1 finished it, and all of it was just compared: once is enough
        _save_map(mpath, state, source_path)
    if state["phase"] < 3:  # a finished copy is only read again: it may be registered as evidence by now
        keep_evidence(dest)
        done = _copy(reader, dest, mpath, state, source_path, block, progress, should_stop)
        if not done:
            return {"status": "paused", **summary(state)}
    h = hashlib.sha256()
    forget_closed(dest)
    with open(dest, "rb") as f:
        forget(f)
        while b := f.read(4 << 20):
            h.update(b)
    if progress:
        progress(1.0)
    return {"status": "done", "sha256": h.hexdigest(), "map_file": str(mpath), **summary(state)}


def keep_evidence(dest):
    """An unfinished copy that was registered as evidence must not change any more."""
    try:
        safety.refuse_protected(dest)
    except safety.SafetyError:
        raise NotContinued(Path(dest).name, "증거로 등록한 파일이라 더 쓰지 않습니다", "it is registered as evidence and stays as it is") from None


def unread_end(state):
    """How much is missing at the end, when it is too much for a few bad sectors: the source may have been gone from there on."""
    read = max((b for _, b, s in state["map"] if s == "+"), default=0)
    return state["size"] - read if state["size"] - read >= 1 << 20 else 0


class _Part(ctypes.Structure):
    _fields_ = [("start", ctypes.c_void_p), ("size", ctypes.c_size_t)]


def _in_memory(reader, at):
    """Whether Linux can give this place without asking the disk. False too where nobody can tell. Asked of the C library: the
    Python that the install guide has for Ubuntu 22.04 was built without os.RWF_NOWAIT."""
    try:
        ask = ctypes.CDLL(None).preadv2
        ask.argtypes, ask.restype = (ctypes.c_int, ctypes.POINTER(_Part), ctypes.c_int, ctypes.c_long, ctypes.c_int), ctypes.c_ssize_t
        into = ctypes.create_string_buffer(SECTOR)
        return ask(reader.fileno(), _Part(ctypes.addressof(into), SECTOR), 1, at, RWF_NOWAIT) > 0
    except (AttributeError, OSError, TypeError):  # no such C library
        return False


def _answers(reader, places):
    """Whether any of the places that were read before can still be read. From the disk: what was read once is in memory, and that
    goes on "answering" for a disk that is gone. A place that stays there (a mounted file system keeps some) tells nothing."""
    if hasattr(reader, "fileno"):
        forget(reader)
    failed = False
    for at in (p // SECTOR * SECTOR for p in places):
        from_memory = _in_memory(reader, at)
        try:
            data = reader.pread(at, SECTOR)
            if data and winplat.IS_WINDOWS and hasattr(reader, "fileno"):  # there the answer may come from memory without a sign of it
                asked = winplat.read_from_disk(reader.fileno(), at, SECTOR)
                data = data if asked is None else asked
        except OSError:
            data = b""
        if data and not from_memory:
            return True
        failed = failed or not data
    return not failed


def _copy(reader, dest, mpath, state, source_path, block, progress, should_stop):
    """Both passes. False when it was asked to stop; the map then holds what is left."""
    size, saved_at, doubtful, asked = reader.size, 0.0, [], time.monotonic()
    if dest.exists():  # what an earlier run copied and left in memory
        with open(dest, "r+b") as out:
            sync(out)
    _save_map(mpath, state, source_path)  # before the image exists: without a map the next run would take it for somebody else's file
    mode = "r+b" if dest.exists() else "wb"
    with open(dest, mode) as out:
        out.truncate(size)

        def save(can_wait=False):
            """`can_wait`: a save in the middle of a pass. When the map cannot be replaced now, the next one tells the same and more."""
            nonlocal saved_at
            still_there()
            out.flush()
            sync(out)  # the map must never be ahead of the image, not even after a power cut
            state["map"] = _merge(state["map"])
            try:
                _save_map(mpath, state, source_path, (0.05, 0.2, 0.5) if can_wait else (0.05, 0.2, 0.5, 1, 2))
            except PermissionError:
                if not can_wait:
                    raise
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

        def done_bytes(but="?"):
            return sum(y - x for x, y, t in state["map"] if t not in but)

        def copy(off, n, failed):
            """Only a failed read says something about the source. A failed write (disk full) ends the job."""
            try:
                data = _read(reader, off, n)
            except OSError as x:
                # Python says "permission denied" for a bad sector (CRC) as well, so Windows is asked. Nothing is wrong with the disk
                # when the part is locked, and it is read next time.
                if winplat.IS_WINDOWS and hasattr(reader, "fileno") and winplat.locked(reader.fileno(), off, n):
                    save()
                    raise PermissionError(x.errno, "다른 프로그램이 원본의 일부를 잠그고 있습니다. 그 프로그램을 닫고 다시 시작하면 이어서 복제합니다 / "
                                          "another program has locked a part of the source: close it and start again to go on") from x
                mark(off, off + n, failed)
                doubtful.append((off, off + n, "?" if failed == "-" else "-"))
                if time.monotonic() - asked > 1:
                    still_there()
                return
            out.seek(off)
            out.write(data)
            mark(off, off + n, "+")

        def still_there():
            """Failed reads count as bad sectors only while the disk still gives what it gave before. An unplugged one fails everywhere."""
            nonlocal asked
            good = [(x, y) for x, y, t in state["map"] if t == "+"]
            if doubtful and good and not _answers(reader, {
                    x + (y - x - 1) * n // 7 for x, y in good[::max(1, len(good) // 3)] for n in (0, 3, 7)}):
                for x, y, t in doubtful:
                    mark(x, y, t)
                doubtful.clear()
                save()
                raise OSError(f"원본이 더는 응답하지 않습니다. 연결을 확인하고 다시 시작하면 이어서 복제합니다. 지금까지 {done_bytes('?-B'):,} / {size:,}바이트를 "
                              f"{dest.name}에 저장했습니다 / the source no longer answers: check the connection and start again to go on")
            doubtful.clear()
            asked = time.monotonic()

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
                        save(can_wait=True)
            save()  # asks whether the disk is still there: not a step further before that
            state["phase"] = 2
            save()
        # Phase 2: retry failed blocks sector by sector to shrink the unreadable area
        for x, y, t in [r[:] for r in state["map"] if r[2] == "-"]:
            for off in range(x, y, SECTOR):
                if should_stop and should_stop():
                    save()
                    return False
                copy(off, min(SECTOR, y - off), "B")  # B: confirmed bad sector, left zero-filled in the image
                if time.monotonic() - saved_at > SAVE_EVERY:
                    save(can_wait=True)
        save()
        state["phase"] = 3
        save()
    return True


def summary(state):
    bad = [(x, y) for x, y, t in state["map"] if t in "B-"]
    return {"size": state["size"], "rescued": sum(y - x for x, y, t in state["map"] if t == "+"),
            "partly_compared": bool(state.get("partly_compared")), "bad_bytes": sum(y - x for x, y in bad), "bad_sectors": [[x // SECTOR, -(-(y - x) // SECTOR)] for x, y in bad],
            "unread_end": unread_end(state),
            "map": state["map"]}
