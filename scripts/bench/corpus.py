"""시험 자료: 디스크 이미지와, 그것을 만들 때 적은 정답 목록.

    python scripts/bench/corpus.py 1 random data/bench/r1.img      1 GiB, 빈 곳을 무작위 값으로 채움
    python scripts/bench/corpus.py 8 empty  data/bench/e8.img      8 GiB, 빈 곳은 0

    python scripts/bench/corpus.py many 5000 data/bench/many.img  작은 사진 5,000장

정답은 어떤 찾기 프로그램의 결과도 보지 않고 적는다. 넣은 자리, 크기, SHA-256을 그대로 쓴다. 그래야 지금 프로그램이 틀린 것도 드러난다.
`<이미지>.truth.json`에 남는다. 작은 이미지는 small()이 메모리에 만든다(contest.py가 수천 개를 쓴다).
"""
import hashlib
import io
import json
import os
import random
import shutil
import struct
import sys
import tempfile
import zipfile
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
SECTOR = 512


# ---------------- 파일 ----------------
def jpg(rng, size, how="plain"):
    from PIL import Image
    w = max(16, int((size / 1.2) ** 0.5))
    buf = io.BytesIO()
    Image.frombytes("RGB", (w, w), rng.randbytes(w * w * 3)).save(buf, "JPEG", quality=85, progressive=how == "progressive")
    b = buf.getvalue()
    extra = b"\xff\xfe" + struct.pack(">H", 18) + rng.randbytes(8).hex().encode()  # 주석 하나: 파일마다 해시가 다르다
    if how == "thumbnail":  # 사진 안에 작은 사진이 하나 더 있다. 카메라와 전화기가 이렇게 만든다
        t = jpg(rng, 3000)
        extra += b"\xff\xe1" + struct.pack(">H", 2 + 6 + len(t)) + b"Exif\0\0" + t
    return b[:2] + extra + b[2:]


def png(rng, size, how="plain"):
    from PIL import Image
    w = max(8, int((size / 3) ** 0.5))
    buf = io.BytesIO()
    Image.frombytes("RGB", (w, w), rng.randbytes(w * w * 3)).save(buf, "PNG", compress_level=1)
    b = buf.getvalue()
    text = b"tEXtnote\0" + (b"IEND\xaeB`\x82 " if how == "marker" else b"") + rng.randbytes(8).hex().encode()  # 끝 표시와 같은 글자가 중간에 있다
    return b[:33] + struct.pack(">I", len(text) - 4) + text + struct.pack(">I", zlib.crc32(text)) + b[33:]


def gif(rng, size, how="plain"):
    from PIL import Image
    w = max(8, int((size / 1.4) ** 0.5))
    frames = [Image.frombytes("P", (w, w), rng.randbytes(w * w)) for _ in range(3 if how == "moving" else 1)]
    for f in frames:
        f.putpalette(bytes(range(256)) * 3)
    buf = io.BytesIO()
    frames[0].save(buf, "GIF", comment=rng.randbytes(8).hex().encode(), save_all=how == "moving", append_images=frames[1:], optimize=False)
    b = buf.getvalue()
    return b"GIF89a" + b[6:]


