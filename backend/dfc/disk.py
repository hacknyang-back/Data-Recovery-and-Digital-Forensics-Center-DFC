"""Disk/image access on top of The Sleuth Kit (pytsk3). Read-only by construction: images are opened O_RDONLY."""
import bisect
import hashlib
import os
import re
import shutil
import threading
from pathlib import Path

import pytsk3

from . import safety
from .jobs import Cancelled, stop_here

SECTOR = 512


OPEN_FILES = 100  # of one image at a time: a process may have 1,024
UNREADABLE = (OSError, RuntimeError)  # pytsk3 hands on an error of reading (EwfImg, FileImg) as a RuntimeError


class _Files:
    """The files of one image, open only as far as they are needed, and closed as soon as nobody uses the image any more. So nothing in here may
    point back to it: until Python looks for such circles, the disk with the evidence could not be unmounted."""

    def __init__(self, paths):
        self._open, self._lock = {}, threading.Lock()
        self.parts = [(str(p), os.path.getsize(p)) for p in paths]
        try:
            for p, _ in self.parts:  # one that cannot be opened is said now, not in the middle of an analysis
                self.read(p, 0, 0)
        except BaseException:
            self.close()
            raise

    def read(self, path, offset, size):
        with self._lock:  # another thread may be closing this very file
            f = self._open.get(path)
            if not f:
                if len(self._open) >= OPEN_FILES:
                    self._open.pop(next(iter(self._open))).close()
                f = self._open[path] = safety.evidence_file(path)
            f.seek(offset)
            return f.read(size)

    def close(self):
        with self._lock:
            while self._open:
                self._open.popitem()[1].close()


class _Part:
    """One of these files, with what libewf asks of a Python file."""

    def __init__(self, files, path, size):
        self._files, self.path, self.size, self._at = files, path, size, 0

    def seek(self, offset, whence=os.SEEK_SET):
        self._at = offset + (0, self._at, self.size)[whence]

    def tell(self):
        return self._at

    get_offset = tell

    def get_size(self):
        return self.size

    def read(self, size=-1):
        b = self._files.read(self.path, self._at, self.size - self._at if size is None or size < 0 else size)
        self._at += len(b)
        return b


class EwfImg(pytsk3.Img_Info):
    """E01 support: pyewf handle exposed as a TSK image."""

    def __init__(self, path):
        import pyewf
        self._h, self._files, parts = pyewf.handle(), None, pyewf.glob(str(path))
        if safety.IS_WINDOWS:
            self._h.open(parts)
        else:  # libewf would change their access times
            self._files = _Files([os.path.realpath(p) for p in parts])
            self._h.open_file_objects([_Part(self._files, p, size) for p, size in self._files.parts])
        super().__init__(url="", type=pytsk3.TSK_IMG_TYPE_EXTERNAL)

    def close(self):
        self._h.close()
        if self._files:
            self._files.close()

    def read(self, offset, size):
        self._h.seek(offset)
        return self._h.read(size)

    def get_size(self):
        return self._h.get_media_size()


class FileImg(pytsk3.Img_Info):
    r"""Plain image, also one in several parts, read through Python. Used on Windows for \\?\ paths (beyond 260 characters): TSK takes that prefix
    for a raw device and reports a nonsense size. Used on Linux because TSK's own reading changes the access time of the file."""

    def __init__(self, *paths):
        self._files, self._size, self._starts = _Files(paths), 0, []
        for _, size in self._files.parts:
            self._starts.append(self._size)
            self._size += size
        super().__init__(url="", type=pytsk3.TSK_IMG_TYPE_EXTERNAL)

    def close(self):
        self._files.close()

    def read(self, offset, size):
        got = []
        for i in range(max(0, bisect.bisect_right(self._starts, offset) - 1), len(self._starts)):
            if size <= 0:
                break
            (p, length), at = self._files.parts[i], offset - self._starts[i]
            if 0 <= at < length:
                got.append(self._files.read(p, at, min(size, length - at)))
                offset, size = offset + len(got[-1]), size - len(got[-1])
        return got[0] if len(got) == 1 else b"".join(got)

    def get_size(self):
        return self._size


def open_image(path):
    p = str(path)
    safety.unchanged_link(p)
    if safety.IS_WINDOWS:
        safety.require_device_access(p)
        if p.startswith("\\\\?\\") and not p.lower().endswith((".e01", ".ex01")):
            return FileImg(*(_raw_parts(p) or [p]))
    if p.lower().endswith((".e01", ".ex01")):
        return EwfImg(p)
    if not safety.IS_WINDOWS and (parts := _raw_parts(p)):
        return FileImg(*parts)
    return pytsk3.Img_Info(p)


