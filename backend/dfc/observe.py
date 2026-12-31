"""What the lessons of the academy show, read from the lab samples and kept in content/academy/observed.json.

The bytes are read here with struct, not through the engines: tests/test_academy.py compares the two. Nobody types a value into a
lesson; `python -m dfc academy check` builds the samples again and fails when one of them differs from the file."""
import hashlib
import json
import re
import struct
import tempfile
import zlib
from functools import lru_cache
from pathlib import Path

from . import config, labfactory
from .labfactory.pcaps import PCAPS

FILE = config.CONTENT_DIR / "academy" / "observed.json"
S = 512
# (id, ko, en, offset, size, kind): the names a lesson uses for the bytes of a structure
MBR_ENTRY = [("status", "상태", "Status", 0, 1, "hex"), ("chs1", "CHS 시작 (LBA를 쓰면 보지 않음)", "CHS first (not used with LBA)", 1, 3, "hex"),
             ("type", "파티션 유형", "Partition type", 4, 1, "hex"), ("chs2", "CHS 끝 (LBA를 쓰면 보지 않음)", "CHS last (not used with LBA)", 5, 3, "hex"),
             ("lba", "시작 LBA", "Start LBA", 8, 4, "<I"), ("count", "섹터 수", "Sector count", 12, 4, "<I")]
GPT_HEADER = [("sig", "시그니처", "Signature", 0, 8, "ascii"), ("rev", "판", "Revision", 8, 4, "hex"), ("hsize", "헤더 크기", "Header size", 12, 4, "<I"),
              ("hcrc", "헤더 CRC32", "Header CRC32", 16, 4, "hex"), ("here", "이 헤더의 LBA", "This header's LBA", 24, 8, "<Q"),
              ("other", "반대쪽 헤더의 LBA", "The other header's LBA", 32, 8, "<Q"), ("first", "쓸 수 있는 첫 LBA", "First usable LBA", 40, 8, "<Q"),
              ("last", "쓸 수 있는 끝 LBA", "Last usable LBA", 48, 8, "<Q"), ("guid", "디스크 GUID", "Disk GUID", 56, 16, "hex"),
              ("entries", "항목 배열의 LBA", "Entry array LBA", 72, 8, "<Q"), ("n", "항목 수", "Entry count", 80, 4, "<I"),
              ("esize", "항목 하나의 크기", "Entry size", 84, 4, "<I"), ("ecrc", "항목 배열 CRC32", "Entry array CRC32", 88, 4, "hex")]
GPT_ENTRY = [("ptype", "파티션 유형 GUID", "Partition type GUID", 0, 16, "hex"), ("pguid", "파티션 GUID", "Partition GUID", 16, 16, "hex"),
             ("lba", "시작 LBA", "Start LBA", 32, 8, "<Q"), ("end", "끝 LBA (이 섹터까지 포함)", "Last LBA (inclusive)", 40, 8, "<Q"),
             ("attr", "속성", "Attributes", 48, 8, "hex"), ("name", "이름 (UTF-16)", "Name (UTF-16)", 56, 24, "utf16")]
FAT_BOOT = [("jump", "점프 명령", "Jump", 0, 3, "hex"), ("oem", "만든 프로그램 이름", "OEM name", 3, 8, "ascii"), ("bps", "섹터당 바이트", "Bytes per sector", 11, 2, "<H"),
            ("spc", "클러스터당 섹터", "Sectors per cluster", 13, 1, "B"), ("res", "예약 섹터", "Reserved sectors", 14, 2, "<H"), ("fats", "FAT 개수", "FAT count", 16, 1, "B"),
            ("hidden", "앞에 있는 섹터 수 (hidden sectors)", "Hidden sectors", 28, 4, "<I"), ("fs", "파일시스템 이름", "File system name", 54, 8, "ascii")]
