"""Lab images on real third-party filesystem implementations (no root, no mounting):
FAT32 = GNU mtools, NTFS = mkntfs + ntfscp (+ ntfsdel.py for deletion), ext4 = mkfs.ext4 + debugfs.
Time is frozen with libfaketime so the same recipe + seed gives the same bytes.

Answer key: every file's on-disk byte ranges are read from TSK while the file is still allocated; at the end the
bytes there are compared with the original data -> intact / partially_overwritten / overwritten, then mapped per FS
to what a metadata-based recovery can achieve.
"""
import hashlib
import os
import random
import struct
import tempfile
import time
import uuid
import zlib
from pathlib import Path

import pytsk3

from .. import engines
from .artgen import make_data
from .ntfsdel import Ntfs

SECTOR = 512
PART_LBA = 2048
# scripts/fetch-tools.sh, or the libfaketime package of the system (docs/ADMIN_INSTALL.md)
FT = next((p for p in (engines.TOOLS / "usr/lib/x86_64-linux-gnu/faketime/libfaketime.so.1",
                       *sorted(Path("/usr/lib").glob("*/faketime/libfaketime.so.1"))) if p.exists()), None)
MBR_TYPE = {"fat32": 0x0C, "ntfs": 0x07, "ext4": 0x83}
_BASIC_DATA = "EBD0A0A2-B9E5-4433-87C0-68B6B72699C7"
GPT_GUID = {"fat32": _BASIC_DATA, "ntfs": _BASIC_DATA, "ext4": "0FC63DAF-8483-4772-8E79-3D69D8477DE4"}


# Every feature by name. The default list differs between versions of e2fsprogs (1.47 adds an orphan file, which moves every inode and block
# after it), and the lessons name those numbers: a learner on Windows must find them at the same place.
EXT4_FEATURES = ("none,has_journal,ext_attr,resize_inode,dir_index,filetype,extent,64bit,flex_bg,sparse_super,large_file,huge_file,dir_nlink,"
                 "extra_isize,metadata_csum")


class ToolError(RuntimeError):
    pass


def _run_windows(args, ts):
    """Same programs as on Linux, built for Windows by packaging/windows. No libfaketime there: mtools, e2fsprogs and
    our patched ntfsprogs take the frozen clock from SOURCE_DATE_EPOCH."""
    name, rest, cwd = args[0], [str(a) for a in args[1:]], None
    if name in ("mformat", "mcopy", "mdel", "mmd"):
        # mtools reads "C:" as a DOS drive and a backslash as an escape: use names relative to the image's folder
        cwd = os.path.dirname(rest[rest.index("-i") + 1])
        rest = [os.path.relpath(a, cwd).replace("\\", "/") if os.path.isabs(a) and os.path.exists(a) else a for a in rest]
        exe, rest = "mtools", ["-c", name, *rest]
    elif name == "mkfs.ext4":
        exe, rest = name, ["-t", "ext4", *rest]
    else:
        exe = name
    path = engines.which(exe)
    if not path:
        raise ToolError(f"엔진 없음: {name} — 설치: {engines.WIN_HINT} / {name} is missing")
    return engines.run([path, *rest], timeout=120, cwd=cwd, env={
        "MTOOLS_SKIP_CHECK": "1", "TZ": "UTC", "SOURCE_DATE_EPOCH": str(int(ts)), "E2FSPROGS_FAKE_TIME": str(int(ts))})


def _run(args, ts):
    if engines.IS_WINDOWS:
        r = _run_windows(args, ts)
        noise = [l for l in r.stderr.splitlines() if l.strip() and not l.startswith("debugfs ")]
        if r.returncode != 0 or (args[0] == "debugfs" and noise):
            raise ToolError(f"{' '.join(map(str, args))}: {r.stderr.strip()[:300]}")
        return r.stdout
    if not engines.which(args[0]):
        raise ToolError(f"엔진 없음: {args[0]} — 설치: docs/ADMIN_INSTALL.md / {args[0]} is missing, see docs/ADMIN_INSTALL.md")
    env = engines.tool_env()
    env.update(MTOOLS_SKIP_CHECK="1", TZ="UTC", E2FSPROGS_FAKE_TIME=str(int(ts)))
    if FT:
        env.update(LD_PRELOAD=str(FT), FAKETIME=time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime(ts)))
    import subprocess
    r = subprocess.run(args, capture_output=True, text=True, env=env, timeout=120, stdin=subprocess.DEVNULL)
    noise = [l for l in r.stderr.splitlines() if l.strip() and not l.startswith("debugfs ")]
    if r.returncode != 0 or (args[0] == "debugfs" and noise):
        raise ToolError(f"{' '.join(map(str, args))}: {r.stderr.strip()[:300]}")
    return r.stdout


