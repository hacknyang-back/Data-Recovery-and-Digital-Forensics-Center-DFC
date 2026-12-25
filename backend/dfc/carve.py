"""Header/footer signature carving over a raw byte source, with dedupe and structural validation."""
import hashlib
import shutil

from . import disk, safety

# type: (header, footer, extra bytes after footer, max size)
SIGNATURES = {
    "jpg": (b"\xff\xd8\xff", b"\xff\xd9", 0, 20 << 20),
    "png": (b"\x89PNG\r\n\x1a\n", b"IEND\xaeB`\x82", 0, 20 << 20),
    "gif": (b"GIF89a", b"\x00\x3b", 0, 10 << 20),
    "pdf": (b"%PDF-", b"%%EOF", 1, 50 << 20),
    "zip": (b"PK\x03\x04", b"PK\x05\x06", 18, 50 << 20),
}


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


def _last(read, what, lo, hi, window=1 << 20):
    """The last occurrence of `what` between `lo` and `hi`, None when there is none."""
    while hi - lo >= len(what):
        a = max(lo, hi - window)
        i = read(a, hi - a).rfind(what)
        if i != -1:
            return a + i
        if a == lo:
            break
        hi = a + len(what) - 1
    return None


def carve(read, size, types=None, custom=None, chunk=8 << 20, progress=None, should_stop=None, start=0):
    """Yield carved hits. `read(off, n)` reads the source. custom: [{name, header_hex, footer_hex, max}]."""
    sigs = {t: SIGNATURES[t] for t in (types or SIGNATURES)}
    for c in custom or []:
        sigs[c["name"]] = (bytes.fromhex(c["header_hex"]), bytes.fromhex(c.get("footer_hex", "")), 0,
                           max(1, min(int(c.get("max", 10 << 20)), 1 << 30)))
        if len(sigs[c["name"]][0]) < 2:
            raise ValueError("헤더는 2바이트 이상이어야 합니다 / a header needs at least two bytes")
    footers = {t: _Next(read, size, s[1]) for t, s in sigs.items() if s[1]}
    pdf_headers = _Next(read, size, SIGNATURES["pdf"][0])
    longest = max(len(h) for h, *_ in sigs.values())
    seen = set()
    off = start
    while off < size:
        if should_stop and should_stop():
            return
        buf = read(off, min(chunk + longest, size - off))
        hits = []
        for t, (hdr, *_r) in sigs.items():
            i = buf.find(hdr)
            while i != -1 and i < chunk:
                hits.append((off + i, t))
                i = buf.find(hdr, i + 1)
        for pos, t in sorted(hits):
            if should_stop and should_stop():
                return
            hdr, ftr, extra, mx = sigs[t]
            if t == "jpg" and read(pos + 3, 1) not in (b"\xe0", b"\xe1", b"\xdb", b"\xee", b"\xc0", b"\xc4", b"\xfe"):
                continue  # FFD8FF followed by an unlikely marker: false positive
            end = min(pos + mx, size)
            if ftr:
                if t == "pdf":  # PDFs may have incremental updates: take the last %%EOF before the next header
                    j = _last(read, ftr, pos, pdf_headers.after(pos + len(hdr), end) or end)
                else:
                    j = footers[t].after(pos + len(hdr), end)
                if j is None:
                    continue
                stop = j + len(ftr) + extra
                if t == "zip" and j + 22 <= end:
                    stop = j + 22 + int.from_bytes(read(j + 20, 2), "little")
                end = min(stop, end)
            data = read(pos, end - pos)
            h = hashlib.sha256(data).hexdigest()
            if h in seen:
                continue
            seen.add(h)
            yield {"offset": pos, "sector": pos // 512, "type": t, "size": len(data), "sha256": h,
                   "valid": disk.validate_bytes(f"x.{t}", data), "data": data}
        off += chunk
        if progress:
            progress(min(1.0, off / size))