DIRENT = [("mark", "이름 첫 바이트", "First byte of the name", 0, 1, "hex"), ("name", "이름의 나머지", "Rest of the name", 1, 7, "ascii"), ("ext", "확장자", "Extension", 8, 3, "ascii"),
          ("attr", "속성", "Attributes", 11, 1, "hex"), ("made", "만든 시각과 날짜", "Created", 13, 5, "made"), ("read", "접근 날짜", "Accessed (date)", 18, 2, "date"),
          ("changed", "수정 시각과 날짜", "Modified", 22, 4, "stamp"), ("first", "시작 클러스터", "First cluster", 26, 2, "<H"), ("size", "파일 크기", "File size", 28, 4, "<I")]


def _date(d):
    return f"{1980 + (d >> 9)}-{d >> 5 & 15:02}-{d & 31:02}"


def _time(t):
    return f"{t >> 11:02}:{t >> 5 & 63:02}:{(t & 31) * 2:02}"


def _value(raw, kind):
    if kind == "hex":
        return raw.hex(" ").upper()
    if kind == "ascii":
        return raw.decode("latin-1").rstrip("\0 ")
    if kind == "utf16":
        return raw.decode("utf-16-le").split("\0")[0]
    if kind == "date":
        return _date(*struct.unpack("<H", raw))
    if kind in ("stamp", "made"):  # "made" has the byte with hundredths of a second in front
        t, d = struct.unpack("<HH", raw[-4:])
        return f"{_date(d)} {_time(t)}"
    return struct.unpack(kind, raw)[0]


def _piece(img, off, size, fields=(), base=None):
    """A stretch of bytes with the names of its fields; offsets count from the start of the image."""
    base = off if base is None else base
    return {"offset": off, "hex": img[off:off + size].hex(),
            "fields": [{"id": i, "name": {"ko": ko, "en": en}, "offset": base + o, "size": n, "value": _value(img[base + o:base + o + n], k)}
                       for i, ko, en, o, n, k in fields]}


def _val(piece, field):
    return {f["id"]: f["value"] for f in piece["fields"]}[field]


