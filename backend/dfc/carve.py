"""Header/footer signature carving over a raw byte source, with dedupe and structural validation."""
import hashlib

from . import disk, safety

# type: (header, footer, extra bytes after footer, max size)
SIGNATURES = {
    "jpg": (b"\xff\xd8\xff", b"\xff\xd9", 0, 20 << 20),
    "png": (b"\x89PNG\r\n\x1a\n", b"IEND\xaeB`\x82", 0, 20 << 20),
    "gif": (b"GIF89a", b"\x00\x3b", 0, 10 << 20),
    "pdf": (b"%PDF-", b"%%EOF", 1, 50 << 20),
    "zip": (b"PK\x03\x04", b"PK\x05\x06", 18, 50 << 20),
}


def carve(read, size, types=None, custom=None, chunk=8 << 20, progress=None, should_stop=None, start=0):
    """Yield carved hits. `read(off, n)` reads the source. custom: [{name, header_hex, footer_hex, max}]."""
    sigs = {t: SIGNATURES[t] for t in (types or SIGNATURES)}
    for c in custom or []:
        sigs[c["name"]] = (bytes.fromhex(c["header_hex"]), bytes.fromhex(c.get("footer_hex", "")), 0,
                           int(c.get("max", 10 << 20)))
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
            hdr, ftr, extra, mx = sigs[t]
            if t == "jpg" and read(pos + 3, 1) not in (b"\xe0", b"\xe1", b"\xdb", b"\xee", b"\xc0", b"\xc4", b"\xfe"):
                continue  # FFD8FF followed by an unlikely marker: false positive
            data = read(pos, min(mx, size - pos))
            if ftr:
                j = data.find(ftr, len(hdr))
                if t == "pdf":  # PDFs may have incremental updates: take the last %%EOF before the next header
                    nxt = data.find(hdr, len(hdr))
                    window = data[:nxt] if nxt != -1 else data
                    j = window.rfind(ftr)
                if j == -1:
                    continue
                end = j + len(ftr) + extra
                if t == "zip" and j + 22 <= len(data):
                    end = j + 22 + int.from_bytes(data[j + 20:j + 22], "little")
                data = data[:end]
            h = hashlib.sha256(data).hexdigest()
            if h in seen:
                continue
            seen.add(h)
            yield {"offset": pos, "sector": pos // 512, "type": t, "size": len(data), "sha256": h,
                   "valid": disk.validate_bytes(f"x.{t}", data), "data": data}
        off += chunk
        if progress:
            progress(min(1.0, off / size))


def carve_to_dir(src_path, out_dir, **kw):
    out = safety.check_output_dir(out_dir, src_path)
    out.mkdir(parents=True, exist_ok=True)
    img = disk.open_image(src_path)
    results = []
    for i, hit in enumerate(carve(img.read, img.get_size(), **kw)):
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


def scan_partitions(read, size, step=512):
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
            found.append(cand)
    return found