class Builder:
    def __init__(self, fs, part, size_mb, label, rng, ts):
        self.fs, self.part, self.rng, self.ts = fs, str(part), rng, ts
        with open(part, "wb") as f:
            f.truncate(size_mb << 20)
        sectors = (size_mb << 20) // SECTOR
        if fs == "fat32":
            _run(["mformat", "-i", self.part, "-F", "-c", "1", "-N", f"{rng.getrandbits(32):08X}", "-v", label[:11],
                  "-T", str(sectors), "-h", "255", "-s", "63", "-H", str(PART_LBA), "::"], ts)
        elif fs == "ntfs":
            _run(["mkntfs", "-q", "-F", "-Q", "-T", "-s", "512", "-p", str(PART_LBA), "-H", "255", "-S", "63",
                  "-c", "4096", "-L", label, self.part], ts)
        elif fs == "ext4":
            u = "%08x-%04x-%04x-%04x-%012x" % tuple(rng.getrandbits(b) for b in (32, 16, 16, 16, 48))
            _run(["mkfs.ext4", "-q", "-F", "-O", EXT4_FEATURES, "-b", "1024", "-U", u, "-E", f"hash_seed={u},lazy_itable_init=0",
                  "-L", label, "-N", "256", self.part], ts)
        else:
            raise ValueError(fs)

    def _tmpfile(self, data):
        t = tempfile.NamedTemporaryFile(delete=False)
        t.write(data)
        t.close()
        return t.name

    def mkdir(self, path):
        if self.fs == "fat32":
            _run(["mmd", "-i", self.part, f"::/{path}"], self.ts)
        elif self.fs == "ext4":
            _run(["debugfs", "-w", "-R", f"mkdir /{path}", self.part], self.ts)
        else:
            raise NotImplementedError("ntfs labs: root directory only")

    def add(self, path, data):
        src = self._tmpfile(data)
        try:
            if self.fs == "fat32":
                _run(["mcopy", "-i", self.part, src, f"::/{path}"], self.ts)
            elif self.fs == "ntfs":
                if "/" in path:
                    raise NotImplementedError("ntfs labs: root directory only")
                _run(["ntfscp", "-f", self.part, src, f"/{path}"], self.ts)
            else:
                quoted = f'"{src}"' if " " in src else src  # debugfs splits its command at blanks
                _run(["debugfs", "-w", "-R", f"write {quoted} /{path}", self.part], self.ts)
                if engines.IS_WINDOWS:  # debugfs takes the permissions of the file it copies; on Linux a temporary file has these
                    _run(["debugfs", "-w", "-R", f'sif "/{path}" mode 0100600', self.part], self.ts)
        finally:
            os.unlink(src)

    def delete(self, path, inode):
        if self.fs == "fat32":
            _run(["mdel", "-i", self.part, f"::/{path}"], self.ts)
        elif self.fs == "ntfs":
            n = Ntfs(self.part)
            try:
                n.delete(inode)
            finally:
                n.close()
        else:
            _run(["debugfs", "-w", "-R", f"rm /{path}", self.part], self.ts)
            # The kernel's ext4 unlink truncates: size 0 and an empty extent tree. debugfs keeps them, so wipe them
            # here to get kernel-realistic deleted inodes (the name stays in the dir block slack).
            cmds = [f"sif <{inode}> size 0", f"sif <{inode}> block[0] 0xF30A"] + \
                   [f"sif <{inode}> block[{i}] 0" for i in [*range(3, 12), "IND", "DIND", "TIND"]]
            for c in cmds:
                _run(["debugfs", "-w", "-R", c, self.part], self.ts)

    def locate(self, path):
        """Inode, partition-relative byte ranges and any 8.3 alias while the file is still live."""
        img = pytsk3.Img_Info(self.part)
        fs = pytsk3.FS_Info(img)
        f = fs.open("/" + path)
        bs = fs.info.block_size
        short = f.info.name.shrt_name if self.fs == "fat32" and f.info.name else None
        alias = short.decode(errors="replace") if short else None
        ranges = []
        for attr in f:
            if attr.info.type not in (pytsk3.TSK_FS_ATTR_TYPE_DEFAULT, pytsk3.TSK_FS_ATTR_TYPE_NTFS_DATA):
                continue
            if not attr.info.flags & pytsk3.TSK_FS_ATTR_NONRES:
                return f.info.meta.addr, [], alias  # resident (data lives inside the MFT record)
            for r in attr:
                if r.len and not r.flags & pytsk3.TSK_FS_ATTR_RUN_FLAG_SPARSE:
                    ranges.append(((r.addr) * bs, r.len * bs))
        return f.info.meta.addr, ranges, alias