def _fat(img, part):
    """Where the areas of a FAT16 volume start, from its boot sector."""
    bps, spc, res, fats, roots = struct.unpack_from("<HBHBH", img, part + 11)
    fat_secs = struct.unpack_from("<H", img, part + 22)[0]
    root = part // bps + res + fats * fat_secs
    return {"bps": bps, "spc": spc, "root_lba": root, "data_lba": root + roots * 32 // bps}


def _entry(img, start, count, name):
    for off in range(start, start + 32 * count, 32):
        if img[off + 1:off + 11] == name:
            return _piece(img, off, 32, DIRENT)
    raise LookupError(name)


def _frames(pcap):
    """The packets of a capture (Ethernet, IPv4), with what an HTTP message says in its first lines."""
    out, pos = [], 24
    while pos < len(pcap):
        sec, usec, n, _ = struct.unpack_from("<IIII", pcap, pos)
        f = pcap[pos + 16:pos + 16 + n]
        pos += 16 + n
        ip = f[14:]
        head = (ip[0] & 15) * 4
        row = {"n": len(out) + 1, "ts": round(sec + usec / 1e6, 2), "src": ".".join(map(str, ip[12:16])), "dst": ".".join(map(str, ip[16:20])), "proto": {6: "TCP", 17: "UDP"}[ip[9]]}
        data = ip[head + (ip[head + 12] >> 4) * 4:struct.unpack_from("!H", ip, 2)[0]] if ip[9] == 6 else b""
        if ip[9] == 17 and ip[head + 2:head + 4] == b"\0\x35":  # a question to a name server
            q, name = ip[head + 20:], []
            while q[0]:
                name.append(q[1:1 + q[0]].decode())
                q = q[1 + q[0]:]
            row["query"] = "DNS " + ".".join(name)
        if data:
            lines, _, body = data.partition(b"\r\n\r\n")
            first, *rest = lines.decode("latin-1").split("\r\n")
            headers = dict(x.split(": ", 1) for x in rest)
            row.update(http="response" if first.startswith("HTTP/") else "request", line=first, host=headers.get("Host"), agent=headers.get("User-Agent", ""), body=len(body), body_at=pos - len(body), body_hex=body[:16].hex(" ").upper())
        out.append(row)
    return out


def _sha(b):
    return hashlib.sha256(b).hexdigest()


def _copies(data, names, where):
    """Copies of one file: one with a single bit changed, one the same, one without its last byte."""
    at, bit = where
    flipped = bytearray(data)
    flipped[at] ^= 1 << bit
    row = at // 16 * 16
    sets = {"flip": bytes(flipped), "same": data, "cut": data[:-1]}
    return {"sha256": _sha(data), "size": len(data), "at": at, "row": row, "before": f"{data[at]:02X}", "after": f"{flipped[at]:02X}",
            "before_bits": f"{data[at]:08b}", "after_bits": f"{flipped[at]:08b}",
            "copies": [{"id": k, "name": names[k], "size": len(v), "sha256": _sha(v), "hex": v[row:row + 32].hex(), "changed": [at] if k == "flip" else []} for k, v in sets.items()]}


def observe():
    """Build the samples in a folder of their own and read them. Nothing of the user's data folder is touched."""
    from . import carve, disk, observe_more
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as td:
        img = {}
        for lab in ("lab-insider-usb", "lab-fat-basic", "lab-fat32-lfn", "lab-fat-partition"):
            path, _ = labfactory.build(labfactory.load_recipe(lab), td)
            img[lab] = path.read_bytes()
        PCAPS["insider-leak"](Path(td) / "leak.pcap")
        pcap = (Path(td) / "leak.pcap").read_bytes()
        frames = _frames(pcap)
        more = observe_more.observe(td, frames, pcap)
        lost = img["lab-fat-partition"]
        found = carve.scan_partitions(lambda o, n: lost[o:o + n], len(lost))
        opened = disk.open_image(Path(td) / "lab-fat-partition.img")
        for c in found:  # as the partition screen does: through a patch in memory, the image stays as it is
            c["entries"] = len(disk.list_files(disk.PatchedImg(opened, {0: disk.mbr_with_partition(opened, c["start_lba"], c["sectors"])}), c["offset"]))
        del opened

    usb, basic, gpt = img["lab-insider-usb"], img["lab-fat-basic"], img["lab-fat32-lfn"]
    part = 2048 * S
    f_usb, f_basic = _fat(usb, part), _fat(basic, part)
    work = f_usb["data_lba"] * S  # the first folder that was made has the first cluster (2)
    folder = _entry(usb, f_usb["root_lba"] * S, 16, b"ORK       ")
    assert _val(folder, "first") == 2, "the folder WORK is not where the lesson looks"
    weekly = _entry(usb, work, 8, b"EEKLY  TXT")
    text = lambda image, f, e: (lambda o, n: image[o:o + n])((f["data_lba"] + (_val(e, "first") - 2) * f["spc"]) * S, _val(e, "size"))
    budget = _entry(basic, f_basic["data_lba"] * S, 8, b"UDGET  TXT")

    mbr, protective = (_piece(i, 446, 16, MBR_ENTRY) for i in (basic, gpt))
    header, entry = _piece(gpt, S, 96, GPT_HEADER), _piece(gpt, 2 * S, 80, GPT_ENTRY)
    end = _val(header, "other") * S
    backup = _piece(gpt, end, 96, GPT_HEADER)

    def crc_ok(h):
        at, n = h["offset"], _val(h, "hsize")
        raw = gpt[at:at + n]
        table = gpt[_val(h, "entries") * S:][:_val(h, "n") * _val(h, "esize")]
        return zlib.crc32(raw[:16] + bytes(4) + raw[20:]) == struct.unpack_from("<I", raw, 16)[0] and zlib.crc32(table) == struct.unpack_from("<I", raw, 88)[0]

    return {
        "leak": {"total": len(frames), "http": [f for f in frames if "http" in f]},
        "u01": {"usb": _entry(usb, work, 8, b"ESIGN  PDF"), "basic": _entry(basic, f_basic["root_lba"] * S, 16, b"HOTO1  JPG")},
        "u02": {"weekly": _copies(text(usb, f_usb, weekly), {"flip": "WEEKLY-1.TXT", "same": "WEEKLY-2.TXT", "cut": "WEEKLY-3.TXT"}, (100, 0)),
                "budget": _copies(text(basic, f_basic, budget), {"flip": "BUDGET-C.TXT", "same": "BUDGET-A.TXT", "cut": "BUDGET-B.TXT"}, (2222, 3))},
        "u03": {"size": len(usb), "sectors": len(usb) // S, "boot": _piece(usb, part, 64, FAT_BOOT), "part_lba": 2048, "part_offset": part,
                "work_lba": f_usb["data_lba"], "work_offset": work, "work_before": work - S, "work": _piece(usb, work, 128),
                "gpt_boot": _piece(gpt, part, 64, FAT_BOOT[:-1]), "gpt_fat_lba": 2048 + _val(_piece(gpt, part, 64, FAT_BOOT), "res"),
                "gpt_fat_offset": (2048 + _val(_piece(gpt, part, 64, FAT_BOOT), "res")) * S,
                "spots": [{"lba": n, "offset": n * S, "hex": usb[n * S:n * S + 32].hex()} for n in (0, 1, 2047, 2048, f_usb["root_lba"], f_usb["data_lba"])]},
        "u04": {"mbr": mbr, "mbr_boot": _piece(basic, _val(mbr, "lba") * S, 64, FAT_BOOT), "protective": protective, "header": header, "entry": entry, "backup": backup,
                "size": len(gpt), "last_lba": len(gpt) // S - 1, "backup_offset": end, "crc_primary": crc_ok(header), "crc_backup": crc_ok(backup),
                "start": _val(entry, "lba"), "start_offset": _val(entry, "lba") * S, "end": _val(entry, "end"), "end_offset": _val(entry, "end") * S,
                "end_swapped": int.from_bytes(gpt[2 * S + 40:2 * S + 48], "big"),
                "wiped": _piece(lost, 446, 16, MBR_ENTRY), "found": [{k: c[k] for k in ("fs", "start_lba", "offset", "sectors", "entries")} for c in found],
                "found_boot": _piece(lost, found[0]["offset"], 64, FAT_BOOT)},
        **more,
    }


@lru_cache(maxsize=1)
def load():
    return json.loads(FILE.read_text(encoding="utf-8"))


def value(path):
    """What a lesson names: "u04.start", "leak.http.2.n", or a field of a stretch of bytes ("u01.usb.size")."""
    x = load()
    for k in path.split("."):
        if isinstance(x, list):
            x = x[int(k)]
        elif k in x:
            x = x[k]
        else:
            x = _val(x, k)
    return x


def fill(x):
    """A piece of content with every {{name}} replaced by the observed value; {{name|n}} writes a number as 1,048,576."""
    if isinstance(x, dict):
        return {k: fill(v) for k, v in x.items()}
    if isinstance(x, list):
        return [fill(v) for v in x]
    return re.sub(r"\{\{([\w.]+)(\|n)?\}\}", lambda m: f"{value(m[1]):,}" if m[2] else str(value(m[1])), x) if isinstance(x, str) else x


def differences(a, b, at=""):
    """Every place where two readings differ, as a path."""
    if isinstance(a, dict) and isinstance(b, dict):
        return [x for k in sorted({*a, *b}) for x in differences(a.get(k), b.get(k), f"{at}.{k}")]
    if isinstance(a, list) and isinstance(b, list) and len(a) == len(b):
        return [x for i, (p, q) in enumerate(zip(a, b)) for x in differences(p, q, f"{at}[{i}]")]
    return [] if a == b else [f"{at.lstrip('.')}: {a!r} != {b!r}"]


def build():
    FILE.write_text(json.dumps(observe(), ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    load.cache_clear()
    return FILE


def _any_mtools(x):
    """mtools writes its own version into the boot sector it makes ("MTOO4032"). Those four digits differ between systems; nothing else may."""
    return json.loads(re.sub(r"4d544f4f(3[0-9]){4}", "4d544f4f" + "30" * 4, re.sub(r"MTOO\d{4}", "MTOO0000", json.dumps(x))))


def check():
    return differences(_any_mtools(load()), _any_mtools(observe()))
