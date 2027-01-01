"""Header/footer signature carving over a raw byte source, with dedupe and structural validation, and the search for lost partitions.

Both read the source once from front to back in blocks. Where a block cannot be read, the readable sectors around the bad ones are still
searched, and the places nobody saw are named in `limits`. How this got its shape, with numbers: docs/PERFORMANCE_v0.6.0.md."""
import hashlib
import os
import random
import re
import shutil
import threading
from array import array
from bisect import bisect_left
from collections import deque
from concurrent.futures import ThreadPoolExecutor

from . import disk, safety

# type: (header, footer, extra bytes after footer, max size)
SIGNATURES = {
    "jpg": (b"\xff\xd8\xff", b"\xff\xd9", 0, 20 << 20),
    "png": (b"\x89PNG\r\n\x1a\n", b"IEND\xaeB`\x82", 0, 20 << 20),
    "gif": (b"GIF89a", b"\x00\x3b", 0, 10 << 20),
    "pdf": (b"%PDF-", b"%%EOF", 0, 50 << 20),
    "zip": (b"PK\x03\x04", b"PK\x05\x06", 18, 50 << 20),
}
JPEG_NEXT = b"\xe0\xe1\xdb\xee\xc0\xc4\xfe"  # FFD8FF followed by an unlikely marker: false positive
CHUNK = 2 << 20
WORKERS = max(1, min(6, (os.cpu_count() or 2) - 1))
SECTOR = 512