def pdf(rng, size, how="plain"):
    body = (rng.randbytes(16).hex().encode() + b" 0 0 Td (loupe) Tj\n") * (size // 50 + 1)
    b = b"%PDF-1.4\n1 0 obj\n<</Length " + str(len(body)).encode() + b">>stream\n" + body + b"endstream\nendobj\ntrailer<</Size 2>>\nstartxref\n9\n%%EOF\n"
    if how == "updated":  # 고쳐 저장한 PDF: %%EOF가 두 번 나온다
        b += b"5 0 obj\n<</Note(" + rng.randbytes(8).hex().encode() + b")>>\nendobj\nstartxref\n0\n%%EOF\n"
    return b[:-1] + {"crlf": b"\r\n", "bare": b""}.get(how, b"\n")


def archive(rng, size, how="plain"):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for i in range(rng.randrange(2, 9)):
            z.writestr(zipfile.ZipInfo(f"doc/{i}.bin"), rng.randbytes(max(16, size // 8)), zipfile.ZIP_DEFLATED)  # 만든 시각을 넣지 않는다: 같은 씨앗이면 같은 바이트
        if how == "nested":  # 압축하지 않고 넣은 ZIP
            z.writestr(zipfile.ZipInfo("inner.zip"), archive(rng, 2000), zipfile.ZIP_STORED)
        if how == "comment":
            z.comment = b"made for a test " + rng.randbytes(4).hex().encode()
    return buf.getvalue()


KINDS = {"jpg": (jpg, ("plain", "progressive", "thumbnail")), "png": (png, ("plain", "marker")), "gif": (gif, ("plain", "moving")),
         "pdf": (pdf, ("plain", "updated", "crlf", "bare")), "zip": (archive, ("plain", "nested", "comment"))}


def one_file(rng, size):
    kind = rng.choice(list(KINDS))
    make, hows = KINDS[kind]
    how = rng.choice(hows)
    return kind, how, make(rng, size, how)


# ---------------- 부트 섹터만 있는 작은 파일시스템 (진짜 파일시스템은 big()이 쓴다) ----------------
def fat32_boot(start, sectors, rng, bps=512):
    b = bytearray(512)
    b[0:3], b[3:11] = b"\xeb\x58\x90", b"MSDOS5.0"
    struct.pack_into("<HBHBHHBHHHII", b, 11, bps, 1, 32, 2, 0, 0, 0xF8, 0, 63, 255, start, sectors * 512 // bps)
    struct.pack_into("<IHHIHH", b, 36, 64, 0, 0, 2, 1, 6)
    struct.pack_into("<BBBI11s8s", b, 64, 0x80, 0, 0x29, rng.getrandbits(32), b"LOST       ", b"FAT32   ")
    b[510:512] = b"\x55\xaa"
    return bytes(b)


def ntfs_boot(start, sectors, rng, bps=512):
    b = bytearray(512)
    b[0:3], b[3:11] = b"\xeb\x52\x90", b"NTFS    "
    struct.pack_into("<HB", b, 11, bps, 1)
    struct.pack_into("<I", b, 28, start)
    struct.pack_into("<QQQ", b, 40, sectors * 512 // bps - 1, 16, 32)  # 전체 섹터 수 - 1, $MFT, $MFTMirr의 클러스터
    b[72:80] = rng.randbytes(8)
    b[510:512] = b"\x55\xaa"
    return bytes(b)


def ext_super(blocks, group, uuid):
    b = bytearray(512)
    for at, v in ((0, 1000), (4, blocks), (20, 1), (24, 0), (28, 0), (32, 256), (36, 256)):
        struct.pack_into("<I", b, at, v)
    b[56:58] = b"\x53\xef"
    struct.pack_into("<H", b, 90, group)
    b[104:120] = uuid
    return bytes(b)


def put_partition(img, start, sectors, kind, rng, front=True):
    """앞 정보가 있거나(front) 백업만 남은 파일시스템의 뼈대. 정답 한 줄을 돌려준다."""
    at, bps = start * SECTOR, 512
    if kind == "FAT32":
        boot = fat32_boot(start, sectors, rng)
        img[at + 6 * 512:at + 7 * 512] = boot
        img[at + 32 * 512:at + 32 * 512 + 8] = img[at + 96 * 512:at + 96 * 512 + 8] = b"\xf8\xff\xff\x0f\xff\xff\xff\x0f"
        if front:
            img[at:at + 512] = boot
    elif kind == "NTFS":
        bps = rng.choice((512, 512, 512, 4096))
        sectors -= sectors % (bps // 512)
        boot = ntfs_boot(start, sectors, rng, bps)
        img[at + 16 * bps:at + 16 * bps + 4] = b"FILE"
        last = at + sectors * 512 - bps
        img[last:last + 512] = boot
        if front:
            img[at:at + 512] = boot
    else:
        blocks = sectors // 2
        uuid = rng.randbytes(16)
        groups = -(-(blocks - 1) // 256)
        front = front or groups < 2  # 백업이 없는 작은 것의 앞까지 지우면 아무 도구도 시작을 알 수 없다
        if front:
            img[at + 1024:at + 1536] = ext_super(blocks, 0, uuid)
            img[at + 2048:at + 2060] = struct.pack("<III", 3, 4, 5)  # 묶음 설명: 비트맵 둘과 아이노드 표의 자리
        for g in range(1, groups):  # 이 뼈대는 묶음마다 사본이 있다
            o = at + (1 + g * 256) * 1024
            img[o:o + 512] = ext_super(blocks, g, uuid)
        if rng.random() < .5 and blocks > 200:  # 저널에는 앞 슈퍼블록의 사본이 들어 있다
            o = at + 101 * 1024
            img[o:o + 512] = ext_super(blocks, 0, uuid)
        sectors = blocks * 2
    return {"fs": "ext2/3/4" if kind == "ext" else kind, "start_lba": start, "sectors": sectors, "front": front}


# ---------------- 채우는 값 ----------------
PATTERNS = (b"\0", b"\xff", b"\xff\xd8", b"PK", b"\x55\xaa", b"GIF8", b"%PDF", b"\x53\xef", bytes(range(256)))


def small(seed, block=1 << 16):
    """(이미지, 정답). 1 MiB 안팎. `block`은 시험할 프로그램이 한 번에 읽을 크기: 그 경계에 일부러 걸치게 놓는다."""
    rng = random.Random(seed)
    size = rng.randrange(200, 3000) * 512 + rng.choice((0, 0, 1, 100, 511))  # 마지막 섹터가 덜 찬 것도 있다
    fill = rng.choice(("zero", "random", "pattern"))
    if fill == "random":
        img = bytearray(rng.randbytes(size))
    elif fill == "pattern":
        p = rng.choice(PATTERNS)
        img = bytearray((p * (size // len(p) + 1))[:size])
    else:
        img = bytearray(size)
    parts, files, bad, at = [], [], [], rng.randrange(0, 40)
    if rng.random() < .5:  # 파티션
        for _ in range(rng.randrange(1, 3)):
            n = rng.randrange(260, 1400)
            if (at + n) * 512 > size:
                break
            parts.append(put_partition(img, at, n, rng.choice(("FAT32", "NTFS", "ext")), rng, rng.random() < .6))
            at += n + rng.randrange(0, 30)
    spot = at * 512
    old = []
    while len(files) < 12:
        kind, how, b = rng.choice(old) if old and rng.random() < .2 else one_file(rng, rng.choice((300, 2000, 9000, 40000)))
        where = rng.random()
        if where < .35:  # 읽는 덩어리의 경계에 걸친다. 머리글자 자체가 잘리는 자리도 고른다
            back = rng.choice((1, 2, 3, 5, len(b) // 2, len(b) - 1))
            spot = -(-(spot + back) // block) * block - back  # 앞 파일을 덮어쓰지 않는 가장 가까운 경계
        elif where < .85:
            spot = -(-spot // 512) * 512
        if spot + len(b) > size:
            if rng.random() < .5 and size - len(b) >= at * 512 and not files:
                spot = size - len(b)  # 이미지의 마지막 바이트에서 끝난다
            else:
                break
        img[spot:spot + len(b)] = b
        files.append({"offset": spot, "size": len(b), "type": kind, "how": how, "sha256": hashlib.sha256(b).hexdigest()})
        old.append((kind, how, b))
        spot += len(b) + rng.choice((0, 7, 512, 5000, 60000))
    if rng.random() < .25:  # 읽히지 않는 섹터
        for _ in range(rng.randrange(1, 4)):
            a = rng.randrange(0, size // 512)
            bad.append([a * 512, min(rng.choice((1, 1, 8, 200)) * 512, size - a * 512)])
    return bytes(img), {"seed": seed, "size": size, "fill": fill, "files": files, "partitions": parts, "bad": bad}


# ---------------- 큰 이미지 ----------------
def _tree(folder, n, rng):
    """파일 n개짜리 폴더: 파일 목록과 타임라인을 잴 때 쓴다."""
    for i in range(n):
        d = folder / f"dir{i // 500:03d}"
        if i % 500 == 0:
            d.mkdir(parents=True)
        p = d / f"기록-{i:05d}.txt"
        p.write_bytes(f"record {i} {rng.random()}\n".encode())
        os.utime(p, (1735689600 + i * 60, 1735689600 + i * 61))


def filesystems(td, rng, files=20000):
    """진짜 도구(mkntfs, mtools, e2fsprogs)로 만든 파일시스템들: (이름, 이미지 파일, 앞 정보를 남길지)의 목록과 파일이 많은 것 하나.
    만드는 데 몇 분이 걸려 한 번 만든 것을 다시 쓴다."""
    from dfc import engines
    from dfc.labfactory import multifs
    out, main = [], td / "main.img"
    for i, (kind, mb, keep) in enumerate((("ntfs", 48, True), ("fat32", 40, True), ("ext4", 40, True), ("ntfs", 24, False), ("fat32", 36, False), ("ext4", 24, False))):
        p = td / f"p{i}.img"
        out.append((kind, p, keep))
        if (td / "ready").exists():
            continue
        b = multifs.Builder(kind, p, mb, f"PART{i}", rng, 1735689600)
        for k in range(4):
            b.add(f"text{k}.txt", rng.randbytes(3000).hex().encode())
    if (td / "ready").exists():
        return out, main
    tree = td / "tree"
    _tree(tree, files, rng)
    main.touch()
    os.truncate(main, 200 << 20)
    r = engines.run([engines.which("mkfs.ext4"), "-t", "ext4", "-q", "-F", "-b", "4096", "-N", str(files + 2000), "-d", "tree", "main.img"], cwd=td, timeout=1800)
    if r.returncode:
        raise RuntimeError(f"mke2fs: {r.stderr}")
    shutil.rmtree(tree)
    (td / "ready").touch()
    return out, main


def _wipe_front(b, kind):
    if kind == "ext4":
        b[1024:2048] = bytes(1024)
    else:
        b[:512] = bytes(512)


def _hidden(b, kind, lba):
    """부트 섹터의 '앞에 있는 섹터 수'를 놓을 자리에 맞춘다. 진짜 디스크에서 포맷한 것과 같아진다."""
    if kind != "ext4":
        n = len(b) // 512
        for s in (0, 6 if kind == "fat32" else n - 1):
            if b[s * 512 + 510:s * 512 + 512] == b"\x55\xaa":
                b[s * 512 + 28:s * 512 + 32] = struct.pack("<I", lba)


def big(gib, fill, path, seed=20261227):
    """1 GiB나 8 GiB 이미지를 앞에서부터 차례로 쓴다. 정답은 옆의 .truth.json."""
    rng, path, size = random.Random(seed), Path(path), int(gib * (1 << 30))
    path.parent.mkdir(parents=True, exist_ok=True)
    truth = {"seed": seed, "size": size, "fill": fill, "files": [], "partitions": [], "bad": []}
    parts = path.parent / "parts"
    parts.mkdir(exist_ok=True)
    others, main = filesystems(parts, random.Random(seed))
    things, at = [], 2048  # (LBA, bytes나 파일)
    things.append((at, main))
    n = main.stat().st_size // 512
    truth["partitions"].append({"fs": "ext2/3/4", "start_lba": at, "sectors": n, "front": True})
    entry = struct.pack("<B3sB3sII", 0, b"\xfe\xff\xff", 0x83, b"\xfe\xff\xff", at, n)
    at += n + 2048
    room = size // 512 - at - (240 << 20) // 512
    for i, (kind, p, keep) in enumerate(others):
        b = bytearray(p.read_bytes())
        _hidden(b, kind, at)
        if not keep:
            _wipe_front(b, kind)
        things.append((at, bytes(b)))
        truth["partitions"].append({"fs": {"ext4": "ext2/3/4"}.get(kind, kind.upper()), "start_lba": at, "sectors": len(b) // 512, "front": keep})
        at += len(b) // 512 + room // 8 // 8 * 8  # 디스크 전체에 흩어 놓는다
    # 파일: 파티션 사이의 빈 곳에
    gaps = [(a + (len(b) if isinstance(b, bytes) else b.stat().st_size) // 512, nxt) for (a, b), (nxt, _) in zip(things, [*things[1:], (size // 512, None)])]
    count, old = 300 if gib <= 2 else 1200, []
    spool = tempfile.TemporaryFile(dir=path.parent)  # 1,200개를 메모리에 들고 있으면 1 GB에 가깝다

    def kept(at, n):
        spool.seek(at)
        return spool.read(n)
    for i in range(count):
        lo, hi = gaps[1 + i % (len(gaps) - 1)]
        if old and i % 12 == 0:
            kind, how, *piece = rng.choice(old)
            b = kept(*piece)
        else:
            kind, how, b = one_file(rng, rng.choice((6000, 60000, 400000, 400000, 3000000)))
        for _ in range(200):
            if i % 5 == 0:  # 읽는 덩어리(1, 2, 4, 8 MiB 모두 8 MiB의 약수)의 경계에 걸친다
                o = rng.randrange(lo * 512 >> 23, hi * 512 >> 23) * (8 << 20) + (8 << 20) - rng.choice((1, 2, 4, len(b) // 2))
            else:
                o = rng.randrange(lo, hi) * 512
            if o >= lo * 512 and o + len(b) <= hi * 512 and all(o + len(b) <= f["offset"] or f["offset"] + f["size"] <= o for f in truth["files"]):
                break
        else:
            continue
        truth["files"].append({"offset": o, "size": len(b), "type": kind, "how": how, "sha256": hashlib.sha256(b).hexdigest()})
        piece = spool.seek(0, 2), spool.write(b)
        things.append((o, piece, "byte"))
        old.append((kind, how, *piece))
    things = sorted(((t[0] if len(t) == 3 else t[0] * 512, t[1]) for t in things), key=lambda t: t[0])
    h, done = hashlib.sha256(), 0
    with open(path, "wb") as f:
        def write(b):
            nonlocal done
            f.write(b)
            h.update(b)
            done += len(b)

        def filler(to):
            while done < to:
                n = min(1 << 20, to - done)
                write(rng.randbytes(n) if fill == "random" else bytes(n))
        mbr = bytearray(512)
        mbr[446:462], mbr[510:512] = entry, b"\x55\xaa"
        write(mbr)
        for o, b in things:
            filler(o)
            if isinstance(b, tuple):
                write(kept(*b))
            elif isinstance(b, bytes):
                write(b)
            else:
                with open(b, "rb") as p:
                    while x := p.read(4 << 20):
                        write(x)
        filler(size)
    spool.close()
    truth["files"].sort(key=lambda f: f["offset"])
    truth["sha256"] = h.hexdigest()
    Path(f"{path}.truth.json").write_text(json.dumps(truth, ensure_ascii=False), encoding="utf-8")
    return truth


def many(n, path, seed=1):
    """서로 다른 작은 사진 n장: 결과가 많을 때의 화면을 잴 때 쓴다."""
    rng = random.Random(seed)
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "wb") as f:
        for _ in range(n):
            b = jpg(rng, 20000)
            f.write(b + bytes(-len(b) % 512 + 512))


if __name__ == "__main__":
    if sys.argv[1] == "many":
        many(int(sys.argv[2]), sys.argv[3])
        sys.exit()
    t = big(float(sys.argv[1]), sys.argv[2], sys.argv[3])
    print(f"{sys.argv[3]}: 파일 {len(t['files'])}개, 파티션 {len(t['partitions'])}개, SHA-256 {t['sha256']}")