def write_gpt(path, disk_guid, type_guid, part_guid, start, sectors, name):
    """One-partition GUID partition table: protective MBR, primary and backup header + entry array (UEFI 2.x §5)."""
    total = os.path.getsize(path) // SECTOR
    entry = uuid.UUID(type_guid).bytes_le + uuid.UUID(part_guid).bytes_le + struct.pack(
        "<QQQ", start, start + sectors - 1, 0) + name.encode("utf-16-le").ljust(72, b"\0")
    table = entry.ljust(128 * 128, b"\0")

    def header(here, other, table_lba):
        h = struct.pack("<8sIIIIQQQQ16sQIII", b"EFI PART", 0x10000, 92, 0, 0, here, other, 34, total - 34,
                        uuid.UUID(disk_guid).bytes_le, table_lba, 128, 128, zlib.crc32(table))
        return (h[:16] + struct.pack("<I", zlib.crc32(h)) + h[20:]).ljust(SECTOR, b"\0")

    mbr = bytearray(SECTOR)
    struct.pack_into("<B3sB3sII", mbr, 446, 0, b"\0\x02\0", 0xEE, b"\xff\xff\xff", 1, min(total - 1, 0xFFFFFFFF))
    mbr[510:512] = b"\x55\xaa"
    with open(path, "r+b") as f:
        f.write(bytes(mbr) + header(1, total - 1, 2) + table)
        f.seek((total - 33) * SECTOR)
        f.write(table + header(total - 1, 1, total - 33))