# ---------------- reading ----------------
class Source:
    """The evidence as bytes. A part that cannot be read comes back as zeros and is remembered in `unread` as (offset, length)."""
    # a dying disk takes seconds for each failed read: the more there were, the less exactly the bad places are narrowed down
    FINE = ((4096, SECTOR), (8192, 64 << 10), (float("inf"), 1 << 40))

    def __init__(self, read, size, close=None):
        self._read, self.size, self.close = read, size, close or (lambda: None)
        self.unread, self.failed, self._lock = [], 0, threading.Lock()
        self.stopped = False  # a search ended before the end of the source because of a limit

    def __call__(self, off, n):
        n = max(0, min(n, self.size - off))
        with self._lock:
            out, at, end = [], off, off + n
            for a, m in self.unread[max(0, bisect_left(self.unread, (off,)) - 1):]:  # what failed once is not asked again
                if a >= end:
                    break
                if a + m <= at:
                    continue
                if a > at:
                    out += self._part(at, a - at)
                out.append(bytes(min(end, a + m) - max(at, a)))
                at = min(end, a + m)
            if at < end:
                out += self._part(at, end - at)
            return out[0] if len(out) == 1 else b"".join(out)

    def _part(self, off, n):
        b = self._try(off, n)
        return [b] if b is not None else list(self._around(off, n))

    def _try(self, off, n):
        """n bytes, or None. A short answer is asked again for the rest: only an error or nothing at all counts as unreadable."""
        parts, got = [], 0
        while got < n:
            try:
                b = self._read(off + got, n - got)
            except disk.UNREADABLE:
                b = b""
            if not b:
                self.failed += 1
                return None
            parts.append(b)
            got += len(b)
        return parts[0] if len(parts) == 1 else b"".join(parts)

    def _around(self, off, n):
        """The same range in halves, down to the sectors that fail."""
        todo = [(off, n)]
        while todo:
            o, m = todo.pop()
            b = self._try(o, m)
            if b is not None:
                yield b
            elif m <= (fine := next(size for tries, size in self.FINE if self.failed <= tries)) and (fine > SECTOR or o // SECTOR == (o + m - 1) // SECTOR):
                self._note(o, m)
                yield bytes(m)
            else:
                cut = (o + m // 2) // SECTOR * SECTOR
                if cut <= o:
                    cut = (o // SECTOR + 1) * SECTOR
                todo += [(cut, o + m - cut), (o, cut - o)]

    def _note(self, off, n):
        a, b = off, off + n
        keep = []
        for x, m in self.unread:
            if x <= b and a <= x + m:
                a, b = min(a, x), max(b, x + m)
            else:
                keep.append((x, m))
        self.unread = sorted([*keep, (a, b - a)])

    def missing(self, off, n):
        """How many bytes of this range could not be read."""
        return sum(max(0, min(off + n, a + m) - max(off, a)) for a, m in self.unread)

    def report(self, limits):
        if self.unread and limits is not None:
            total, some = sum(m for _, m in self.unread), ", ".join(f"{a:,}+{m:,}" for a, m in self.unread[:5])
            more = " …" if len(self.unread) > 5 else ""
            limits.append(f"읽지 못한 곳 {len(self.unread):,}군데, 모두 {total:,}바이트는 확인하지 못했습니다(위치+길이: {some}{more}) / "
                          f"{len(self.unread):,} places, {total:,} bytes in all, could not be read and were not examined (offset+length: {some}{more})")


def engine_name():
    """For the record of a job: what did the looking."""
    try:
        import yara
        return f"YARA {yara.__version__}"
    except ImportError:
        return "Python"


def source(path):
    """Evidence for a search from front to back. One raw file is read directly: that leaves the interpreter free for the search meanwhile."""
    img = disk.open_image(path)
    size = img.get_size()
    if not safety.is_block_device(path) and disk._raw_parts(str(path)) == [str(path)]:
        f = os.fdopen(safety.open_evidence(path), "rb", buffering=0)
        if os.fstat(f.fileno()).st_size == size:
            def read(off, n):
                f.seek(off)
                return f.read(n)
            return Source(read, size, f.close)
        f.close()
    return Source(img.read, size)


def _blocks(src, work, chunk, extra=0, start=0, should_stop=None):
    """(offset, work(offset, length)) for every block in order. Reading and searching overlap; at most WORKERS + 1 blocks are in memory."""
    def one(off):
        return work(off, chunk + extra)
    ex, waiting = ThreadPoolExecutor(WORKERS), deque()
    try:
        for off in range(start, src.size, chunk):
            if should_stop and should_stop():
                return
            waiting.append((off, ex.submit(one, off)))
            if len(waiting) > WORKERS:
                at, r = waiting.popleft()
                yield at, r.result()
        while waiting:
            at, r = waiting.popleft()
            yield at, r.result()
    finally:
        ex.shutdown(cancel_futures=True)


# ---------------- finding headers ----------------
def _plain_finder(marks, chunk, jpeg=(), n_headers=None):
    n_headers = len(marks) if n_headers is None else n_headers
    ends = [re.compile(re.escape(m)) for m in marks[n_headers:]]

    def find(buf, off):
        hits = []
        for t, what in enumerate(marks[:n_headers]):
            i = buf.find(what)
            while i != -1 and i < chunk:
                if t not in jpeg or buf[i + 3:i + 4] and buf[i + 3] in JPEG_NEXT:
                    hits.append(i << 8 | t)
                i = buf.find(what, i + 1)
        return array("Q", sorted(hits)), [array("Q", (off + m.start() for m in e.finditer(buf, 0, chunk + len(what) - 1)))
                                          for e, what in zip(ends, marks[n_headers:])]
    return find


def _finder(src, marks, chunk, jpeg=(), n_headers=None):
    """What a block holds: the places of the headers in order, as position in the block << 8 | number of the mark, and for each of our own end marks,
    which follow the headers in `marks`, its places in the source. The marks numbered in `jpeg` only count
    before a likely marker (a header that a user typed counts as it is). YARA looks for all of them in one
    pass and without holding the interpreter, so blocks are searched side by side."""
    n_headers = len(marks) if n_headers is None else n_headers
    plain = _plain_finder(marks, chunk, jpeg, n_headers)
    try:
        import yara
    except ImportError:
        return lambda off, n: plain(src(off, n), off)
    tail = f" ( {' | '.join(f'{b:02X}' for b in JPEG_NEXT)} )"
    rules = yara.compile(source="rule h { strings: %s condition: any of them }" % " ".join(
        f"$h{i} = {{ {m.hex(' ')}{tail if i in jpeg else ''} }}" for i, m in enumerate(marks)))

    short = [m for m in marks if len(m) == 2]

    def crowded(buf):
        """A short mark in more than every 32nd place, going by 64 samples: YARA makes an object of each hit, a gigabyte in all threads together.
        The samples are taken anywhere, so that evidence cannot be laid out around them. The answer is the same either way."""
        part = max(1024, len(buf) // 64)
        some = b"".join(buf[(i := at + random.randrange(part)):i + 1024] for at in range(0, len(buf), part))
        return any(some.count(m) * 32 > len(some) for m in short)

    def find(off, n):
        buf, hits, ends = src(off, n), [], [array("Q") for _ in marks[n_headers:]]
        if crowded(buf):
            return plain(buf, off)
        for m in rules.match(data=buf, warnings_callback=lambda *a: None):
            for s in m.strings:
                t = int(s.identifier[2:])
                if len(s.instances) >= 1_000_000:  # YARA stops counting there
                    return plain(buf, off)
                if t >= n_headers:
                    ends[t - n_headers] = array("Q", sorted(off + x.offset for x in s.instances if x.offset < chunk))
                else:
                    hits += [x.offset << 8 | t for x in s.instances if x.offset < chunk]
        return array("Q", sorted(hits)), ends
    return find


# ---------------- where a file ends ----------------
class _Next:
    """Where the next occurrence of `what` is. Asked with growing positions it reads the source once, however many headers wait for one
    footer: a megabyte of headers would otherwise mean 200,000 searches of 50 MB."""

    def __init__(self, read, size, what, window=1 << 20):
        self.read, self.size, self.what, self.window = read, size, what, window
        self.since, self.until, self.at = 0, 0, None  # nothing between `since` and `until`, or the first one there is at `at`
        self.buf, self.buf_at = b"", 0  # what was read last: the next one is mostly in it too

    def after(self, pos, end):
        """First occurrence that lies between `pos` and `end`, None when there is none."""
        if self.at is not None and self.since <= pos <= self.at:
            return self.at if self.at + len(self.what) <= end else None
        here = self.until if self.at is None and self.since <= pos <= self.until else pos
        if here == pos:
            self.since = pos
        self.at, end = None, min(end, self.size)
        while here + len(self.what) <= end:
            if not self.buf_at <= here <= self.buf_at + len(self.buf) - len(self.what):
                self.buf, self.buf_at = self.read(here, min(self.window + len(self.what) - 1, self.size - here)), here
            i = self.buf.find(self.what, here - self.buf_at)
            if i != -1:
                self.at = self.buf_at + i
                return self.at if self.at + len(self.what) <= end else None
            if len(self.buf) < len(self.what):  # the source ends or fails here
                break
            here = self.buf_at + len(self.buf) - len(self.what) + 1
            self.until = here
        self.until = max(self.until, here) if self.since <= here else here
        return None


class _TooMuch(Exception):
    """Evidence made to be expensive: following its structure is given up, the plain footer rule goes on."""


class _Walker:
    """Follows the structure of a file to its end: the footer bytes may also occur inside (the thumbnail in a photo, a picture in a ZIP).
    Each method returns the end, or None where the structure breaks off. All of them together have one allowance of steps and bytes.
    `eoi(lo, hi)` gives the first end mark of a JPEG between two places."""
    WINDOW, FILL = 64 << 10, 1024

    def __init__(self, src, eoi=None):
        self.src, self.buf, self.at = src, b"", 0
        self.steps, self.bytes = 2_000_000 + src.size // 64, (256 << 20) + 4 * src.size
        self.eoi = eoi

    def get(self, off, n):
        self.steps -= 1
        i = off - self.at
        if not (0 <= i and i + n <= len(self.buf)):
            self.bytes -= self.WINDOW
            self.buf, self.at, i = self.src(off, max(n, self.WINDOW)), off, 0
        if self.steps < 0 or self.bytes < 0:
            raise _TooMuch
        return self.buf[i:i + n]

    def jpg(self, pos, end):
        p = pos + 2
        while p + 4 <= end:
            b = self.get(p, 4)
            if b[0] != 0xFF:
                return None
            if b[1] == 0xFF:  # fill bytes. Erased flash memory is megabytes of them: no file
                b = self.get(p, self.FILL + 2)
                if (n := len(b) - len(b.lstrip(b"\xff"))) > self.FILL:
                    return None
                p += n - 1
                continue
            n = b[2] << 8 | b[3]
            if n < 2 or b[1] < 0xC0 or 0xD0 <= b[1] <= 0xD9:
                return None
            p += 2 + n
            if b[1] == 0xDA:  # the picture data follows, where FF only stands before 00 or a restart marker
                j = self.eoi(p, end - 1)
                return None if j is None else j + 2
        return None

    def png(self, pos, end):
        p = pos + 8
        while p + 12 <= end:
            b = self.get(p, 8)
            if not b[4:].isalpha():
                return None
            p += 12 + int.from_bytes(b[:4], "big")
            if b[4:] == b"IEND":
                return p if p <= end else None
        return None

    def gif(self, pos, end):
        table = lambda flags: 3 << (flags & 7) + 1 if flags & 0x80 else 0  # noqa: E731
        head = self.get(pos, 13)
        if len(head) < 13:
            return None
        p = pos + 13 + table(head[10])
        while p < end:
            b = self.get(p, 11)
            if b[:1] == b"\x3b":
                return p + 1
            if b[:1] == b"\x21":
                p += 2
            elif b[:1] == b"\x2c" and len(b) > 9:
                p += 11 + table(b[9])
            else:
                return None
            while p < end:  # sub-blocks up to an empty one
                n = self.get(p, 1)
                if not n:
                    return None
                p += 1 + n[0]
                if not n[0]:
                    break
        return None

    def zip(self, j):
        """(start, end) of the ZIP whose end record is at `j`: the record says how long the directory is and where it lies."""
        b = self.get(j, 22)
        if len(b) < 22:
            return None
        size, off, directory_end = int.from_bytes(b[12:16], "little"), int.from_bytes(b[16:20], "little"), j
        if off == 0xFFFFFFFF and j >= 76 and (b64 := self.get(j - 76, 56))[:4] == b"PK\x06\x06":  # ZIP64
            size, off, directory_end = int.from_bytes(b64[40:48], "little"), int.from_bytes(b64[48:56], "little"), j - 76
        directory = directory_end - size
        start = directory - off
        if off and start >= 0 and self.get(start, 4) != b"PK\3\4":  # behind a program that unpacks it, places can count from the start of that program
            entry = self.get(directory, 46)
            first = start + int.from_bytes(entry[42:46], "little")
            if entry[:4] == b"PK\1\2" and first < directory and self.get(first, 4) == b"PK\3\4":
                start = first
        return start, j + 22 + int.from_bytes(b[20:22], "little")


class _Marks:
    """Headers and footers in the order of their place. One pass over the source finds them all; whoever needs to know what comes later
    lets it run ahead, which costs eight bytes for each mark and never a second reading."""

    def __init__(self, blocks, headers, looked_up):
        self.blocks, self.n_headers, self.done = blocks, headers, 0  # everything before `done` has been searched
        self.waiting, self.places = deque(), {m: array("Q") for m in looked_up}

    def more(self):
        """Search one block further. False at the end."""
        try:
            off, (hits, ends), self.done = next(self.blocks)
        except StopIteration:
            self.done = float("inf")
            return False
        for m, a in self.places.items():
            a.extend(ends[m - self.n_headers] if m >= self.n_headers else array("Q", [off + (h >> 8) for h in hits if h & 255 == m]))
        self.waiting.append((off, hits))  # also one without headers: end marks are cleared up when it is passed
        return True

    def headers(self):
        while self.waiting or self.more():
            if self.waiting:
                off, hits = self.waiting.popleft()
                for h in hits:
                    yield off + (h >> 8), h & 255
                for a in self.places.values():  # nobody asks for what lies before the headers to come
                    del a[:bisect_left(a, off)]

    def between(self, mark, lo, hi):
        """Places of this mark from `lo` on and before `hi`, first to last."""
        while True:
            a = self.places[mark]
            i = bisect_left(a, lo)
            if i < len(a):
                if a[i] >= hi:
                    return
                yield a[i]
                lo = a[i] + 1
            elif self.done >= hi or not self.more():
                return

    def last(self, mark, lo, hi):
        """The last one in a stretch that was searched already."""
        a = self.places[mark]
        i = bisect_left(a, hi)
        return a[i - 1] if i and a[i - 1] >= lo else None


COPIES = 1000  # places written down for one file
ZIPS = 200_000  # ends of ZIPs held at once; 50 MB of real ones have no room for as many


def carve(read, size, types=None, custom=None, chunk=CHUNK, progress=None, should_stop=None, start=0, limits=None):
    """Yield carved hits. `read(off, n)` reads the source. custom: [{name, header_hex, footer_hex, max}].
    `copies` of a hit is filled while the search goes on: the other places where the same bytes are."""
    sigs = {t: SIGNATURES[t] for t in (types or SIGNATURES)}
    for c in custom or []:
        sigs[c["name"]] = (bytes.fromhex(c["header_hex"]), bytes.fromhex(c.get("footer_hex", "")), 0,
                           max(1, min(int(c.get("max", 10 << 20)), 1 << 30)))
        if len(sigs[c["name"]][0]) < 2:
            raise ValueError("헤더는 2바이트 이상이어야 합니다 / a header needs at least two bytes")
    if len(sigs) > 250:
        raise ValueError("찾을 형식이 너무 많습니다 / too many types at once")
    src = read if isinstance(read, Source) else Source(read, size)
    own, names, marks = {c["name"] for c in custom or []}, list(sigs), [s[0] for s in sigs.values()]
    ours = lambda t: t in sigs and t not in own  # noqa: E731
    mark = {}  # footers that are collected on the way, by type, and the headers of PDFs
    for t in ("jpg", "pdf", "zip"):
        if ours(t):
            mark[t] = len(marks)
            marks.append(sigs[t][1])
    footers = {t: _Next(src, size, s[1]) for t, s in sigs.items() if s[1] and t not in mark}
    longest = max(4, *map(len, marks))
    first = lambda m, lo, hi: next(scan.between(m, lo, hi), None)  # noqa: E731
    walker, seen, zips, parsed, zip_end, broken_zip = _Walker(src, lambda lo, hi: first(mark["jpg"], lo, hi)), {}, {}, 0, 0, None
    crowded = False  # a file was in more places than are written down

    def searched():
        for off, hits in _blocks(src, _finder(src, marks, chunk, {names.index("jpg")} if ours("jpg") else (), len(names)), chunk, longest, start, should_stop):
            if progress:
                progress(min(1.0, off / size))
            yield off, hits, off + chunk
    scan = _Marks(searched(), len(names), [*mark.values(), *([names.index("pdf")] if "pdf" in mark else [])])

    def gave_up(pos):
        nonlocal walker
        walker = None
        if limits is not None:
            limits.append(f"{pos:,}바이트 위치부터는 파일의 구조를 따라가지 않고 끝 표시만 보고 잘랐습니다(자료가 지나치게 얽혀 있음) / from byte {pos:,} on "
                          "files were cut at the footer without following their structure: the evidence is too entangled")

    def zip_end_of(pos, end):
        """End of the ZIP that starts here, None when no end record points back to this place."""
        nonlocal parsed
        if pos not in zips:
            for j in scan.between(mark["zip"], max(pos, parsed), end):
                parsed = j + 1
                z = walker.zip(j)
                if z and z[0] >= pos:  # nobody asks for what lies behind
                    if len(zips) >= ZIPS:
                        for old in [a for a in zips if a < pos]:
                            del zips[old]
                        if len(zips) > ZIPS // 2:  # clearing up has to be worth it, or each new one costs a walk over all of them
                            raise _TooMuch
                    zips.setdefault(*z)
                    if z[0] == pos:
                        break
        stop = zips.get(pos)
        return stop if stop and stop <= end else None

    def extent(pos, t):
        """(end, whether the structure of the file led there), None when there is no end."""
        nonlocal zip_end, broken_zip
        hdr, ftr, extra, mx = sigs[t]
        end = min(pos + mx, size)
        if not ftr:
            return end, True
        if t in own:
            j = footers[t].after(pos + len(hdr), end)
            return None if j is None else (j + len(ftr), True)
        if t == "pdf":  # may have incremental updates: take the last %%EOF before the next header
            nxt = next(scan.between(names.index("pdf"), pos + 1, end), end)
            gap = next((a for a, m in src.unread if pos < a + m and a < nxt), nxt)  # the header of another PDF may lie in there
            j = scan.last(mark["pdf"], pos, gap - len(ftr) + 1)
            if j is None:
                j = scan.last(mark["pdf"], pos, nxt - len(ftr) + 1)
            if j is None:
                return None
            eol = src(j + 5, 2)
            return min(end, j + 5 + (2 if eol == b"\r\n" else eol[:1] in (b"\r", b"\n"))), True
        if walker:
            try:
                stop = zip_end_of(pos, zip_end if pos < zip_end else end) if t == "zip" else getattr(walker, t)(pos, end)
                if stop:
                    if t == "zip":
                        zip_end = max(zip_end, stop)
                    return stop, True
            except _TooMuch:
                gave_up(pos)
        if t != "zip":
            j = first(mark["jpg"], pos + len(hdr), end - 1) if t == "jpg" else footers[t].after(pos + len(hdr), end)
            return None if j is None else (j + len(ftr) + extra, False)
        if pos < zip_end:
            return None  # one of the files in the ZIP that was found before
        j = next(scan.between(mark["zip"], pos, end), None)
        if j is None or j == broken_zip:  # a later file of the same broken ZIP lies inside what was already taken
            return None
        broken_zip = j
        return min(end, j + 22), False

    for pos, k in scan.headers():
        t = names[k]
        found = extent(pos, t)
        if should_stop and should_stop():  # after the look ahead: where that was cut short, the end is not the end
            return
        if not found:
            continue
        end, whole = found
        data = src(pos, end - pos)
        h = hashlib.sha256(data).hexdigest()
        if h in seen:
            if len(seen[h]) < COPIES:
                seen[h].append(pos)
            else:
                crowded = True
            continue
        seen[h] = []
        valid = disk.validate_bytes(f"x.{t}", data)
        if not whole:
            valid = {"ok": False, "why": f"{valid['why']}, 구조가 끊겨 첫 끝 표시에서 자름 / structure broken, cut at the first footer"}
        if lost := src.missing(pos, end - pos):
            valid = {"ok": False, "why": f"{lost:,}바이트를 읽지 못해 0으로 채움 / {lost:,} bytes could not be read and are zeros"}
        yield {"offset": pos, "sector": pos // 512, "type": t, "size": len(data), "sha256": h, "valid": valid, "copies": seen[h], "data": data}
    if progress and not (should_stop and should_stop()):
        progress(1.0)
    if crowded and limits is not None:
        limits.append(f"같은 파일이 있는 다른 위치는 파일마다 처음 {COPIES:,}곳까지만 적었습니다 / of the other places of one file only the first {COPIES:,} are listed")
    src.report(limits)


def _output_limit(size, out):
    """Bytes of results: headers that share one footer give overlapping files without end, and could fill any disk."""
    free = shutil.disk_usage(out).free
    return min(max(4 * size + (256 << 20), free // 8), free * 9 // 10)


UNFINISHED = "_UNFINISHED_완성되지_않음.txt"
LIMITED = "_LIMITED_일부만_꺼냄.txt"  # the search was ended by the limit for results: the job is done, and its files stay where its record says
_LIST = "--- 이 작업이 쓴 파일 / files written by this job ---"
_open_folders, _folders = set(), threading.Lock()


def _set_aside(out):
    """What an earlier job left here without reaching its end goes into a folder of its own: its files must not pass for results of the next one."""
    note = out / UNFINISHED
    if not note.exists():
        return
    names = note.read_text(encoding="utf-8", errors="replace").partition(_LIST)[2].splitlines()
    n = next(n for n in range(1, 10**6) if not (out / f"UNFINISHED_완성되지_않음_{n}").exists())
    old = out / f"UNFINISHED_완성되지_않음_{n}"
    old.mkdir()
    for name in filter(None, names):
        f = out / name
        if f.parent == out and f.is_file() and not f.is_symlink():
            os.replace(f, old / name)
    os.replace(note, old / UNFINISHED)


def _name_leftovers(out, src_path):
    """v0.5.2 and before left no note: its files are known by their names."""
    names = [f.name for f in out.iterdir() if re.fullmatch(r"\d{5}_0x[0-9a-f]+\.\S+", f.name)]
    if names and not (out / UNFINISHED).exists():
        safety.write_result(out / UNFINISHED, f"앞의 버전에서 끝나지 않은 작업의 파일입니다 / files of a job that an earlier version did not finish\n\n{_LIST}\n"
                            .encode() + "".join(f"{n}\n" for n in names).encode(), src_path)


def carve_to_dir(src_path, out_dir, limits=None, record=None, resumed=False, **kw):
    """Files are written as they are found. Until the search has reached its end a note lies beside them that says so and names them: it is
    still there after a failure, a cancelled job or a power cut. `record["completed"]` turns True at the end of the source. `resumed`: the folder
    is that of this one job, so what is in it comes from an attempt that did not reach its end."""
    out = safety.check_output_dir(out_dir, src_path)
    out.mkdir(parents=True, exist_ok=True)
    with _folders:
        if out in _open_folders:
            raise safety.SafetyError(f"다른 작업이 이 폴더에 결과를 쓰고 있습니다 / another job is writing its results to this folder: {out.name}")
        _open_folders.add(out)
    try:
        if resumed:
            _name_leftovers(out, src_path)
        return _carve_into(out, src_path, [] if limits is None else limits, {} if record is None else record, kw.pop("should_stop", None), kw)
    finally:
        with _folders:
            _open_folders.discard(out)


def _about(results, cut):
    """The folder can hold the files of several jobs, so the note names those that it speaks of."""
    names = [os.path.basename(h["out"]) for h in results]
    return f"{cut}\n이 작업이 쓴 파일 {len(names):,}개 / {len(names):,} files of this job: {names[0]} … {names[-1]}\n\n" if names else f"{cut}\n\n"


def _carve_into(out, src_path, limits, record, stop, kw):
    _set_aside(out)
    note = safety.write_result(out / UNFINISHED, "이 폴더의 결과는 끝까지 찾은 것이 아닙니다. 작업이 도중에 멈췄거나 아직 돌고 있습니다.\n"
                               f"The results in this folder are not complete: the job stopped on the way or is still running.\n\n{_LIST}\n".encode(), src_path)
    src = source(src_path)
    results, limit, cut = [], _output_limit(src.size, out), None
    room = limit
    try:
        with open(note, "a", encoding="utf-8", newline="\n") as names:
            for i, hit in enumerate(carve(src, src.size, limits=limits, should_stop=stop, **kw)):
                room -= hit["size"]
                if room < 0:
                    cut = (f"결과가 {limit >> 20:,} MB를 넘어 {hit['offset']:,}바이트 위치에서 멈췄습니다 / stopped at byte {hit['offset']:,}: the results are more "
                           f"than {limit >> 20:,} MB")
                    limits.append(cut)
                    src.report(limits)
                    break
                dst = safety.safe_join(out, f"{i:05d}_{hit['offset']:#x}.{hit['type']}")
                if not dst.exists():
                    names.write(dst.name + "\n")
                    names.flush()
                safety.save_result(dst, (hit.pop("data"),), src_path)
                hit["out"] = str(dst)
                results.append(hit)
    finally:
        src.close()
    if cut:
        note.unlink()
        said = out / LIMITED
        before = said.read_text(encoding="utf-8", errors="replace") if said.is_file() else ""
        said.unlink(missing_ok=True)
        safety.write_result(said, (before + _about(results, cut)).encode(), src_path)
    elif not (stop and stop()):
        note.unlink()
        record["completed"] = True
    return results


# ---------------- lost partitions ----------------
def _ext_superblock(sb, off):
    """Geometry of an ext2/3/4 superblock found where a file system starting at `off` would have it, or None.
    The magic alone is two bytes and turns up by chance about once per 64 MiB of random data, so the fields must agree too."""
    if sb[56:58] != b"\x53\xef":
        return None
    inodes, blocks, first, log, clog, per_group, clusters = (int.from_bytes(sb[i:i + 4], "little") for i in (0, 4, 20, 24, 28, 32, 36))
    # allocation clusters are single blocks unless the file system was made with bigalloc
    if log > 6 or not log <= clog <= log + 15 or not inodes or not blocks or first != (log == clog == 0) \
            or not 0 < clusters <= 8 * (1024 << log) or per_group != clusters << (clog - log):
        return None
    if int.from_bytes(sb[96:100], "little") & 0x80:  # 64-bit block numbers
        blocks |= int.from_bytes(sb[336:340], "little") << 32
    bsz, group = 1024 << log, int.from_bytes(sb[90:92], "little")
    # a backup copy names its block group, which leads back to where the file system really starts
    start = off if group == 0 else off + 1024 - (first + group * per_group) * bsz
    return {"start": start, "sectors": blocks * bsz // 512, "group": group, "uuid": sb[104:120], "blocks": blocks, "descriptors": (first + 1) * bsz}


def _ext_starts_here(src, e):
    """Whether the first block group is described right behind the superblock, as it is where the file system starts."""
    b = src(e["start"] + e["descriptors"], 12)
    return len(b) == 12 and all(0 < int.from_bytes(b[i:i + 4], "little") < e["blocks"] for i in (0, 4, 8))


def _boot_sector(src, s, lba):
    """A FAT or NTFS boot sector, or None. Both keep a backup copy (NTFS in its last sector, FAT32 mostly in its sixth), which says where
    the partition really starts. Which of the two this is, is decided by what must lie at the place it points to."""
    bps = int.from_bytes(s[11:13], "little")
    if bps not in (512, 1024, 2048, 4096):
        return None
    off, hidden = lba * SECTOR, int.from_bytes(s[28:32], "little")
    there = lambda at, what: at >= 0 and src(at, len(what)) == what  # noqa: E731
    if s[3:11] == b"NTFS    ":
        last, per = int.from_bytes(s[40:48], "little"), s[13] if s[13] <= 128 else 1 << 256 - s[13]
        if not last or last >> 55:
            return None
        cand = {"fs": "NTFS", "sectors": (last + 1) * bps // SECTOR}
        backup, mft = off - last * bps, int.from_bytes(s[48:56], "little") * per * bps
        proof = lambda at: there(at + mft, b"FILE")  # noqa: E731
        name = "$MFT"
    elif s[54:59] in (b"FAT16", b"FAT12") or s[82:87] == b"FAT32":
        total = int.from_bytes(s[19:21], "little") or int.from_bytes(s[32:36], "little")
        if not total:
            return None
        big = s[82:87] == b"FAT32"
        cand = {"fs": "FAT32" if big else s[54:59].decode(), "sectors": total * bps // SECTOR, "hidden": hidden,
                "label": (s[71:82] if big else s[43:54]).decode(errors="replace").strip()}
        reserved, copy = int.from_bytes(s[14:16], "little"), int.from_bytes(s[50:52], "little") if big else 0
        backup = off - copy * bps if 0 < copy < reserved else off
        proof = lambda at: there(at + reserved * bps, s[21:22] + b"\xff\xff")  # noqa: E731
        name = "FAT"
    else:
        return None
    here, evidence = proof(off), ["부트 섹터 시그니처 55AA"]
    start = off
    if backup < 0 and not here and proof(backup):
        return {"offset": backup}  # what it belongs to starts outside of this image
    if backup != off and backup >= 0 and not here and hidden != lba and (proof(backup) or hidden * SECTOR == backup):
        start, here = backup, proof(backup)
        evidence = [f"백업 부트 섹터(LBA {lba})에서 시작 위치를 계산 / start computed from a backup boot sector"]
    if here:
        evidence.append(f"{name}이(가) 부트 섹터가 가리키는 곳에 있음 / the {name} is where the boot sector says")
    return {"start_lba": start // SECTOR, "offset": start, **cand, "evidence": evidence}


CANDIDATES = 1000


def _sector_finder(src):
    """Sectors that look like a FAT or NTFS boot sector, as number in the block << 1, and those with the ext magic, << 1 | 1."""
    def pairs(buf, at, a, b):  # slices with a step do the looking: one byte of every sector, in one go
        first, second = buf[at::SECTOR], buf[at + 1::SECTOR]
        i = first.find(a)
        while i != -1:
            if second[i:i + 1] == b:
                yield i
            i = first.find(a, i + 1)

    def find(off, n):
        buf = src(off, n)
        buf = buf[:len(buf) // SECTOR * SECTOR]
        boot = [i << 1 for i in pairs(buf, 510, b"\x55", b"\xaa") if buf[i * SECTOR + 3:i * SECTOR + 11] == b"NTFS    "
                or buf[i * SECTOR + 54:i * SECTOR + 59] in (b"FAT16", b"FAT12") or buf[i * SECTOR + 82:i * SECTOR + 87] == b"FAT32"]
        return sorted(boot + [i << 1 | 1 for i in pairs(buf, 56, b"\x53", b"\xef")])
    return find


def scan_partitions(read, size, limits=None, chunk=CHUNK, progress=None, should_stop=None):
    """Lost-partition search: find FAT/NTFS/ext boot structures on sector boundaries (TestDisk-style idea)."""
    src = read if isinstance(read, Source) else Source(read, size)
    found, ext = {}, {}  # (offset, fs) -> candidate; the same for ext, with the superblocks that lead there
    outside = 0
    for off, hits in _blocks(src, _sector_finder(src), chunk, should_stop=should_stop):
        base, sector = off // SECTOR, lambda h: src(off + (h >> 1) * SECTOR, SECTOR)
        for i, s in ((h >> 1, sector(h)) for h in hits if not h & 1):
            c = _boot_sector(src, s, base + i)
            if c and c["offset"] < 0:
                outside += 1
            elif c and len(found) + len(ext) < CANDIDATES:
                old = found.setdefault((c["offset"], c["fs"]), c)
                if len(c["evidence"]) > len(old["evidence"]):
                    old["evidence"] = c["evidence"]
        for i, s in ((h >> 1, sector(h)) for h in hits if h & 1):
            if not (sb := _ext_superblock(s, off + i * SECTOR - 1024)):
                continue
            if sb["start"] < 0:
                outside += 1
            elif sb["start"] in ext or len(found) + len(ext) < CANDIDATES:
                e = ext.setdefault(sb["start"], {**sb, "groups": {}})
                e["groups"].setdefault(sb["group"], base + i)
        if progress:
            progress(min(1.0, (off + chunk) / size))
        if len(found) + len(ext) >= CANDIDATES:  # each one is opened afterwards
            src.stopped = True
            if limits is not None:
                limits.append(f"파티션 후보가 {CANDIDATES:,}개를 넘어 LBA {base + chunk // SECTOR:,}에서 멈췄습니다 / stopped at LBA {base + chunk // SECTOR:,} after {CANDIDATES:,} candidates")
            break
    proved = {}
    for start, e in ext.items():
        if any(e["groups"]) or _ext_starts_here(src, e):
            proved.setdefault(e["uuid"], []).append((start, start + e["sectors"] * SECTOR))
    for start, e in ext.items():
        if not any(e["groups"]) and any(a < start < b for a, b in proved.get(e["uuid"], ())):
            continue  # the journal of that very file system holds copies of its first superblock
        group = min(e["groups"])
        lone = not any(e["groups"]) and not _ext_starts_here(src, e)
        evidence = [f"백업 슈퍼블록(블록 그룹 {group}, LBA {e['groups'][group]})에서 시작 위치를 계산 / start computed from a backup superblock" if group
                    else "ext 슈퍼블록 매직 0xEF53과 구조 일치"]
        if n := len(e["groups"]) - 1:
            evidence.append(f"다른 슈퍼블록 {n}개도 같은 시작 위치를 가리킴 / {n} more superblocks lead to the same start")
        found[start, "ext"] = {"start_lba": start // SECTOR, "offset": start, "fs": "ext2/3/4", "sectors": e["sectors"], "evidence": evidence}
        if lone:  # only one, and nothing that belongs behind it
            evidence[0] += " (이 위치를 뒷받침하는 다른 근거가 없음: 저널에 남은 사본일 수 있음 / nothing else supports this place: it may be a copy in a journal)"
            found[start, "ext"]["confidence"] = "low"
    if outside and limits is not None:
        limits.append(f"이 이미지 밖에서 시작하는 파일시스템의 백업(부트 섹터, 슈퍼블록) {outside:,}개는 후보에 넣지 않았습니다 / {outside:,} backup boot sectors or superblocks belong to "
                      "file systems that start outside this image; they are not listed")
    src.report(limits)
    out = sorted(found.values(), key=lambda c: (c["start_lba"], c["fs"]))
    for c in out:
        if c.get("hidden") == c["start_lba"]:
            c["evidence"].append(f"hidden sectors 필드({c['start_lba']})가 실제 위치와 일치")
        c.setdefault("confidence", "high" if len(c["evidence"]) > 1 else "medium")
    return out
