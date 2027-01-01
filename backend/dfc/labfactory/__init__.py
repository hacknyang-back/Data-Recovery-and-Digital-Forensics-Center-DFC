"""Lab Image Factory: YAML recipe + seed -> identical disk image + answer manifest, every time."""
import hashlib
import io
import json
import os
import random
import re
import struct
import tempfile
import zlib
from pathlib import Path

import yaml

from .. import config, safety
from .artgen import make_data
from .fat16 import Fat16Image, PART_LBA, SECTOR

BASE_TS = 1735689600  # 2025-01-01T00:00:00Z; all lab timestamps derive from this + seed


def gen_text(rng, size):
    words = ("데이터 복구 포렌식 증거 클러스터 섹터 파일 시스템 삭제 타임라인 "
             "data recovery forensic evidence cluster sector file system timeline").split()
    out = ""
    while len(out.encode()) < size:
        out += " ".join(rng.choice(words) for _ in range(12)) + ".\n"
    return out.encode()[:size].decode(errors="ignore").encode()


def gen_png(rng, size):
    w = h = max(8, int((size / 3) ** 0.5))
    raw = b"".join(b"\0" + bytes(rng.randrange(256) for _ in range(w * 3)) for _ in range(h))

    def chunk(t, d):
        return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))


def gen_jpeg(rng, size):
    from PIL import Image
    w = h = max(16, int((size / 1.2) ** 0.5))
    img = Image.frombytes("RGB", (w, h), bytes(rng.randrange(256) for _ in range(w * h * 3)))
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=85)
    return buf.getvalue()


def gen_pdf(rng, size):
    text = gen_text(rng, max(64, size - 400)).decode().replace("(", "").replace(")", "").replace("\\", "")
    stream = f"BT /F1 10 Tf 40 760 Td ({text[:size]}) Tj ET".encode("latin-1", "replace")
    objs = [b"<</Type/Catalog/Pages 2 0 R>>", b"<</Type/Pages/Kids[3 0 R]/Count 1>>",
            b"<</Type/Page/Parent 2 0 R/MediaBox[0 0 612 792]/Contents 4 0 R>>",
            b"<</Length %d>>stream\n" % len(stream) + stream + b"\nendstream"]
    out, offs = b"%PDF-1.4\n", []
    for i, o in enumerate(objs, 1):
        offs.append(len(out))
        out += b"%d 0 obj\n" % i + o + b"\nendobj\n"
    xref = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objs) + 1) + b"".join(b"%010d 00000 n \n" % o for o in offs)
    return out + b"trailer<</Size %d/Root 1 0 R>>\nstartxref\n%d\n%%%%EOF\n" % (len(objs) + 1, xref)


GENERATORS = {"text": gen_text, "png": gen_png, "jpeg": gen_jpeg, "pdf": gen_pdf,
              "bin": lambda rng, n: bytes(rng.randrange(256) for _ in range(n))}


def load_recipe(recipe_id):
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,80}", str(recipe_id)):  # it becomes a file name
        raise ValueError(f"no such lab: {str(recipe_id)[:80]!r}")
    p = config.CONTENT_DIR / "labs" / f"{recipe_id}.yaml"
    return yaml.safe_load(p.read_text(encoding="utf-8"))


def _registered(path):
    if path.parent.resolve() != (config.DATA_DIR / "labs").resolve():
        return False
    from .. import services  # it knows the evidence; imported here because it imports this module
    return any(Path(p) == path.resolve() for p in services.registered_files())


def _place(new, manifest, path):
    """Put a finished image and its answers under their names. Both appear complete or not at all."""
    text = path.with_suffix(".manifest.json")
    part = text.with_name(f"{new.name}.json")
    part.write_text(json.dumps(manifest, indent=1, ensure_ascii=False), encoding="utf-8")
    if _registered(path):  # registered while it was being built
        raise safety.SafetyError(f"증거로 등록한 실습 이미지는 다시 만들지 않습니다 / a lab image that is registered evidence is not built again: {path.name}")
    os.replace(new, path)
    os.replace(part, text)
    return path, manifest


def image_name(recipe):
    """ext4 samples of 0.6.0 and earlier could have other inode and block numbers on Windows (see EXT4_FEATURES). They may be evidence of a
    case, so they stay where they are and the new ones get another name."""
    return f"{recipe['id']}{'-v2' if recipe.get('fs') == 'ext4' else ''}.img"


def build(recipe, out_dir=None):
    """Build image + manifest. Returns (image_path, manifest). Same recipe+seed => same bytes. An image that is registered as evidence is
    not written again, but returned as it is."""
    out_dir = Path(out_dir or config.DATA_DIR / "labs")
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / image_name(recipe)
    if path.exists() and _registered(path):
        return path, json.loads(path.with_suffix(".manifest.json").read_text(encoding="utf-8"))
    with tempfile.TemporaryDirectory(prefix=".build-", dir=out_dir) as td:
        return _place(*_build(recipe, Path(td)), path)


def _build(recipe, out_dir, originals=None):
    if recipe.get("fs", "fat16") != "fat16":
        from . import multifs
        path, manifest = multifs.build(recipe, GENERATORS, out_dir, originals)
        manifest.update(id=recipe["id"], seed=recipe["seed"], image_size=path.stat().st_size,
                        image_sha256=hashlib.sha256(path.read_bytes()).hexdigest())
        return path, manifest
    rng = random.Random(recipe["seed"])
    fs = Fat16Image(size_mb=recipe.get("size_mb", 16), volid=rng.getrandbits(32), label=recipe.get("label", "DFCLAB"))
    ts = BASE_TS + recipe["seed"] % 86400
    post = []
    for op in recipe["ops"]:
        ts += rng.randrange(60, 7200)
        kind = op["op"]
        if kind == "mkdir":
            fs.mkdir(op["path"], ts)
        elif kind == "add":
            data = make_data(op, rng, GENERATORS)
            if originals is not None:  # only accuracy runs keep reference bytes, never written into the answer key
                originals[hashlib.sha256(data).hexdigest()] = data
            fs.add(op["path"], data, ts, fragment_gap=op.get("fragment_gap", 0))
        elif kind == "delete":
            fs.delete(op["path"], trim=op.get("trim", False))
        elif kind in ("wipe_partition_entry", "bad_sectors"):
            post.append(op)
        else:
            raise ValueError(f"unknown op {kind}")
    img = bytearray(fs.build())
    manifest = fs.manifest(identity=originals is not None)
    for op in post:
        if op["op"] == "wipe_partition_entry":  # simulate a deleted partition: entry zeroed, FS intact
            img[446:462] = bytes(16)
            manifest["partition_damage"] = {"kind": "mbr_entry_wiped", "true_start_lba": PART_LBA,
                                            "true_sectors": fs.part_sectors, "type": "0x0E"}
        elif op["op"] == "bad_sectors":
            ranges = [(PART_LBA + rng.randrange(fs.data_start, fs.part_sectors - 64), rng.randrange(1, 32))
                      for _ in range(op.get("count", 4))]
            manifest["bad_sectors"] = [{"lba": a, "count": n} for a, n in sorted(ranges)]
    manifest.update(id=recipe["id"], seed=recipe["seed"], image_sha256=hashlib.sha256(img).hexdigest(),
                    image_size=len(img))
    path = out_dir / f"{recipe['id']}.img"
    path.write_bytes(img)
    return path, manifest


def list_recipes():
    d = config.CONTENT_DIR / "labs"
    return [yaml.safe_load(p.read_text(encoding="utf-8")) for p in sorted(d.glob("*.yaml"))]
