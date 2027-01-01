"""What units 05 to 15 show, read from the samples: file systems, recovered files and the traces of Windows, Linux, browsers and the network.
observe.py calls this and keeps the result. File systems and records are read here with struct; the engines are asked only for what a lesson
says about them (grades, carving, imaging)."""
import datetime as dt
import hashlib
import io
import re
import sqlite3
import struct
import tempfile
import zipfile
from pathlib import Path

from . import carve, disk, imaging, labfactory
from .observe import DIRENT, FAT_BOOT, S, _fat, _piece, _sha, _val

PART = 2048 * S
NTFS_EPOCH = 11644473600
utc = lambda t: dt.datetime.fromtimestamp(t, dt.timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
filetime = lambda n: utc(n / 1e7 - NTFS_EPOCH)


def _build(recipe, td, steps=None, name=None):
    """The image of a recipe, or of its first `steps` operations: the same seed gives the same bytes up to there."""
    r = labfactory.load_recipe(recipe)
    if steps:
        r = {**r, "id": name, "ops": r["ops"][:steps]}
    path, m = labfactory.build(r, td)
    return path, path.read_bytes(), m


def _hexed(img, off, n, fields=(), changed=None):
    p = _piece(img, off, n, fields)
    if changed is not None:
        p["changed"] = [off + i for i in range(n) if img[off + i] != changed[off + i]]
    return p


# ---------------- FAT ----------------
def _cluster(f, n):
    """Byte position of a cluster: number 2 is the first one of the data area."""
    return (f["data_lba"] + (n - 2) * f["spc"]) * S


def _fat16(img, first, count):
    """Entries of the first FAT."""
    res = struct.unpack_from("<H", img, PART + 14)[0]
    at = PART + res * S + first * 2
    return at, struct.unpack_from(f"<{count}H", img, at)


def _fat_piece(img, first, count, changed=None):
    at, vals = _fat16(img, first, count)
    p = _hexed(img, at, count * 2, changed=changed)
    p["fields"] = [{"id": f"c{first + i}", "name": {"ko": f"{first + i}번", "en": f"no. {first + i}"}, "offset": at + 2 * i, "size": 2,
                    "value": f"{v:04X}"} for i, v in enumerate(vals)]
    return p


def _slots(img, start, count):
    """Directory slots of 32 bytes: short names and the pieces of long ones, as they lie on the disk."""
    out = []
    for i in range(count):
        e = img[start + 32 * i:start + 32 * i + 32]
        if not any(e):
            break
        row = {"n": i + 1, "offset": start + 32 * i, "first": f"{e[0]:02X}", "attr": f"{e[11]:02X}"}
        if e[11] == 0x0F:
            row.update(kind={"ko": "긴 이름의 조각", "en": "piece of a long name"}, text=(e[1:11] + e[14:26] + e[28:32]).decode("utf-16-le", "replace").split("\0")[0].rstrip("\uffff"))
        else:
            row.update(kind={"ko": "볼륨 이름", "en": "volume label"} if e[11] & 8 else {"ko": "폴더", "en": "folder"} if e[11] & 16 else {"ko": "짧은 이름과 정보", "en": "short name and metadata"}, text=("_" if e[0] == 0xE5 else chr(e[0])) + e[1:8].decode("latin-1").rstrip() + ("." + e[8:11].decode("latin-1").rstrip()).rstrip("."))
        out.append(row)
    return out


def three_parts(td):  # 05
    _, img, _ = _build("lab-fat-basic", td)
    f = _fat(img, PART)
    docs = _cluster(f, 2)  # DOCS was the first folder
    slots = {e["text"]: e["offset"] for e in _slots(img, docs, 8)}
    report, budget = (_piece(img, slots[n], 32, DIRENT) for n in ("REPORT.PDF", "_UDGET.TXT"))
    first, size = _val(report, "first"), _val(report, "size")
    room = f["spc"] * S
    n = -(-size // room)
    end = _cluster(f, first) + size
    cells = []
    _, fat = _fat16(img, 2, 48)
    for i, v in enumerate(fat):
        at = _cluster(f, i + 2)
        cells.append({"n": i + 2, "s": "used" if v else "left" if any(img[at:at + room]) else "empty"})
    b = _val(budget, "first")
    logo = _piece(img, next(x for x in _slots(img, f["root_lba"] * S, 8) if x["text"] == "LOGO.PNG")["offset"], 32, DIRENT)
    return {"report": report, "budget": budget, "fat": _fat_piece(img, 2, 8), "first": first, "lba": f["data_lba"] + (first - 2) * f["spc"], "at": _cluster(f, first), "data": _hexed(img, _cluster(f, first), 48),
            "clusters": n, "last": first + n - 1, "room": room, "held": n * room, "slack": n * room - size, "end": _hexed(img, end // 16 * 16 - 16, 48), "end_at": end, "end_row": end // 16 * 16 - 16,
            "data_lba": f["data_lba"], "spc": f["spc"], "cells": cells, "before": f["data_lba"] + (first - 3) * f["spc"],
            "gone": {"first": b, "lba": f["data_lba"] + (b - 2) * f["spc"], "at": _cluster(f, b), "without_two": f["data_lba"] + b * f["spc"], "data": _hexed(img, _cluster(f, b), 32), "fat": f"{_fat16(img, b, 1)[1][0]:04X}"},
            "logo": {"entry": logo, "first": _val(logo, "first"), "lba": f["data_lba"] + (_val(logo, "first") - 2) * f["spc"], "at": _cluster(f, _val(logo, "first")),
                     "without_two": f["data_lba"] + _val(logo, "first") * f["spc"], "without_times": f["data_lba"] + _val(logo, "first") - 2}}


def fat_deletion(td):  # 06
    ops = labfactory.load_recipe("lab-fat-basic")["ops"]
    k = next(i for i, o in enumerate(ops) if o["op"] == "delete" and o["path"] == "PHOTO1.JPG")
    _, was, _ = _build("lab-fat-basic", td, k, "before-delete")
    _, now, _ = _build("lab-fat-basic", td, k + 1, "after-delete")
    f = _fat(was, PART)
    at = next(x for x in _slots(was, f["root_lba"] * S, 8) if x["text"] == "PHOTO1.JPG")["offset"]
    e = _piece(was, at, 32, DIRENT)
    first, size = _val(e, "first"), _val(e, "size")
    n = -(-size // (f["spc"] * S))
    pos = _cluster(f, first)
    # the same FAT32 image: a long name that survived, and one whose slots were used again
    _, big, _ = _build("lab-fat32-lfn", td)
    bps, spc, res, fats = struct.unpack_from("<HBHB", big, PART + 11)
    fat_secs, root = struct.unpack_from("<I", big, PART + 36)[0], struct.unpack_from("<I", big, PART + 44)[0]
    where = lambda c: PART + (res + fats * fat_secs + (c - 2) * spc) * bps
    roots = _slots(big, where(root), 16)
    dcim = next(x for x in roots if x["text"] == "DCIM")
    c = struct.unpack_from("<H", big, dcim["offset"] + 26)[0]
    pics = _slots(big, where(c), 16)
    tax = next(x for x in roots if x["text"].startswith("_AXRET"))
    te = _piece(big, tax["offset"], 32, DIRENT)
    deleted = {d["name"]: d for d in disk.deleted_with_recoverability(disk.open_image(Path(td) / "lab-fat32-lfn.img"), PART)}
    long_ = lambda word, table: [x["n"] for x in table if word in x["text"].lower()]  # noqa: E731
    slots = {"photo": f"{long_(' 2024.jpg', pics)[0]}~{long_('_amily', pics)[0]}", "tax": tax["n"], "memo": f"{long_('new memo', roots)[0]}~{long_('newmem', roots)[0]}"}
    return {"slots": slots, "was": e, "now": _hexed(now, at, 32, DIRENT, changed=was), "fat_was": _fat_piece(was, first, 8), "fat_now": _fat_piece(now, first, 8, changed=was),
            "first": first, "last": first + n - 1, "clusters": n, "same": was[pos:pos + size] == now[pos:pos + size], "data": _hexed(now, pos, 32), "size": size,
            "changed": sum(a != b for a, b in zip(was, now)), "pics": pics, "roots": roots, "tax": te, "names": sorted(deleted), "grades": sorted({d["grade"] for d in deleted.values()})}


# ---------------- NTFS ----------------
REC = [("sig", "시그니처", "Signature", 0, 4, "ascii"), ("seq", "순서 번호", "Sequence number", 16, 2, "<H"), ("attrs", "첫 속성의 자리", "First attribute at", 20, 2, "<H"),
       ("flags", "상태 (1이면 사용 중)", "Flags (1 = in use)", 22, 2, "<H"), ("used", "쓴 크기", "Used size", 24, 4, "<I"), ("no", "레코드 번호", "Record number", 44, 4, "<I")]


class _Ntfs:
    def __init__(self, img):
        self.img = img
        self.cs = struct.unpack_from("<H", img, PART + 11)[0] * img[PART + 13]
        self.mft = struct.unpack_from("<Q", img, PART + 48)[0]
        self.runs = self.data(self.raw(0, self.mft * self.cs))["runs"]

    def raw(self, n, at=None):
        """A record with the last two bytes of its sectors put back (update sequence)."""
        at = PART + (at if at is not None else self.at(n))
        r = bytearray(self.img[at:at + 1024])
        ofs, cnt = struct.unpack_from("<HH", r, 4)
        for i in range(1, cnt):
            r[i * 512 - 2:i * 512] = r[ofs + 2 * i:ofs + 2 * i + 2]
        return bytes(r)

    def at(self, n):
        pos = n * 1024
        for lcn, count in self.runs:
            if pos < count * self.cs:
                return lcn * self.cs + pos
            pos -= count * self.cs

    @staticmethod
    def attrs(r):
        off = struct.unpack_from("<H", r, 20)[0]
        while off + 8 <= len(r):
            typ, n = struct.unpack_from("<II", r, off)
            if typ == 0xFFFFFFFF:
                return
            yield typ, off, n
            off += n

    def attr(self, r, typ):
        return next((o, n) for t, o, n in self.attrs(r) if t == typ)

    def data(self, r):
        """Where the content of a file is: inside its record, or in runs of clusters."""
        o, n = self.attr(r, 0x80)
        if not r[o + 8]:
            size, start = struct.unpack_from("<IH", r, o + 16)
            return {"off": o, "len": n, "inside": True, "size": size, "start": o + start, "runs": []}
        p, runs, lcn = o + struct.unpack_from("<H", r, o + 32)[0], [], 0
        first = p
        while r[p]:
            a, b = r[p] & 15, r[p] >> 4
            count = int.from_bytes(r[p + 1:p + 1 + a], "little")
            lcn += int.from_bytes(r[p + 1 + a:p + 1 + a + b], "little", signed=True)
            runs.append((lcn, count))
            p += 1 + a + b
        return {"off": o, "len": n, "inside": False, "size": struct.unpack_from("<Q", r, o + 48)[0], "runs": runs, "run_at": first, "run_len": p - first}

    def name(self, r):
        o, _ = self.attr(r, 0x30)
        v = o + struct.unpack_from("<H", r, o + 20)[0]
        return r[v + 66:v + 66 + 2 * r[v + 64]].decode("utf-16-le")

    def times(self, r, typ, skip):
        o, _ = self.attr(r, typ)
        return struct.unpack_from("<4Q", r, o + struct.unpack_from("<H", r, o + 20)[0] + skip)


def _run_piece(img, nt, n):
    """The $DATA attribute of a file outside its record, up to the end of its first run."""
    r = nt.raw(n)
    d = nt.data(r)
    at, (lcn, count) = PART + nt.at(n), d["runs"][0]
    head = r[d["run_at"]]
    a, b = head & 15, head >> 4
    p = _piece(img, at + d["off"], (d["run_at"] - d["off"] + d["run_len"] + 15) // 16 * 16)
    put = lambda i, ko, en, o, s, v: {"id": i, "name": {"ko": ko, "en": en}, "offset": at + o, "size": s, "value": v}
    p["fields"] = [put("type", "속성 종류 (80 = $DATA)", "Attribute type (80 = $DATA)", d["off"], 4, "80"), put("out", "바깥 표시 (1 = 레코드 밖)", "Non-resident flag (1 = outside)", d["off"] + 8, 1, 1),
                   put("size", "파일 크기", "File size", d["off"] + 48, 8, d["size"]), put("head", "런 머리", "Run header", d["run_at"], 1, f"{head:02X}"),
                   put("count", "클러스터 수", "Cluster count", d["run_at"] + 1, a, count), put("lcn", "시작 클러스터 (LCN)", "Start cluster (LCN)", d["run_at"] + 1 + a, b, lcn)]
    return {"piece": p, "lcn": lcn, "count": count, "size": d["size"], "at": PART + lcn * nt.cs, "start": _hexed(img, PART + lcn * nt.cs, 32), "in_part": lcn * nt.cs, "room": count * nt.cs, "swapped": int.from_bytes(lcn.to_bytes(b, "little"), "big"), "lcn_bytes": lcn.to_bytes(b, "little").hex(" ").upper(), "lcn_hex": f"0x{lcn:04X}"}


def ntfs(td):  # 07
    _, img, m = _build("lab-ntfs-basic", td)
    nt = _Ntfs(img)
    row = {}
    for f in m["files"]:
        if f["deleted"]:
            r = nt.raw(f["inode"])
            row[f["name"]] = {"record": f["inode"], "flags": struct.unpack_from("<H", r, 22)[0], "now": nt.name(r)}
    r = nt.raw(row["NOTES.TXT"]["record"])
    d = nt.data(r)
    at = PART + nt.at(row["NOTES.TXT"]["record"])
    inside = _piece(img, at + d["off"], 64)
    inside["fields"] = [{"id": i, "name": {"ko": ko, "en": en}, "offset": at + d["off"] + o, "size": n, "value": v} for i, ko, en, o, n, v in
                        [("type", "속성 종류 (80 = $DATA)", "Attribute type (80 = $DATA)", 0, 4, "80"), ("out", "바깥 표시 (0 = 레코드 안)", "Non-resident flag (0 = inside)", 8, 1, 0), ("size", "내용의 크기", "Content size", 16, 4, d["size"]),
                         ("text", "내용의 첫 부분", "Start of the content", d["start"] - d["off"], 64 - (d["start"] - d["off"]), r[d["start"]:d["off"] + 64].decode("utf-8", "ignore"))]]
    lost = next(f for f in m["files"] if f["name"] == "BUDGET.PDF")
    seen = [x["name"] for x in disk.deleted_with_recoverability(disk.open_image(Path(td) / "lab-ntfs-basic.img"), PART)]
    c = next(f for f in m["files"] if f["name"] == "CONTRACT.PDF")
    where = {"HOLIDAY.JPG": {"ko": "레코드 밖의 클러스터에 남음", "en": "Left in clusters outside the record"}, "NOTES.TXT": {"ko": "레코드 안에 남음", "en": "Left inside the record"},
             "BUDGET.PDF": {"ko": "클러스터에 남음. 자리를 적은 레코드가 없음", "en": "Left in clusters; no record tells where"}}
    table = [{"name": n, "record": row[n]["record"], "now": row[n]["now"], "listed": {"ko": "있음", "en": "yes"} if n in seen else {"ko": "없음", "en": "no"}, "content": where[n]} for n in where]
    return {"head": _piece(img, at, 48, REC), "inside": inside, "holiday": _run_piece(img, nt, row["HOLIDAY.JPG"]["record"]), "contract": _run_piece(img, nt, c["inode"]), "cs": nt.cs, "files": {"photo": row["HOLIDAY.JPG"], "note": row["NOTES.TXT"], "lost": row["BUDGET.PDF"]}, "table": table, "listed": seen,
            "lost": {"at": lost["image_offset"], "start": _hexed(img, lost["image_offset"], 32), "whole": _sha(img[lost["image_offset"]:lost["image_offset"] + lost["size"]]) == lost["sha256"]},
            "record_at": at, "content_at": at + d["start"]}


# ---------------- ext4 ----------------
class _Ext4:
    def __init__(self, img):
        self.img = img
        sb = PART + 1024
        self.bs = 1024 << struct.unpack_from("<I", img, sb + 24)[0]
        self.per = struct.unpack_from("<I", img, sb + 40)[0]
        self.size = struct.unpack_from("<H", img, sb + 88)[0]
        self.first = struct.unpack_from("<I", img, sb + 20)[0]
        self.desc = max(32, struct.unpack_from("<H", img, sb + 254)[0]) if struct.unpack_from("<I", img, sb + 96)[0] & 0x80 else 32

    def at(self, ino):
        g, i = divmod(ino - 1, self.per)
        table = struct.unpack_from("<I", self.img, PART + (self.first + 1) * self.bs + g * self.desc + 8)[0]
        return PART + table * self.bs + i * self.size

    def extents(self, ino):
        a = self.at(ino) + 40
        magic, n, _, depth = struct.unpack_from("<HHHH", self.img, a)
        assert magic == 0xF30A and depth == 0
        return [(struct.unpack_from("<I", self.img, a + 12 + 12 * i + 8)[0], struct.unpack_from("<H", self.img, a + 12 + 12 * i + 4)[0]) for i in range(n)]

    def file(self, ino):
        """The content: every extent goes to its own place in the file; what lies between them was never written and reads as zeros."""
        a, size = self.at(ino), struct.unpack_from("<I", self.img, self.at(ino) + 4)[0]
        out = bytearray(-(-size // self.bs) * self.bs)
        for i, (start, n) in enumerate(self.extents(ino)):
            at = struct.unpack_from("<I", self.img, a + 52 + 12 * i)[0] * self.bs
            out[at:at + n * self.bs] = self.img[PART + start * self.bs:PART + (start + n) * self.bs]
        return bytes(out[:size])

    def find(self, path):
        ino, at = 2, None
        for part in path.strip("/").split("/"):
            for start, n in self.extents(ino):
                base, p = PART + start * self.bs, 0
                while p < n * self.bs:
                    i, rec, ln = struct.unpack_from("<IHB", self.img, base + p)
                    if i and self.img[base + p + 8:base + p + 8 + ln] == part.encode():
                        ino, at = i, base + p
                        break
                    p += rec
        return ino, at

    def inode_piece(self, ino, changed=None):
        a = self.at(ino)
        p = _hexed(self.img, a, 64)
        put = lambda i, ko, en, o, n, v: {"id": i, "name": {"ko": ko, "en": en}, "offset": a + o, "size": n, "value": v}
        u32 = lambda o: struct.unpack_from("<I", self.img, a + o)[0]
        u16 = lambda o: struct.unpack_from("<H", self.img, a + o)[0]
        p["fields"] = [put("mode", "종류와 권한", "Type and permissions", 0, 2, f"{u16(0):o}"), put("size", "파일 크기", "File size", 4, 4, u32(4)), put("dtime", "삭제 시각", "Deletion time", 20, 4, utc(u32(20)) if u32(20) else 0),
                       put("links", "이름의 수", "Number of names", 26, 2, u16(26)), put("magic", "extent 표시", "Extent mark", 40, 2, f"{u16(40):04X}"), put("count", "extent의 수", "Number of extents", 42, 2, u16(42)),
                       put("len", "블록 수", "Block count", 56, 2, u16(56)), put("block", "시작 블록", "Start block", 60, 4, u32(60))]
        return p


def ext4(td):  # 08
    _, img, m = _build("lab-ext4-basic", td)
    x = _Ext4(img)
    f = {i["name"]: i for i in m["files"]}
    ino, at = x.find("home/alice/todo.txt")
    n = img[at + 6]
    entry = _piece(img, at, 16 + n // 8 * 8)
    entry["fields"] = [{"id": i, "name": {"ko": ko, "en": en}, "offset": at + o, "size": s, "value": v} for i, ko, en, o, s, v in
                       [("ino", "inode 번호", "Inode number", 0, 4, ino), ("rec", "이 항목의 길이", "Length of this entry", 4, 2, struct.unpack_from("<H", img, at + 4)[0]), ("nlen", "이름의 길이", "Length of the name", 6, 1, n), ("name", "이름", "Name", 8, n, "todo.txt")]]
    block = x.extents(ino)[0][0]
    chart = x.find("home/alice/chart.png")[0]
    gone = {}
    for name in ("photo.jpg", "design.pdf"):
        o = f[name]["image_offset"]
        gone[name.split(".")[0]] = {"inode": f[name]["inode"], "at": o, "size": f[name]["size"], "start": _hexed(img, o, 32), "whole": _sha(img[o:o + f[name]["size"]]) == f[name]["sha256"], "piece": x.inode_piece(f[name]["inode"])}
    carved = {h["sha256"]: h["type"] for h in carve.carve(lambda o, n: img[o:o + n], len(img))}
    d = {i["name"]: i for i in disk.deleted_with_recoverability(disk.open_image(Path(td) / "lab-ext4-basic-v2.img"), PART)}
    return {"entry": entry, "ino": ino, "inode": x.inode_piece(ino), "block": block, "bs": x.bs, "at": PART + block * x.bs, "data": _hexed(img, PART + block * x.bs, 32), "gone": gone,
            "chart": {"ino": chart, "block": x.extents(chart)[0][0], "at": PART + x.extents(chart)[0][0] * x.bs}, "carved": sorted(n for n in ("photo.jpg", "design.pdf") if f[n]["sha256"] in carved),
            "grades": {k.split(".")[0]: v["grade"] for k, v in d.items()}, "deletion_time": {k: _val(v["piece"], "dtime") for k, v in gone.items()}}


# ---------------- recovered files ----------------
def overwriting(td):  # 09
    path, img, m = _build("lab-fat-overwrite", td)
    f = _fat(img, PART)
    _, fat = _fat16(img, 2, 72)
    root = {x["text"]: x["offset"] for x in _slots(img, f["root_lba"] * S, 12)}
    note = _piece(img, root["NEWNOTE.TXT"], 32, DIRENT)
    a, z = _val(note, "first"), _val(note, "first") - (-_val(note, "size") // (f["spc"] * S)) - 1
    opened = disk.open_image(path)
    engine = {d["name"]: d for d in disk.deleted_with_recoverability(opened, PART)}
    true = {x["name"][1:]: x["sha256"] for x in m["files"]}
    rows, owner = [], {}
    for name in ("_ECRET.PDF", "_RIP1.JPG", "_EMO.TXT"):
        e = _piece(img, root[name], 32, DIRENT)
        first, n = _val(e, "first"), -(-_val(e, "size") // (f["spc"] * S))
        reused = [c for c in range(first, first + n) if fat[c - 2]]
        d = engine[name]
        for c in range(first, first + n):
            owner[c] = name
        got = _sha(disk.sample_bytes(opened, PART, d["inode"]))
        rows.append({"id": d["grade"].lower(), "name": name, "size": _val(e, "size"), "first": first, "last": first + n - 1, "clusters": n, "reused": len(reused), "left": n - len(reused), "reused_less": len(reused) - 1, "less": n - 1, "sectors": d["blocks"], "reused_sectors": d["reallocated"],
                     "grade": d["grade"], "same": got == true[name[1:]], "result": {"ko": "원본과 같음", "en": "equal to the original"} if got == true[name[1:]] else {"ko": "원본과 다름", "en": "differs from the original"}})
    cells = [{"n": i + 2, "s": ("again" if i + 2 in owner else "used") if v else "left" if i + 2 in owner else "empty"} for i, v in enumerate(fat)]
    return {"note": note, "note_first": a, "note_last": z, "note_clusters": z - a + 1, "rows": rows, "by": {r["id"]: r for r in rows}, "cells": cells, "spc": f["spc"], "room": f["spc"] * S}


def _opens(b):
    """Whether a program would show the picture: the whole of it is decoded."""
    from PIL import Image
    try:
        with Image.open(io.BytesIO(b)) as i:
            i.load()
        return True
    except Exception:  # Pillow raises many kinds for damaged pictures
        return False


def fragments(td):  # 10
    path, img, m = _build("lab-fat-fragment", td)
    f = _fat(img, PART)
    room = f["spc"] * S
    true = {x["name"]: x for x in m["files"]}
    opened = disk.open_image(path)
    engine = {d["name"]: d for d in disk.deleted_with_recoverability(opened, PART)}
    carved = list(carve.carve(lambda o, n: img[o:o + n], len(img)))
    yes = lambda b: {"ko": "예", "en": "yes"} if b else {"ko": "아니요", "en": "no"}
    rows, owner, by = [], {}, {}
    for name, foot in (("FRAG.JPG", b"\xff\xd9"), ("WHOLE.PNG", b"IEND\xaeB`\x82"), ("PAPER.PDF", b"%%EOF\n")):
        t, d = true[name], engine["_" + name[1:]]
        got = disk.sample_bytes(opened, PART, d["inode"])
        hit = next((h for h in carved if h["offset"] == t["image_offset"]), None)
        c = t["clusters"]
        cut = next((i for i in range(1, len(c)) if c[i] != c[i - 1] + 1), len(c))
        parts = [[c[0], c[0]]]
        for n in c[1:]:
            if n == parts[-1][1] + 1:
                parts[-1][1] = n
            else:
                parts.append([n, n])
        for n in c:
            owner[n] = name
        cb = img[hit["offset"]:hit["offset"] + hit["size"]] if hit else b""
        r = {"name": "_" + name[1:], "first": c[0], "clusters": len(c), "cut": cut, "pieces": len(parts), "parts": ", ".join(f"{a}–{b}" if a != b else str(a) for a, b in parts), "cut_last": c[cut - 1], "next": c[cut] if cut < len(c) else None, "last": c[-1], "size": t["size"], "at": t["image_offset"], "offset": hit["offset"] if hit else None, "carved_size": hit["size"] if hit else None,
             "head": yes(got[:2] in (b"\xff\xd8", b"\x89P", b"%P")), "foot": yes(cb.endswith(foot) or foot in cb[-32:]), "opens": None if name.endswith("PDF") else yes(_opens(cb)), "opens_undeleted": None if name.endswith("PDF") else yes(_opens(got)),
             "same": _sha(cb) == t["sha256"], "same_undeleted": _sha(got) == t["sha256"], "carved_sha": _sha(cb), "undeleted_sha": _sha(got), "grade": d["grade"]}
        r["result"] = {"ko": "원본과 같음", "en": "equal"} if r["same"] else {"ko": "원본과 다름", "en": "different"}
        rows.append(r)
        by[name.split(".")[0].lower()] = r
    _, fat = _fat16(img, 2, 62)
    cells = [{"n": i + 2, "s": "used" if v else {"FRAG.JPG": "jpg", "WHOLE.PNG": "png", "PAPER.PDF": "pdf"}.get(owner.get(i + 2), "empty")} for i, v in enumerate(fat)]
    pic = b"".join(img[_cluster(f, n):_cluster(f, n) + room] for n in true["FRAG.JPG"]["clusters"])[:true["FRAG.JPG"]["size"]]
    assert _sha(pic) == true["FRAG.JPG"]["sha256"]
    spoiled = bytearray(pic)
    spoiled[20000] ^= 1  # in the picture data, far from every marker
    rows.append({"name": "FRAG-1BIT.JPG", "head": yes(spoiled[:2] == b"\xff\xd8"), "foot": yes(spoiled.endswith(b"\xff\xd9")), "opens": yes(_opens(bytes(spoiled))), "result": {"ko": "원본과 다름", "en": "different"}})
    for r in rows:
        r["opens"] = r["opens"] or {"ko": "확인 안 함", "en": "not checked"}
    j = by["frag"]
    return {"rows": rows, "by": by, "cells": cells, "room": room, "head": _hexed(img, j["at"], 32), "tail": _hexed(img, (j["offset"] + j["carved_size"]) // 16 * 16 - 16, 32), "break": _hexed(img, _cluster(f, j["cut_last"] + 1), 32), "break_at": _cluster(f, j["cut_last"] + 1), "carved": len(carved)}


def bad_sectors(td):  # 11
    path, img, m = _build("lab-fat-badsectors", td)
    out = Path(td) / "copy.dd"

    def reader():
        return imaging.SimulatedBadReader(path, m["bad_sectors"])
    r = reader()
    res = imaging.image(r, out, path)
    r.close()
    copy = out.read_bytes()
    bad = [{"lba": a, "count": n, "at": a * S, "bytes": n * S} for a, n in res["bad_sectors"]]
    used = max(x["image_offset"] + x["size"] for x in m["files"]) // S
    one = bad[2]
    return {"size": len(img), "copy_size": len(copy), "bad": bad, "places": len(bad), "sectors": sum(b["count"] for b in bad), "bytes": sum(b["bytes"] for b in bad), "status": res["status"], "same": _sha(copy) == _sha(img), "used_until": used, "map": [list(x) for x in _map(res, len(img))],
            "zeros": _hexed(copy, one["at"], 32), "one": one, "free": _hexed(copy, (one["lba"] + one["count"] + 64) * S, 32), "free_lba": one["lba"] + one["count"] + 64, "second": bad[1], "sum": " + ".join(str(b["count"]) for b in bad), "no_first": sum(b["count"] for b in bad[1:])}


def _map(res, size):
    """Read and unread stretches one after the other."""
    pos = 0
    for a, n in res["bad_sectors"]:
        yield pos, a * S, "+"
        yield a * S, (a + n) * S, "B"
        pos = (a + n) * S
    yield pos, size, "+"


# ---------------- traces ----------------
def _sql(data, query):
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as td:
        p = Path(td) / "db"
        p.write_bytes(data)
        c = sqlite3.connect(p)
        try:
            return c.execute(query).fetchall()
        finally:
            c.close()


def _exif(b):
    from PIL import Image
    with Image.open(io.BytesIO(b)) as i:
        x = i.getexif()
        g = x.get_ifd(0x8825)
        deg = lambda v: round(float(v[0]) + float(v[1]) / 60 + float(v[2]) / 3600, 4)
        return {"make": x[0x010F], "model": x[0x0110], "taken": x.get_ifd(0x8769)[0x9003], "lat": deg(g[2]), "lon": deg(g[4])}


def traces(td):  # 12, 13, 14, 15
    _, img, m = _build("lab-windows-user", td)
    nt = _Ntfs(img)
    f = {i["name"]: i for i in m["files"]}
    def content(name):  # noqa: E306
        d = nt.data(nt.raw(f[name]["inode"]))
        return nt.raw(f[name]["inode"])[d["start"]:d["start"] + d["size"]] if d["inside"] else b"".join(img[PART + a * nt.cs:PART + (a + n) * nt.cs] for a, n in d["runs"])[:d["size"]]
    rid = f["$IR8Q2ZK.pdf"]["inode"]
    d = nt.data(nt.raw(rid))
    at = PART + nt.at(rid) + d["start"]
    bin_ = content("$IR8Q2ZK.pdf")
    ver, size, when, n = struct.unpack_from("<QQQI", bin_)
    recycled = _piece(img, at, 64)
    recycled["fields"] = [{"id": i, "name": {"ko": ko, "en": en}, "offset": at + o, "size": s, "value": v} for i, ko, en, o, s, v in
                          [("ver", "판", "Version", 0, 8, ver), ("size", "원래 크기", "Original size", 8, 8, size), ("when", "버린 시각 (UTC)", "Time of discarding (UTC)", 16, 8, filetime(when)), ("n", "경로의 글자 수", "Length of the path", 24, 4, n),
                           ("path", "원래 경로 (UTF-16)", "Original path (UTF-16)", 28, 36, bin_[28:28 + 2 * n].decode("utf-16-le").rstrip("\0"))]]
    stamps = lambda name: {"si": filetime(nt.times(nt.raw(f[name]["inode"]), 0x10, 0)[0]), "fn": filetime(nt.times(nt.raw(f[name]["inode"]), 0x30, 8)[0])}
    core = zipfile.ZipFile(io.BytesIO(content("PLAN.DOCX"))).read("docProps/core.xml").decode()
    tag = lambda t: re.search(rf"<{t}[^>]*>([^<]*)<", core)[1]
    chrome = content("History")
    ct = lambda t: utc(t / 1e6 - NTFS_EPOCH)
    visits = [{"n": i, "url": u, "raw": str(t), "utc": ct(t), "how": {"ko": "주소창에 입력", "en": "typed"} if tr & 255 == 1 else {"ko": "링크", "en": "link"}} for i, (u, t, tr) in enumerate(_sql(chrome, "SELECT u.url, v.visit_time, v.transition FROM visits v JOIN urls u ON u.id=v.url ORDER BY v.visit_time"), 1)]
    got = [{"n": i, "url": u, "path": p, "raw": str(t), "utc": ct(t), "bytes": b, "state": s, "opened": o} for i, (u, p, t, b, s, o) in enumerate(_sql(chrome, "SELECT c.url, d.target_path, d.start_time, d.total_bytes, d.state, d.opened FROM downloads d JOIN downloads_url_chains c ON c.id=d.id"), 1)]
    windows = {"bin": recycled, "bin_size": size, "bin_when": filetime(when), "bin_path": recycled["fields"][-1]["value"], "invoice": stamps("INVOICE.PDF"), "plan": stamps("PLAN.DOCX"),
               "times": [{"name": n, **stamps(n)} for n in ("INVOICE.PDF", "PLAN.DOCX", "SITE.JPG")],
               "doc": {"title": tag("dc:title"), "author": tag("dc:creator"), "last": tag("cp:lastModifiedBy"), "made": tag("dcterms:created"), "changed": tag("dcterms:modified")}}

    _, srv, _ = _build("lab-linux-server", td)
    x = _Ext4(srv)
    read = lambda p: x.file(x.find(p)[0]).decode()
    log = read("var/log/auth.log").splitlines()
    lines = [{"n": i, "text": t} for i, t in enumerate(log, 1)]
    clock = lambda t: sum(int(a) * b for a, b in zip(t[7:15].split(":"), (3600, 60, 1)))
    failed = [t for t in log if "Failed password" in t]
    ok = next(t for t in log if "Accepted password" in t)
    users = [dict(zip(("name", "_", "uid", "gid", "_2", "home", "shell"), t.split(":"))) for t in read("etc/passwd").splitlines()]
    mtime = struct.unpack_from("<I", srv, x.at(x.find("var/log/auth.log")[0]) + 16)[0]
    line = lambda word: next(x["n"] for x in lines if word in x["text"])  # noqa: E731
    linux = {"lines": {"last_failed": len(failed), "ok": line("Accepted password"), "sudo": line("COMMAND=/usr/sbin/useradd"), "user": line("new user"), "enable": line("systemctl enable")}, "log": lines, "failed": len(failed), "failed_deploy": sum("for deploy" in t for t in failed), "gap": clock(ok) - clock(failed[-1]), "from_first": clock(ok) - clock(failed[0]), "to_new_user": clock(next(t for t in log if "new user" in t)) - clock(ok), "to_enable": clock(log[-1]) - clock(ok), "new_to_enable": clock(log[-1]) - clock(next(t for t in log if "new user" in t)), "last_failed": failed[-1][7:15], "ok_time": ok[7:15], "ok_ip": ok.split(" from ")[1].split()[0], "first_time": log[0][7:15], "try_span": clock(failed[-1]) - clock(failed[0]),
             "users": [{k: u[k] for k in ("name", "uid", "home", "shell")} for u in users], "service": [{"n": i, "text": t} for i, t in enumerate(read("etc/systemd/system/sysupdate.service").splitlines(), 1)],
             "history": [{"n": i, "text": t} for i, t in enumerate(read("home/deploy/.bash_history").splitlines(), 1)], "log_mtime": utc(mtime), "zero": [u["name"] for u in users if u["uid"] == "0"]}

    _, desk, _ = _build("lab-linux-desktop", td)
    y = _Ext4(desk)
    fox = y.file(y.find("alice/.mozilla/firefox/x1y2z3.default-release/places.sqlite")[0])
    foxed = [{"n": i, "url": u, "raw": str(t), "utc": utc(t / 1e6), "how": {"ko": "주소창에 입력", "en": "typed"} if k == 2 else {"ko": "링크", "en": "link"}} for i, (u, t, k) in enumerate(_sql(fox, "SELECT p.url, v.visit_date, v.visit_type FROM moz_historyvisits v JOIN moz_places p ON p.id=v.place_id ORDER BY v.visit_date"), 1)]
    shot, core_rows = _exif(content("SITE.JPG")), windows["doc"]
    both = lambda ko, en: {"ko": ko, "en": en}  # noqa: E731
    facts = [{"id": i, "file": f_, "what": both(ko, en), "value": v} for i, f_, ko, en, v in (
        ("taken", "SITE.JPG", "찍은 시각 (시간대 없음)", "Time taken (no time zone)", shot["taken"]), ("gps", "SITE.JPG", "좌표", "Coordinates", f"{shot['lat']}, {shot['lon']}"), ("model", "SITE.JPG", "기기", "Device", f"{shot['make']} {shot['model']}"),
        ("author", "PLAN.DOCX", "만든 이", "Creator", core_rows["author"]), ("last", "PLAN.DOCX", "마지막으로 저장한 이", "Last modified by", core_rows["last"]), ("made", "PLAN.DOCX", "만든 시각", "Created", core_rows["made"]))]
    web = {"facts": facts, "visits": visits, "downloads": got, "photo": _exif(content("SITE.JPG")), "firefox": foxed, "trip": _exif(y.file(y.find("alice/Pictures/trip.jpg")[0])), "shell": [{"n": i, "text": t} for i, t in enumerate(y.file(y.find("alice/.bash_history")[0]).decode().splitlines(), 1)]}
    return windows, linux, web


def _entry_of_the_stick(td):
    _, usb, _ = _build("lab-insider-usb", td)
    return _piece(usb, next(x for x in _slots(usb, _cluster(_fat(usb, PART), 2), 8) if x["text"] == "_ESIGN.PDF")["offset"], 32, DIRENT)


def network(td, frames, pcap, chrome):  # 15
    """The capture next to the deleted document of the same case: two sources, two contents."""
    both = lambda ko, en: {"ko": ko, "en": en}
    rows = [{"n": x["n"], "utc": utc(x["ts"]), "src": x["src"], "dst": x["dst"], "way": both("PC가 보냄", "sent by the PC") if x["src"].startswith("10.20.0.15") else both("PC가 받음", "received by the PC"),
             "what": x.get("line") or x.get("query", ""), "body": x.get("body"), "agent": x.get("agent", "")} for x in frames if x.get("http") or x.get("query")]
    _, usb, _ = _build("lab-insider-usb", td)
    f = _fat(usb, PART)
    e = _piece(usb, next(x for x in _slots(usb, _cluster(f, 2), 8) if x["text"] == "_ESIGN.PDF")["offset"], 32, DIRENT)
    at, size = _cluster(f, _val(e, "first")), _val(e, "size")
    zipped = next(x for x in frames if x.get("http") == "response" and x["src"].startswith("203."))
    ask = next(x for x in rows if x["dst"].startswith("203."))
    body = pcap[zipped["body_at"]:zipped["body_at"] + zipped["body"]]
    assert not any(body[4:]), "the lesson says that nothing is inside this zip"
    return {"rows": rows, "ask": ask, "reply": next(x for x in rows if x["src"].startswith("203.")), "dns": [x for x in rows if x["n"] in (1, 9)],
            "other": [{"id": "visit", "what": both("다른 PC의 Chrome 방문 기록", "Chrome visit on another PC"), "utc": chrome[1]["utc"], "address": chrome[1]["url"].split("//")[1], "by": both("Chrome, 주소창에 입력", "Chrome, typed")},
                      {"id": "frame", "what": both(f"이 캡처의 {ask['n']}번 프레임", f"Frame {ask['n']} of this capture"), "utc": ask["utc"], "address": "files.exfil-drop.example" + ask["what"].split()[1], "by": ask["agent"]}],
            "pair": [{"id": "usb", "what": both("USB에서 되살린 PDF", "The PDF recovered from the stick"), "size": size, "start": usb[at:at + 4].hex(" ").upper(), "rest": both("문서의 내용", "the document"), "sha256": _sha(usb[at:at + size])},
                     {"id": "net", "what": both("통신에서 받은 본문", "The body received over the network"), "size": len(body), "start": body[:4].hex(" ").upper(), "rest": both(f"{len(body) - 4}바이트가 모두 0", f"{len(body) - 4} bytes, all 0"), "sha256": _sha(body)}]}


def _clock(id_, ko, en, ts, known, raw, step):
    """One time on a line: `ts` in seconds as if UTC. `known` says whether the record itself says that it is UTC."""
    return {"id": id_, "what": {"ko": ko, "en": en}, "ts": ts, "known": known, "raw": raw, "step": {"ko": step[0], "en": step[1]}, "shown": utc(ts) if ts is not None else ""}


def timeline(web, windows, frames, usb_entry):  # 16
    """Times of one PC, and those of the returned stick next to the capture. What a record does not say (its zone, a deletion) stays open."""
    at = lambda s, f="%Y-%m-%d %H:%M:%S": int(dt.datetime.strptime(s, f).replace(tzinfo=dt.timezone.utc).timestamp())  # noqa: E731
    photo = at(web["photo"]["taken"], "%Y:%m:%d %H:%M:%S")
    visit, ask = web["visits"][1], next(x for x in frames if x.get("http") == "request" and x["dst"].startswith("203."))
    made = _val(usb_entry, "changed")
    here, sent = photo - 9 * 3600, at(made) - 9 * 3600
    pc = [_clock("visit", "Chrome: …/upload 주소를 엶", "Chrome: address ending in /upload opened", at(visit["utc"]), True, visit["raw"], ("마이크로초, UTC", "microseconds, UTC")),
          _clock("photo", "SITE.JPG를 찍음", "SITE.JPG taken", photo, False, web["photo"]["taken"], ("1초, 시간대 없음", "1 second, no zone")),
          _clock("bin", "falcon_spec.pdf를 휴지통에 버림", "falcon_spec.pdf put into the bin", at(windows["bin_when"]), True, windows["bin_when"], ("100나노초, UTC", "100 nanoseconds, UTC"))]
    case = [_clock("usb", "USB: _ESIGN.PDF의 내용을 마지막으로 씀", "Stick: content of _ESIGN.PDF last written", at(made), False, made, ("2초, 시간대 없음", "2 seconds, no zone")),
            _clock("frame", f"캡처: {ask['n']}번 프레임, zip을 요청함", f"Capture: frame {ask['n']}, zip requested", int(ask["ts"]), True, utc(ask["ts"]), ("마이크로초, UTC", "microseconds, UTC")),
            _clock("deleted", "USB: _ESIGN.PDF를 지움", "Stick: _ESIGN.PDF deleted", None, False, "", ("적히지 않음", "not recorded"))]
    # the earliest and the latest moment the local time can mean: no zone on earth is further away than UTC+14 and UTC-12
    first, last = at(made) - 14 * 3600, at(made) + 12 * 3600
    assert last < ask["ts"], "the lesson says that the order holds in every zone"
    return {"pc": pc, "case": case, "photo_hour": here % 86400 // 3600, "photo_utc": utc(here), "photo_added": (photo // 3600 + 9) % 24, "photo_plain": photo % 86400 // 3600, "minutes": (at(visit["utc"]) - here) // 60, "visit": visit["utc"],
            "usb_hour": sent % 86400 // 3600, "usb_utc": utc(sent), "usb_added": (at(made) // 3600 + 9) % 24, "usb_plain": at(made) % 86400 // 3600, "hours": int(ask["ts"] - sent) // 3600, "hours_plain": int(ask["ts"] - at(made)) // 3600, "hours_cut": int(ask["ts"]) // 3600 - sent // 3600, "made": made, "ask": utc(ask["ts"]), "first": utc(first), "last": utc(last), "photo": web["photo"]["taken"]}


def final(td):  # 18
    """New material for the last unit: a deleted file of the Windows volume, and two more files of the Linux server."""
    _, win, m = _build("lab-windows-user", td)
    nt = _Ntfs(win)
    f = next(x for x in m["files"] if x["name"] == "FALCON.PDF")
    r = nt.raw(f["inode"])
    d = nt.data(r)
    both = lambda ko, en: {"ko": ko, "en": en}  # noqa: E731
    falcon = {"record": f["inode"], "flags": struct.unpack_from("<H", r, 22)[0], "name": nt.name(r), "size": d["size"], "at": PART + d["runs"][0][0] * nt.cs}
    _, srv, _ = _build("lab-linux-server", td)
    x = _Ext4(srv)
    read = lambda p: x.file(x.find(p)[0]).decode().splitlines()  # noqa: E731
    cron = read("etc/cron.d/sysupd")
    return {"falcon": falcon, "windows": [{"id": "record", "what": both("MFT 레코드 번호", "MFT record number"), "value": falcon["record"]}, {"id": "name", "what": both("이름", "Name"), "value": falcon["name"]},
                                          {"id": "flags", "what": both("상태 (1이면 사용 중)", "Flags (1 = in use)"), "value": falcon["flags"]}, {"id": "size", "what": both("크기(바이트)", "Size (bytes)"), "value": falcon["size"]}],
            "linux": [{"n": 1, "file": "/etc/cron.d/sysupd", "text": cron[0]}] + [{"n": i, "file": "/var/log/dpkg.log", "text": t} for i, t in enumerate(read("var/log/dpkg.log"), 2)]}


def observe(td, frames, pcap):
    windows, linux, web = traces(td)
    return {"u05": three_parts(td), "u06": fat_deletion(td), "u07": ntfs(td), "u08": ext4(td), "u09": overwriting(td), "u10": fragments(td), "u11": bad_sectors(td), "u12": windows, "u13": linux, "u14": web, "u15": network(td, frames, pcap, web["visits"]),
            "u16": timeline(web, windows, frames, _entry_of_the_stick(td)), "u18": final(td)}