def _output_limit(size, out):
    """Bytes of results: headers that share one footer give overlapping files without end, and could fill any disk."""
    return max(4 * size + (256 << 20), shutil.disk_usage(out).free // 2)


def carve_to_dir(src_path, out_dir, limits=None, **kw):
    out = safety.check_output_dir(out_dir, src_path)
    out.mkdir(parents=True, exist_ok=True)
    img = disk.open_image(src_path)
    results, room = [], _output_limit(img.get_size(), out)
    for i, hit in enumerate(carve(img.read, img.get_size(), **kw)):
        room -= hit["size"]
        if room < 0:
            if limits is not None:
                limits.append(f"결과가 이미지 크기의 네 배와 남은 공간의 절반을 모두 넘어 {hit['offset']:,}바이트 위치에서 멈췄습니다 / stopped at byte {hit['offset']:,}: the "
                              "results are more than four times the size of the image and more than half of the free space")
            break
        dst = safety.safe_join(out, f"{i:05d}_{hit['offset']:#x}.{hit['type']}")
        safety.write_result(dst, hit.pop("data"), src_path)
        hit["out"] = str(dst)
        results.append(hit)
    return results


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
    return {"start": start, "sectors": blocks * bsz // 512, "group": group}


CANDIDATES = 1000


def scan_partitions(read, size, step=512, limits=None):
    """Lost-partition search: find FAT/NTFS/ext boot structures on sector boundaries (TestDisk-style idea)."""
    found = []
    # shortcut: reads every sector (fine to a few GB); for huge disks scan cylinder/MiB boundaries first
    for lba in range(0, size // step):
        off = lba * step
        s = read(off, 512)
        if len(s) < 512:
            break
        cand = None
        if s[510:512] == b"\x55\xaa" and s[3:11] == b"NTFS    ":
            cand = {"fs": "NTFS", "sectors": int.from_bytes(s[40:48], "little") + 1}
        elif s[510:512] == b"\x55\xaa" and (s[54:59] == b"FAT16" or s[54:59] == b"FAT12" or s[82:87] == b"FAT32"):
            bps = int.from_bytes(s[11:13], "little")
            tot = int.from_bytes(s[19:21], "little") or int.from_bytes(s[32:36], "little")
            if bps in (512, 1024, 2048, 4096) and tot:
                fsname = "FAT32" if s[82:87] == b"FAT32" else s[54:59].decode()
                cand = {"fs": fsname, "sectors": tot, "hidden": int.from_bytes(s[28:32], "little"),
                        "label": s[43:54].decode(errors="replace").strip() if fsname != "FAT32" else
                        s[71:82].decode(errors="replace").strip()}
        else:
            sb = _ext_superblock(read(off + 1024, 512), off) if lba % 2 == 0 and off + 1536 <= size else None
            if sb and sb["start"] >= 0 and not any(c["offset"] == sb["start"] for c in found):
                cand = {"fs": "ext2/3/4", "sectors": sb["sectors"], "start_lba": sb["start"] // step, "offset": sb["start"]}
                if sb["group"]:
                    cand["evidence"] = [f"백업 슈퍼블록(블록 그룹 {sb['group']}, LBA {(off + 1024) // step})에서 시작 위치를 계산 / start computed from a backup superblock"]
        if cand:
            cand = {"start_lba": lba, "offset": off, **cand}
            # Evidence: boot sector's hidden-sectors field agreeing with its position is strong confirmation
            cand["evidence"] = cand.get("evidence") or \
                (["부트 섹터 시그니처 55AA"] if cand["fs"] != "ext2/3/4" else ["ext 슈퍼블록 매직 0xEF53과 구조 일치"])
            if cand.get("hidden") == lba:
                cand["evidence"].append(f"hidden sectors 필드({lba})가 실제 위치와 일치")
            cand["confidence"] = "high" if len(cand["evidence"]) > 1 else "medium"
            if len(found) >= CANDIDATES:  # each one is opened afterwards
                if limits is not None:
                    limits.append(f"파티션 후보가 {CANDIDATES:,}개를 넘어 LBA {lba:,}에서 멈췄습니다 / stopped at LBA {lba:,} after {CANDIDATES:,} candidates")
                break
            found.append(cand)
    return found