def _raw_parts(p):
    """The files of a raw image in order: one, or all parts (.001 .002, _001, .aa .ab, .bin with (2).bin, .dmg with .002.dmgpart). None for
    what only TSK can put together: a device, a virtual disk (VMDK, VHD), AFF. TSK decides whether files belong together: when its
    size is another one, it reads the image itself."""
    if not os.path.isfile(p):
        return None
    with safety.evidence_file(p) as f:
        head = f.read(512)
        f.seek(max(0, os.fstat(f.fileno()).st_size - 512))
        tail = f.read(512)
    if head.startswith((b"KDMV", b"COWD", b"# Disk DescriptorFile", b"vhdxfile", b"conectix", b"QFI\xfb", b"AFF", b"EVF")) or b"conectix" in tail:
        return None
    files = [p]
    if m := re.fullmatch(r"(.*[._])(0+1?)", p, re.S):
        name = lambda i: f"{m[1]}{int(m[2]) + i:0{len(m[2])}d}"
    elif m := re.fullmatch(r"(.*?)(a{2,3}|A{2,3})", p, re.S):
        a, n = ord(m[2][0]), len(m[2])
        name = lambda i: m[1] + "".join(chr(a + i // 26 ** k % 26) for k in reversed(range(n))) if i < 26 ** n else None
    elif m := re.fullmatch(r"(.*)\.(bin|dmg)", p, re.S | re.I):
        name = lambda i: f"{m[1]}({i + 1}).{m[2]}" if m[2].lower() == "bin" else f"{m[1]}.{i + 1:03d}.dmgpart"
    else:
        name = lambda i: None
    while (more := name(len(files))) and os.path.isfile(more):
        files.append(os.path.realpath(more))
    if p.startswith("\\\\?\\"):  # beyond 260 characters TSK cannot be asked: it takes that prefix for a device
        return files
    try:
        whole = pytsk3.Img_Info(p, pytsk3.TSK_IMG_TYPE_RAW).get_size()
    except OSError:  # an empty file
        return files
    return next((x for x in (files, [p]) if whole == sum(map(os.path.getsize, x))), None)


def parts(path):
    """Every file that belongs to this evidence, itself first: the segments of an E01, the parts of a raw image, the extents that the
    description of a virtual disk (VMDK) names in its own folder."""
    p = str(path)
    if safety.is_block_device(p):
        return [p]
    with safety.evidence_file(p) as f:
        head = f.read(1 << 16)
    if head.startswith((b"EVF\x09\r\n\xff\x00", b"EVF2\r\n\x81\x00")):
        import pyewf
        try:
            found = pyewf.glob(p)
        except OSError:  # a name that is no .E01
            found = []
        return [p, *(x for x in found if os.path.normcase(x) != os.path.normcase(p))]
    if head.startswith(b"# Disk DescriptorFile"):
        names = re.findall(rb'^(?:RW|RDONLY) \d+ \w+ "([^"/\\:]+)"', head, re.M)
        found = [os.path.join(os.path.dirname(p), n.decode(errors="surrogateescape")) for n in names]
        return [p, *(x for x in dict.fromkeys(found) if os.path.isfile(x) and x != p)]
    return _raw_parts(p) or [p]


_VIRTUAL = {b"KDMV": "VMDK", b"COWD": "VMDK", b"# Disk DescriptorFile": "VMDK", b"vhdxfile": "VHDX", b"conectix": "VHD", b"QFI\xfb": "QCOW2", b"\x7f\x10\xda\xbe": "VDI"}


def not_unpacked(path, kind):
    """A virtual disk whose container The Sleuth Kit does not open here, as a text for the user: its bytes would be taken for the disk in it.
    (A VHD of fixed size is the disk itself with a note at its end: nothing to unpack.)"""
    if kind != "raw" or safety.is_block_device(path):
        return []
    try:
        with safety.evidence_file(path) as f:
            head = f.read(68)
    except OSError:  # moved or unplugged: whoever opens it next says so
        return []
    name = next((n for magic, n in _VIRTUAL.items() if head.startswith(magic, 64 if n == "VDI" else 0)), None)
    try:
        if not name or abs(open_image(path).get_size() - os.path.getsize(path)) >= SECTOR:  # another size: unpacked. (TSK leaves out a last half sector)
            return []
    except UNREADABLE:
        pass
    return [{"ko": f"이 파일은 가상 디스크({name})입니다. DFC는 이 형식을 풀지 못하고 파일의 바이트를 그대로 읽으므로, 안에 있는 파티션과 파일이 보이지 않습니다. raw 이미지로 바꿔 "
                   "등록하세요(예: qemu-img convert -O raw)",
             "en": f"This file is a virtual disk ({name}). DFC does not unpack this format and reads the bytes of the file as they are: the partitions and "
                   "files in it do not show. Convert it to a raw image and register that (for example: qemu-img convert -O raw)"}]


def is_container(path):
    """E01, Ex01, L01, Lx01: a copy in a format of its own, often in several files."""
    with safety.evidence_file(path) as f:
        return f.read(8) in (b"EVF\x09\r\n\xff\x00", b"EVF2\r\n\x81\x00", b"LVF\x09\r\n\xff\x00", b"LEF2\r\n\x81\x00")


def image_kind(path):
    if safety.is_block_device(path):
        return "device"
    with safety.evidence_file(path) as f:
        head = f.read(8)
    if head.startswith(b"EVF\x09\x0d\x0a\xff\x00"):
        return "e01"
    if head.startswith(b"\xd4\xc3\xb2\xa1") or head.startswith(b"\x0a\x0d\x0d\x0a") or head.startswith(b"\xa1\xb2\xc3\xd4"):
        return "pcap"
    if head.startswith(b"ElfFile\0"):
        return "evtx"
    if head.startswith(b"regf"):
        return "registry"
    if head.startswith(b"SQLite f"):
        return "sqlite"
    if head.startswith(b"LPKSHHRH"):
        return "journal"
    if head.startswith(b"L\x00\x00\x00\x01\x14\x02\x00"):  # shell link header + CLSID prefix
        return "lnk"
    if head[4:8] == b"SCCA" or head.startswith(b"MAM\x04"):  # Prefetch (plain or Win10 compressed)
        return "prefetch"
    if str(path).lower().endswith((".mem", ".vmem", ".dmp", ".lime", ".winddramimage", ".mddramimage")) or \
            head[:4] in (b"PAGE", b"PMDM", b"EMiL"):
        return "memory"
    return "raw"


def hash_file(path, algos=("md5", "sha1", "sha256"), progress=None, chunk=4 << 20, should_stop=None, size=None):
    hs = {a: hashlib.new(a) for a in algos}
    total = size or os.path.getsize(path) or 1  # block devices report 0 here; callers pass the evidence size
    done = 0
    with safety.evidence_file(path) as f:
        while b := f.read(chunk):
            if should_stop and should_stop():
                raise Cancelled()
            for h in hs.values():
                h.update(b)
            done += len(b)
            if progress:
                progress(done / total)
    return {a: h.hexdigest() for a, h in hs.items()}


FS_NAMES = {}
for _n in dir(pytsk3):
    if _n.startswith("TSK_FS_TYPE_") and isinstance(getattr(pytsk3, _n), int):
        FS_NAMES.setdefault(int(getattr(pytsk3, _n)), _n[12:])


def volumes(img):
    """Partition table via TSK volume system; empty list -> filesystem starts at offset 0."""
    try:
        vs = pytsk3.Volume_Info(img)
    except UNREADABLE:
        return {"scheme": None, "block_size": SECTOR, "partitions": []}
    scheme = {pytsk3.TSK_VS_TYPE_DOS: "MBR", pytsk3.TSK_VS_TYPE_GPT: "GPT"}.get(vs.info.vstype, str(vs.info.vstype))
    parts = []
    for p in vs:
        parts.append({"addr": p.addr, "start": p.start, "length": p.len, "desc": p.desc.decode(errors="replace"),
                      "allocated": bool(p.flags & pytsk3.TSK_VS_PART_FLAG_ALLOC),
                      "offset": p.start * vs.info.block_size})
    return {"scheme": scheme, "block_size": vs.info.block_size, "partitions": parts}


def filesystems(img):
    """Every partition (or offset 0) where a filesystem opens, plus encryption hints."""
    vi = volumes(img)
    offsets = [p["offset"] for p in vi["partitions"] if p["allocated"]] or [0]
    out = []
    for off in offsets:
        entry = {"offset": off, "fs": None, "encryption": detect_encryption(img, off)}
        try:
            fs = pytsk3.FS_Info(img, offset=off)
            i = fs.info
            entry.update(fs=FS_NAMES.get(int(i.ftype), str(i.ftype)), block_size=i.block_size,
                         block_count=i.block_count, root_inum=i.root_inum)
        except UNREADABLE:
            pass
        out.append(entry)
    return {"volume": vi, "filesystems": out, "size": img.get_size()}


def detect_encryption(img, off):
    head = img.read(off, 4096)
    if head[3:11] == b"-FVE-FS-":
        return "BitLocker"
    if head[:6] == b"LUKS\xba\xbe":
        return "LUKS"
    if head[:4] == b"SKEL" or head[0x200:0x204] == b"VERA":
        return "VeraCrypt?"
    return None


def _runs(f):
    runs = []
    for attr in f:
        if attr.info.type not in (pytsk3.TSK_FS_ATTR_TYPE_DEFAULT, pytsk3.TSK_FS_ATTR_TYPE_NTFS_DATA):
            continue
        for r in attr:
            if r.len and not (r.flags & pytsk3.TSK_FS_ATTR_RUN_FLAG_SPARSE):
                runs.append((r.addr, r.len))
    return runs


class _Joined:
    """A deleted directory entry joined with the (still free) metadata record it points to."""

    def __init__(self, name_f, meta_f):
        self.info = type("I", (), {"name": name_f.info.name, "meta": meta_f.info.meta})()
        self._m = meta_f

    def __iter__(self):
        return iter(self._m)

    def read_random(self, *a):
        return self._m.read_random(*a)

    def as_directory(self):
        return self._m.as_directory()


def _resolve_deleted(fs, f):
    addr = f.info.name.meta_addr
    if not addr:
        return f
    try:
        m = fs.open_meta(inode=addr)
    except UNREADABLE:
        return f
    if m.info.meta and not m.info.meta.flags & pytsk3.TSK_FS_META_FLAG_ALLOC:
        return _Joined(f, m)
    return f  # record reused by a live file: the old file's metadata is gone


def _resident(f):
    """True if the file's data is stored inside its metadata record (NTFS resident $DATA)."""
    for attr in f:
        if attr.info.type in (pytsk3.TSK_FS_ATTR_TYPE_DEFAULT, pytsk3.TSK_FS_ATTR_TYPE_NTFS_DATA):
            return not attr.info.flags & pytsk3.TSK_FS_ATTR_NONRES and attr.info.size > 0
    return False


WALK_LIMIT = 200_000
WALK_NAMES = 100 << 20  # characters of all paths together: with folders in folders, each path holds all names above it


def walk(fs, limit=WALK_LIMIT, limits=None):
    """Yield (path, File, name_flags) for every entry incl. deleted, guarding loops/huge trees. Reaching the limit is
    noted in `limits` when the caller passes a list."""
    seen = set()
    stack = [("", fs.open_dir(inode=fs.info.root_inum))]
    n, unread, room = 0, [], WALK_NAMES
    while stack:
        base, d = stack.pop()
        for f in d:
            name = f.info.name.name.decode(errors="replace")
            if name in (".", ".."):
                continue
            stop_here()
            room -= len(base) + len(name) + 1
            if n >= limit or room < 0:
                if limits is not None:
                    limits.append(f"항목이 많아 처음 {n:,}개까지만 살펴봤습니다 / only the first {n:,} entries were examined")
                return
            n += 1
            if not f.info.meta and f.info.name.flags & pytsk3.TSK_FS_NAME_FLAG_UNALLOC:
                f = _resolve_deleted(fs, f)  # NTFS bumps the record's sequence on delete; follow the address
            if not f.info.meta:
                if f.info.name.flags & pytsk3.TSK_FS_NAME_FLAG_UNALLOC:
                    yield f"{base}/{name}", f  # deleted name whose metadata is gone or reused
                continue
            path = f"{base}/{name}"
            yield path, f
            if f.info.meta.type == pytsk3.TSK_FS_META_TYPE_DIR and f.info.meta.addr not in seen:
                seen.add(f.info.meta.addr)
                try:
                    stack.append((path, f.as_directory()))
                except UNREADABLE:
                    if f.info.meta.flags & pytsk3.TSK_FS_META_FLAG_ALLOC:  # what is left of a deleted folder often cannot be read
                        unread.append(path)
    if unread and limits is not None:
        limits.append(f"읽지 못한 폴더 {len(unread):,}개, 그 안의 파일은 빠졌습니다 / {len(unread):,} unreadable folders, their "
                      f"files are missing: {', '.join(unread[:5])}"[:300])


def _entry(path, f):
    m, nm = f.info.meta, f.info.name
    deleted = bool(nm.flags & pytsk3.TSK_FS_NAME_FLAG_UNALLOC) or bool(m and m.flags & pytsk3.TSK_FS_META_FLAG_UNALLOC)
    e = {"path": path, "name": nm.name.decode(errors="replace"), "deleted": deleted,
         "inode": m.addr if m else None, "size": m.size if m else 0,
         "type": ("dir" if m and m.type == pytsk3.TSK_FS_META_TYPE_DIR else "file") if m else "unknown"}
    if m:
        e.update(mtime=m.mtime, atime=m.atime, ctime=m.ctime, crtime=m.crtime)
    return e


def list_files(img, offset, deleted_only=False, limits=None):
    fs = pytsk3.FS_Info(img, offset=offset)
    entries = [_entry(p, f) for p, f in walk(fs, limits=limits)]
    return [e for e in entries if e["deleted"]] if deleted_only else entries


MAGIC = {".jpg": [b"\xff\xd8\xff"], ".jpeg": [b"\xff\xd8\xff"], ".png": [b"\x89PNG"], ".gif": [b"GIF8"],
         ".pdf": [b"%PDF"], ".zip": [b"PK\x03\x04"], ".docx": [b"PK\x03\x04"], ".xlsx": [b"PK\x03\x04"],
         ".pptx": [b"PK\x03\x04"], ".bmp": [b"BM"], ".mp4": [b"ftyp"], ".txt": []}


def deleted_with_recoverability(img, offset):
    """Deleted files with a recoverability grade and the evidence behind it (master prompt area 02)."""
    return _grade_files(img, offset, pytsk3.FS_Info(img, offset=offset))


def _grade_files(img, offset, fs, on_live=None):
    """One directory walk supplies both the allocation map and the common A-D grading rules."""
    bs, last = fs.info.block_size, int(fs.info.last_block_act)  # the last block that is really in this image

    def content(e):
        """What would be recovered, None when it cannot be read to the end."""
        try:
            return b"".join(_file_chunks(fs.open_meta(inode=e["inode"])))
        except (*UNREADABLE, OverflowError):
            return None
    unread = "내용을 끝까지 읽지 못함(이미지가 잘렸거나 손상됨) / content could not be read to the end (image cut off or damaged)"
    owner = {}  # block -> allocated path; shortcut: whole-FS walk is O(files), switch to TSK block bitmap for >1M files
    items = []
    for path, f in walk(fs):
        m = f.info.meta
        if not m or m.type != pytsk3.TSK_FS_META_TYPE_REG:
            if f.info.name.flags & pytsk3.TSK_FS_NAME_FLAG_UNALLOC and not m:
                items.append((path, f, []))
            continue
        runs = _runs(f) if m.size else []
        if f.info.name.flags & pytsk3.TSK_FS_NAME_FLAG_UNALLOC or m.flags & pytsk3.TSK_FS_META_FLAG_UNALLOC:
            items.append((path, f, runs))
        else:
            if on_live and m.flags & pytsk3.TSK_FS_META_FLAG_ALLOC:
                on_live(path, m, runs)
            for a, ln in runs:
                for b in range(a, a + ln):
                    owner.setdefault(b, path)
    out = []
    for path, f, runs in items:
        e = _entry(path, f)
        blocks = [b for a, ln in runs for b in range(a, a + ln)]
        need = -(-e["size"] // bs) if e["size"] else 0
        reasons = []
        if blocks and need > len(blocks) and "FAT" in FS_NAMES.get(int(fs.info.ftype), ""):
            # FAT zeroes the chain on delete; TSK (and every FAT undeleter) assumes contiguous clusters
            # up to one block past the end of the image: a damaged entry can claim 4 GiB
            blocks = list(range(blocks[0], min(blocks[0] + need, max(blocks[0], last) + 2)))
            reasons.append("FAT 체인 소실 → 시작 클러스터부터 연속 저장 가정(조각난 파일이면 내용이 섞임) / "
                           "FAT chain lost, contiguity assumed")
        blocks = blocks[:need] if need else blocks
        taken = [b for b in blocks if b in owner]
        if not blocks and e["size"] and f.info.meta and _resident(f):
            grade = "A"
            reasons.append("데이터가 MFT 레코드 안(resident)에 있음 — 레코드가 재사용되기 전까지 복구 가능 / resident data")
            data = content(e)
            v = validate_bytes(e["name"], data or b"")
            if v["ok"] is False:
                grade = "B"
                reasons.append(unread if data is None else f"구조 검증 실패({v['why']})")
        elif not blocks:
            grade, reasons = "D", ["메타데이터에 데이터 위치 정보가 없음(블록 포인터 소거) → 카빙 필요 / no data runs left"]
        elif min(blocks) > last:
            grade, reasons = "D", ["내용이 있던 위치가 이 이미지에 없음(이미지가 중간에 잘림) / the content lies beyond the end of this image (cut off)"]
        else:
            ratio = len(taken) / len(blocks)
            if ratio == 0:
                grade = "A"
                reasons.append(f"{len(blocks)}개 블록 모두 미할당 상태 / all {len(blocks)} blocks unallocated")
            elif ratio < 1:
                grade = "B"
                reasons.append(f"{len(taken)}/{len(blocks)} 블록이 다른 파일에 재할당됨 / partially reallocated")
            else:
                grade = "C"
                reasons.append("모든 블록이 다른 파일에 재할당됨(덮어쓰기 가능성 높음) / fully reallocated")
            if taken:
                reasons.append("재할당 소유자: " + ", ".join(sorted({owner[b] for b in taken})[:3]))
            ext = Path(e["name"]).suffix.lower()
            if MAGIC.get(ext):
                head = _read_blocks(img, offset, bs, blocks[:1], 16)
                ok = any(head.startswith(mg) or mg in head[:12] for mg in MAGIC[ext])
                reasons.append("파일 헤더 시그니처 일치" if ok else "파일 헤더 시그니처 불일치(내용 손상/덮어쓰기)")
                if not ok and grade == "A":
                    grade = "B"
            if grade == "A" and max(blocks) > last:
                grade = "B"
                reasons.append(unread)
            if grade == "A" and e["inode"] and e["size"] <= 32 << 20:  # shortcut: skip >32MiB, stream-validate later
                data = content(e)
                v = validate_bytes(e["name"], data or b"")
                if data is None:
                    grade = "B"
                    reasons.append(unread)
                elif data and not data.strip(b"\0"):
                    grade = "B"
                    reasons.append("읽은 내용이 모두 0 → TRIM이나 초기화로 지워졌을 수 있음 / content is all zeros, possibly trimmed or wiped")
                elif v["ok"] is False:
                    grade = "B"
                    reasons.append(f"복구 예상 내용 구조 검증 실패({v['why']}) → 조각났거나 일부 손상 / "
                                   "predicted content fails structure check (likely fragmented)")
        e.update(grade=grade, reasons=reasons, blocks=len(blocks), reallocated=len(taken),
                 first_block=blocks[0] if blocks else None, runs=_compact(blocks))
        out.append(e)
    return out


def _read_blocks(img, fs_offset, bs, blocks, size):
    data = b""
    for b in blocks:
        try:
            data += img.read(fs_offset + b * bs, bs)
        except OSError:  # beyond the end of a cut-off image, or a bad sector
            break
        if len(data) >= size:
            break
    return data[:size]


class Unread(OSError):
    """The evidence could not be read here. Anything else that goes wrong while saving a file is about the place it is saved to."""


def pieces(img, offset, inode, max_bytes=None):
    """File content by inode, 1 MiB at a time (works for deleted entries whose metadata survives)."""
    yield from _file_chunks(_open_file(img, offset, inode), max_bytes)


def _open_file(img, offset, inode):
    try:
        return pytsk3.FS_Info(img, offset=offset).open_meta(inode=inode)
    except (*UNREADABLE, OverflowError) as x:
        raise Unread(str(x)) from x


def sample_bytes(img, offset, inode):
    """Compare even a short prefix to known lab bytes. Never use this for publishing or exporting files."""
    return b"".join(_file_chunks(_open_file(img, offset, inode), allow_short=True))


def _file_chunks(f, max_bytes=None, *, allow_short=False):
    try:
        size = f.info.meta.size if max_bytes is None else min(max_bytes, f.info.meta.size)
        off = 0
        while off < size:
            stop_here()
            chunk = f.read_random(off, min(1 << 20, size - off))
            if not chunk:
                if allow_short and off:
                    return
                raise Unread(f"unexpected end of file after {off} of {size} bytes")
            yield chunk
            off += len(chunk)
    except Unread:
        raise
    except (*UNREADABLE, OverflowError) as x:
        raise Unread(str(x)) from x


def read_file(img, offset, inode, path=None, max_bytes=None):
    """A whole file in memory, for files whose size is known to be small."""
    return b"".join(pieces(img, offset, inode, max_bytes))


def recover(img, offset, inodes, out_dir, source_path, errors=None, progress=None):
    """Recover files by inode into out_dir with path-safety and hash for each output. A file that cannot be read goes into
    `errors` when the caller passes a list; the others are still recovered."""
    out_dir = safety.check_output_dir(out_dir, source_path)
    out_dir.mkdir(parents=True, exist_ok=True)
    fs = pytsk3.FS_Info(img, offset=offset)
    results = []
    wanted = dict.fromkeys(inodes)
    try:
        names = {f.info.meta.addr: p for p, f in walk(fs) if f.info.meta and f.info.meta.addr in wanted}
    except UNREADABLE:  # no folder tree left: the inodes can still be read, only their names are unknown
        names = {}
    for index, ino in enumerate(wanted):
        stop_here()
        if progress:
            progress(0.1 + 0.85 * index / len(wanted), f"{index + 1} / {len(wanted)}")
        rel = names.get(ino, f"inode_{ino}").lstrip("/").replace("/", "__")
        dst = safety.safe_join(out_dir, f"{ino}_{rel}")
        try:
            try:
                file = fs.open_meta(inode=ino)
                claimed = file.info.meta.size
            except (*UNREADABLE, OverflowError) as x:
                raise Unread(str(x)) from x
            free = shutil.disk_usage(out_dir).free
            if claimed > free:  # a crafted entry can claim any size: this one is left out, the others still fit
                raise Unread(f"{claimed:,}바이트라고 적혀 있어 저장할 공간이 모자랍니다(남은 공간 {free:,}바이트) / claims {claimed:,} bytes, only {free:,} are free")
            dst, size, sha, head, tail = safety.save_result(
                dst, _file_chunks(file, allow_short=True), source_path, expected_size=claimed)
        except Unread as x:
            if errors is None:
                raise
            errors.append(f"{names.get(ino) or f'inode {ino}'}: {x}"[:300])
            continue
        valid = validate_bytes(rel, head if size <= 1024 else head + tail)
        if size < claimed:
            valid = {"ok": False, "why": f"일부만 저장 / partial file ({size}/{claimed} bytes)"}
            if errors is not None:
                errors.append(f"{ino}: {valid['why']}")
        results.append({"inode": ino, "path": names.get(ino), "out": str(dst), "size": size,
                        "partial": size < claimed, "expected_size": claimed, "sha256": sha, "valid": valid})
    return results


def validate_bytes(name, data):
    """Result verification: does the content look like the type its name claims (header/trailer)?"""
    ext = Path(name).suffix.lower()
    if not data:
        return {"ok": False, "why": "empty"}
    if ext in (".jpg", ".jpeg"):
        ok = data[:3] == b"\xff\xd8\xff" and b"\xff\xd9" in data[-64:]
        return {"ok": ok, "why": "JPEG SOI/EOI" + ("" if ok else " 불일치")}
    if ext == ".png":
        ok = data[:8] == b"\x89PNG\r\n\x1a\n" and b"IEND" in data[-16:]
        return {"ok": ok, "why": "PNG signature/IEND" + ("" if ok else " 불일치")}
    if ext == ".pdf":
        ok = data[:4] == b"%PDF" and b"%%EOF" in data[-1024:]
        return {"ok": ok, "why": "PDF header/%%EOF" + ("" if ok else " 불일치")}
    if ext in MAGIC and MAGIC[ext]:
        ok = any(data.startswith(m) for m in MAGIC[ext])
        return {"ok": ok, "why": "magic"}
    return {"ok": None, "why": "검증 규칙 없음 / no validator"}


class PatchedImg(pytsk3.Img_Info):
    """Copy-on-read overlay: original image + in-memory sector patches. Lets partition fixes be previewed
    without writing anything to the evidence (master prompt area 03: apply to image first)."""

    def __init__(self, base, patches: dict[int, bytes]):
        self._b, self._p = base, patches
        super().__init__(url="", type=pytsk3.TSK_IMG_TYPE_EXTERNAL)

    def read(self, offset, size):
        data = bytearray(self._b.read(offset, size))
        for poff, pb in self._p.items():
            lo, hi = max(offset, poff), min(offset + len(data), poff + len(pb))
            if lo < hi:
                data[lo - offset:hi - offset] = pb[lo - poff:hi - poff]
        return bytes(data)

    def get_size(self):
        return self._b.get_size()


def mbr_with_partition(img, start_lba, sectors, ptype=0x0E, slot=0):
    """Return a patched MBR sector containing the given partition entry (for preview/export)."""
    import struct
    mbr = bytearray(img.read(0, SECTOR))
    if mbr[510:512] != b"\x55\xaa":
        mbr[510:512] = b"\x55\xaa"
    struct.pack_into("<B3sB3sII", mbr, 446 + 16 * slot, 0, b"\xfe\xff\xff", ptype, b"\xfe\xff\xff", start_lba, sectors)
    return bytes(mbr)


def _compact(blocks):
    """[3,4,5,9] -> [[3,3],[9,1]] (start, length) — the block list as the disk map draws it."""
    out = []
    for b in blocks:
        if out and out[-1][0] + out[-1][1] == b:
            out[-1][1] += 1
        else:
            out.append([b, 1])
    return out


# cell classes, in drawing order (index into each cell's count vector)
MAP_CLASSES = ["meta", "file", "free", "A", "B", "C", "D", "overwritten"]


def block_map(img, offset, cells=1024, image_path=None, start=0, end=None):
    """Allocation map of one file system, bucketed into `cells` for drawing.
    Allocation truth comes from TSK `blkls -l -e` when available; data runs of live files mark user data, the rest of
    the allocated blocks is file-system metadata; deleted files are placed with their recoverability grade.
    Every deleted file keeps its exact runs so the UI can highlight it.
    `start`/`end` (block indexes within the file system) zoom the drawn window; `used_end` is where allocation ends."""
    from . import engines
    fs = pytsk3.FS_Info(img, offset=offset)
    bs, first = int(fs.info.block_size), int(fs.info.first_block)
    # a damaged superblock can claim any size and an image can be cut off: draw the blocks that are really there
    bc = max(1, min(int(fs.info.block_count), int(fs.info.last_block_act) - first + 1))
    lo, hi = max(0, int(start)), min(bc, int(end) if end else bc)
    if hi <= lo:
        lo, hi = 0, bc
    cells = max(1, min(cells, hi - lo))
    per = -(-(hi - lo) // cells)
    cells = -(-(hi - lo) // per)
    cls = bytearray(bc)  # 0 unknown/meta, 1 file, 2 free
    source = "file runs only (TSK CLI missing: metadata vs free not distinguished)"
    fls = engines.which("blkls")
    if fls and image_path:
        sector_off = offset // 512
        there = [f"{first}-{first + bc - 1}"] if bc < fs.info.block_count else []
        r = engines.run_on(image_path, [str(fls), "-l", "-e", "-o", str(sector_off), str(image_path), *there], timeout=3600)
        if r.returncode == 0:
            for line in r.stdout.splitlines():
                a, _, st = line.partition("|")
                if st[:1] == "f" and a.isdigit():
                    b = int(a) - first
                    if 0 <= b < bc:
                        cls[b] = 2
            source = "TSK blkls -l -e (block allocation) + pytsk3 data runs"
    live = []

    def mark(path, m, runs):
        for a, ln in runs:
            for b in range(max(a - first, 0), min(a - first + ln, bc)):
                cls[b] = 1
        if runs and len(live) < 5000:
            live.append({"path": path, "inode": int(m.addr), "size": int(m.size), "runs": [[a, ln] for a, ln in runs],
                         "system": path.rsplit("/", 1)[-1].startswith("$")})
    deleted = _grade_files(img, offset, fs, mark)
    counts = [[0] * len(MAP_CLASSES) for _ in range(cells)]
    for b in range(lo, hi):
        counts[(b - lo) // per][cls[b]] += 1
    gi = {g: MAP_CLASSES.index(g) for g in "ABCD"}
    for d in deleted:
        for a, ln in d.get("runs", []):
            for b in range(max(a - first, lo), min(a - first + ln, hi)):
                c = (b - lo) // per
                if cls[b] == 2:  # still free: the old content is (probably) there
                    counts[c][2] -= 1
                    counts[c][gi[d["grade"]]] += 1
                else:  # now owned by something else
                    counts[c][MAP_CLASSES.index("overwritten")] += 1
    used_end = next((b + 1 for b in range(bc - 1, -1, -1) if cls[b] != 2), 0)
    return {"fs": FS_NAMES.get(int(fs.info.ftype), "?"), "offset": offset, "block_size": bs, "block_count": hi - lo,
            "fs_block_count": bc, "window": [lo, hi], "used_end": used_end,
            "first_block": first + lo, "blocks_per_cell": per, "classes": MAP_CLASSES, "cells": counts,
            "files": live, "deleted": [{k: d.get(k) for k in ("path", "inode", "size", "grade", "runs", "reasons",
                                                         "deleted", "reallocated", "mtime")} for d in deleted],
            "source": source}
