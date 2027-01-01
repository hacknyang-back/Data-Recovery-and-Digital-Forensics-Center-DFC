"""Deterministic FAT16 image builder with delete/overwrite/fragmentation and an answer manifest.

Rules follow the Microsoft FAT spec: delete = first dir-entry byte 0xE5 + FAT chain zeroed (data untouched);
allocation = lowest free cluster first (so later writes overwrite freed clusters, like real drivers mostly do).
Simplifications (stated in the manifest): 8.3 names only (no LFN), single partition, 512-byte sectors.
"""
import hashlib
import struct
from dataclasses import dataclass, field

SECTOR = 512
PART_LBA = 2048
EOC = 0xFFFF


@dataclass
class Entry:
    path: str
    data: bytes
    is_dir: bool = False
    clusters: list = field(default_factory=list)
    deleted: bool = False
    ts: int = 0
    dir_slot: tuple = None  # (parent path, index)


def _83(name):
    base, _, ext = name.upper().partition(".")
    assert 1 <= len(base) <= 8 and len(ext) <= 3 and all(c.isalnum() or c in "_-~" for c in base + ext), name
    return base.ljust(8).encode() + ext.ljust(3).encode()


def _dos_dt(ts):
    import time
    t = time.gmtime(ts)
    return ((t.tm_hour << 11) | (t.tm_min << 5) | (t.tm_sec // 2),
            ((t.tm_year - 1980) << 9) | (t.tm_mon << 5) | t.tm_mday)


class Fat16Image:
    def __init__(self, size_mb=16, spc=2, label="DFCLAB", volid=0x1234ABCD):
        self.total = size_mb * 2048
        self.part_sectors = self.total - PART_LBA
        self.spc, self.label, self.volid = spc, label, volid
        self.reserved, self.nfats, self.root_entries = 1, 2, 512
        self.root_secs = self.root_entries * 32 // SECTOR
        clusters = self.part_sectors // spc
        self.fat_secs = -(-(clusters + 2) * 2 // SECTOR)
        self.data_start = self.reserved + self.nfats * self.fat_secs + self.root_secs
        self.nclusters = (self.part_sectors - self.data_start) // spc
        assert 4085 <= self.nclusters < 65525, "not a FAT16-sized volume"
        self.fat = [0] * (self.nclusters + 2)
        self.fat[0], self.fat[1] = 0xFFF8, 0xFFFF
        self.data = bytearray(self.nclusters * spc * SECTOR)
        self.entries: dict[str, Entry] = {}
        self.history: list[Entry] = []
        self.dirs = {"": []}  # parent path -> list of Entry (slot order; deleted entries stay in slot)
        self.log = []

    # ---- allocation ------------------------------------------------------------------
    @property
    def csize(self):
        return self.spc * SECTOR

    def _alloc(self, n, gap=0):
        """Lowest-free-first; gap>0 skips `gap` free clusters between pieces to force fragmentation."""
        got, skip = [], 0
        for c in range(2, self.nclusters + 2):
            if self.fat[c] == 0:
                if skip:
                    skip -= 1
                    continue
                got.append(c)
                if gap and len(got) % max(1, n // 2) == 0:
                    skip = gap
                if len(got) == n:
                    break
        assert len(got) == n, "volume full"
        for a, b in zip(got, got[1:] + [None]):
            self.fat[a] = b if b else EOC
        return got

    def _write_clusters(self, clusters, data):
        cs = self.csize
        for i, c in enumerate(clusters):
            chunk = data[i * cs:(i + 1) * cs]
            off = (c - 2) * cs
            self.data[off:off + cs] = chunk.ljust(cs, b"\0")

    # ---- operations --------------------------------------------------------------------
    def mkdir(self, path, ts):
        parent, _, _ = path.rpartition("/")
        e = Entry(path=path, data=b"", is_dir=True, ts=ts, clusters=self._alloc(1))
        self._link(parent, e)
        self.dirs[path] = []
        self._write_clusters(e.clusters, b"")
        self.log.append(("mkdir", path))
        return e

    def add(self, path, data, ts, fragment_gap=0):
        parent, _, _ = path.rpartition("/")
        n = max(1, -(-len(data) // self.csize))
        e = Entry(path=path, data=data, ts=ts, clusters=self._alloc(n, fragment_gap) if data else [])
        self._write_clusters(e.clusters, data)
        self._link(parent, e)
        self.log.append(("add", path, len(data), fragment_gap))
        return e

    def delete(self, path, trim=False):
        e = self.entries.pop(path)
        e.deleted = True
        for c in e.clusters:
            self.fat[c] = 0  # chain zeroed, data stays
        if trim:  # SSD TRIM model: freed blocks read back as zeros
            self._write_clusters(e.clusters, b"")
        self.log.append(("delete", path))
        return e

    def _link(self, parent, e):
        self.entries[e.path] = e
        self.history.append(e)
        self.dirs[parent].append(e)

    # ---- serialisation -------------------------------------------------------------------
    def _dirent(self, e, name=None):
        nm = name or _83(e.path.rpartition("/")[2])
        if e.deleted:
            nm = b"\xe5" + nm[1:]
        t, d = _dos_dt(e.ts)
        first = e.clusters[0] if e.clusters else 0
        return struct.pack("<11sBBBHHHHHHHI", nm, 0x10 if e.is_dir else 0x20, 0, 0, t, d, d, 0, t, d, first,
                           0 if e.is_dir else len(e.data))

    def _dir_bytes(self, path):
        out = b""
        if path:
            e = next(x for x in self.history if x.path == path and x.is_dir)
            parent = path.rpartition("/")[0]
            pe = next((x for x in self.history if x.path == parent and x.is_dir), None)
            dot = Entry(path=".", data=b"", is_dir=True, ts=e.ts, clusters=e.clusters)
            dotdot = Entry(path="..", data=b"", is_dir=True, ts=e.ts, clusters=pe.clusters if pe else [])
            out += self._dirent(dot, b".          ") + self._dirent(dotdot, b"..         ")
        for x in self.dirs[path]:
            out += self._dirent(x)
        return out

    def build(self) -> bytes:
        bs = bytearray(SECTOR)
        bs[0:3] = b"\xeb\x3c\x90"
        bs[3:11] = b"HNDFCLAB"
        struct.pack_into("<HBHBHHBHHHII", bs, 11, SECTOR, self.spc, self.reserved, self.nfats, self.root_entries,
                         0 if self.part_sectors > 0xFFFF else self.part_sectors, 0xF8, self.fat_secs, 63, 255,
                         PART_LBA, self.part_sectors if self.part_sectors > 0xFFFF else 0)
        struct.pack_into("<BBBI11s8s", bs, 36, 0x80, 0, 0x29, self.volid, self.label.ljust(11).encode(),
                         b"FAT16   ")
        bs[510:512] = b"\x55\xaa"
        fat = struct.pack(f"<{len(self.fat)}H", *self.fat).ljust(self.fat_secs * SECTOR, b"\0")
        root = self._dir_bytes("").ljust(self.root_secs * SECTOR, b"\0")
        for d in self.dirs:
            if d:
                e = next(x for x in self.history if x.path == d and x.is_dir)
                self._write_clusters(e.clusters, self._dir_bytes(d))
        part = bytes(bs) + fat * self.nfats + root + bytes(self.data)
        part = part.ljust(self.part_sectors * SECTOR, b"\0")
        mbr = bytearray(SECTOR)
        struct.pack_into("<I", mbr, 440, self.volid ^ 0xA5A5A5A5)
        # CHS fields set to max (LBA-only), type 0x06 = FAT16 >32MB / 0x0E LBA; use 0x0E.
        struct.pack_into("<B3sB3sII", mbr, 446, 0x00, b"\xfe\xff\xff", 0x0E, b"\xfe\xff\xff", PART_LBA,
                         self.part_sectors)
        mbr[510:512] = b"\x55\xaa"
        return bytes(mbr) + bytes((PART_LBA - 1) * SECTOR) + part

    # ---- answer manifest --------------------------------------------------------------------
    def manifest(self, *, identity=False):
        # TSK numbers FAT directory entries from 3 at the first root slot. The two dot entries
        # precede real names in subdirectories. Compute from the layout, never from the observed results.
        slots = {}
        if identity:
            for parent, entries in self.dirs.items():
                first = 3
                if parent:
                    cluster = self.entries[parent].clusters[0]
                    first += self.root_entries + (cluster - 2) * self.csize // 32 + 2
                for slot, entry in enumerate(entries, first):
                    slots[id(entry)] = slot
        live = {c for e in self.entries.values() for c in e.clusters}
        cs = self.csize
        files = []
        for e in self.history:
            if e.is_dir:
                continue
            cur = self.data_view(e.clusters, len(e.data))
            over = [c for c in e.clusters if c in live] if e.deleted else []
            contiguous = all(b == a + 1 for a, b in zip(e.clusters, e.clusters[1:]))
            if not e.deleted:
                expect = "allocated"
            elif cur == e.data and contiguous:
                expect = "recoverable"
            elif cur == e.data:
                expect = "fragmented"  # bytes intact but FAT chain gone: naive contiguous recovery fails
            elif over:
                expect = "partially_overwritten" if len(over) < len(e.clusters) else "overwritten"
            else:
                expect = "damaged"
            files.append({"path": "/" + e.path, "name": e.path.rpartition("/")[2], "size": len(e.data),
                          "sha256": hashlib.sha256(e.data).hexdigest(), "deleted": e.deleted,
                          **({"inode": slots[id(e)]} if identity else {}),
                          "clusters": e.clusters, "contiguous": contiguous, "overwritten_clusters": over,
                          "expected": expect,
                          "image_offset": (PART_LBA + self.data_start) * SECTOR + (e.clusters[0] - 2) * cs
                          if e.clusters else None})
        return {"format": "FAT16", "sector_size": SECTOR, "partition_lba": PART_LBA,
                "cluster_size": cs, "data_start_sector": self.data_start, "clusters": self.nclusters,
                "files": files, "operations": self.log,
                "simplifications": ["8.3 이름만 사용(LFN 없음)", "단일 파티션", "할당은 최저 빈 클러스터 우선"]}

    def data_view(self, clusters, size):
        cs = self.csize
        return b"".join(bytes(self.data[(c - 2) * cs:(c - 1) * cs]) for c in clusters)[:size]