def build_disk(part_path, disk_path, fs, table, rng):
    psize = os.path.getsize(part_path)
    tail = 34 * SECTOR if table == "gpt" else 0
    with open(disk_path, "wb") as d, open(part_path, "rb") as p:
        d.truncate(PART_LBA * SECTOR + psize + tail)
        d.seek(PART_LBA * SECTOR)
        while b := p.read(4 << 20):
            d.write(b)
    if table == "mbr":
        with open(disk_path, "r+b") as d:
            mbr = bytearray(SECTOR)
            struct.pack_into("<I", mbr, 440, rng.getrandbits(32))
            struct.pack_into("<B3sB3sII", mbr, 446, 0, b"\xfe\xff\xff", MBR_TYPE[fs], b"\xfe\xff\xff", PART_LBA,
                             psize // SECTOR)
            mbr[510:512] = b"\x55\xaa"
            d.write(mbr)
    else:
        g = lambda: "%08X-%04X-%04X-%04X-%012X" % tuple(rng.getrandbits(b) for b in (32, 16, 16, 16, 48))
        # byte for byte what sgdisk writes (tested), so labs need neither gdisk on Linux nor an unofficial build on Windows
        write_gpt(disk_path, g(), GPT_GUID[fs], g(), PART_LBA, psize // SECTOR, "DFC-LAB")


def build(recipe, gens, out_dir, originals=None):
    """Returns (disk_path, manifest)."""
    fs_kind = recipe["fs"]
    rng = random.Random(recipe["seed"])
    ts = 1735689600 + recipe["seed"] % 86400
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as td:
        part = Path(td) / "part.img"
        b = Builder(fs_kind, part, recipe.get("size_mb", 32), recipe.get("label", "DFCLAB"), rng, ts)
        files, log = {}, []
        for op in recipe["ops"]:
            ts += rng.randrange(60, 7200)  # always consumed, so pinning one op never changes the others
            if "at" in op:  # pin the clock for this op (e.g. a log's mtime must follow its last line)
                ts = int(op["at"])
            b.ts = ts
            kind = op["op"]
            if kind == "mkdir":
                b.mkdir(op["path"])
            elif kind == "add":
                data = make_data(op, rng, gens)
                if originals is not None:
                    originals[hashlib.sha256(data).hexdigest()] = data
                b.add(op["path"], data)
                ino, ranges, short_name = b.locate(op["path"])
                files[op["path"]] = {"path": "/" + op["path"], "name": op["path"].rsplit("/", 1)[-1],
                                     "data": data, "inode": ino, "short_name": short_name, "ranges": ranges, "deleted": False, "ts": ts}
            elif kind == "timestomp":  # NTFS only: back-date $SI like anti-forensic tools do
                assert fs_kind == "ntfs", "timestomp is an NTFS lab operation"
                n = Ntfs(str(part))
                try:
                    n.set_si_times(files[op["path"]]["inode"], (int(op["to"]) + 11644473600) * 10_000_000)
                finally:
                    n.close()
                files[op["path"]]["timestomped"] = int(op["to"])
            elif kind == "delete":
                f = files[op["path"]]
                b.delete(op["path"], f["inode"])
                f["deleted"] = True
                # a later file with the same name is a different file
                files[f"{op['path']}#deleted{len(log)}"] = files.pop(op["path"])
            else:
                raise ValueError(f"unsupported op for {fs_kind}: {kind}")
            log.append([kind, op.get("path")])
        final = part.read_bytes()
        live_inodes = {f["inode"] for f in files.values() if not f["deleted"]}
        out = []
        for f in files.values():
            data = f["data"]
            got = b"".join(final[o:o + n] for o, n in f["ranges"])[:len(data)] if f["ranges"] else None
            chunks = [(o, n) for o, n in f["ranges"]]
            bad = 0
            pos = 0
            for o, n in chunks:
                seg = data[pos:pos + n]
                if seg and final[o:o + len(seg)] != seg:
                    bad += 1
                pos += n
            contiguous = len(f["ranges"]) <= 1
            if not f["deleted"]:
                exp = "allocated"
            elif fs_kind == "ntfs" and f["inode"] in live_inodes:
                exp = "metadata_reused"
            elif not f["ranges"]:
                exp = "resident" if fs_kind == "ntfs" else "empty"
            elif got == data:
                exp = {"fat32": "recoverable" if contiguous else "fragmented", "ntfs": "recoverable",
                       "ext4": "carve_only" if contiguous else "lost_fragmented"}[fs_kind]
            else:
                exp = "partially_overwritten" if bad < len(chunks) else "overwritten"
            out.append({"path": f["path"], "name": f["name"], "size": len(data),
                        "sha256": hashlib.sha256(data).hexdigest(), "deleted": f["deleted"], "inode": f["inode"],
                        **({"short_name": f["short_name"]} if originals is not None and f["short_name"] else {}),
                        "timestomped": f.get("timestomped"), "contiguous": contiguous, "fragments": len(f["ranges"]), "expected": exp,
                        "image_offset": PART_LBA * SECTOR + f["ranges"][0][0] if f["ranges"] else None})
        disk = out_dir / f"{recipe['id']}.img"
        build_disk(part, disk, fs_kind, recipe.get("table", "mbr"), rng)
    rules = {"fat32": ["GNU mtools 구현: 삭제 시 엔트리 0xE5 + FAT 체인 0, 데이터 유지"],
             "ntfs": ["mkntfs/ntfscp로 생성, 삭제는 DFC ntfsdel(MFT in-use 해제, $Bitmap·$MFT:$BITMAP 해제, $I30 엔트리 제거)",
                      "$LogFile/$UsnJrnl 기록은 남기지 않음(단순화)", "작은 파일은 MFT 레코드 안에 resident로 저장"],
             "ext4": ["mkfs.ext4/debugfs 생성, 삭제 후 커널처럼 i_size=0·extent 트리 초기화",
                      "→ 메타데이터 복구 불가, 카빙 대상", "저널 잔존 정보는 모델링하지 않음"]}[fs_kind]
    return disk, {"format": fs_kind.upper(), "table": recipe.get("table", "mbr"), "sector_size": SECTOR,
                  "partition_lba": PART_LBA, "files": out, "operations": log, "simplifications": rules}
