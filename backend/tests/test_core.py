import hashlib
import io
import json
import os
import random

import pytest

from dfc import carve, config, disk, engines, imaging, labfactory, safety, services, templates
from dfc.labfactory.fat16 import Fat16Image


@pytest.fixture(scope="module")
def labs(tmp_path_factory):
    d = tmp_path_factory.mktemp("labs")
    return {r["id"]: labfactory.build(r, d) for r in labfactory.list_recipes()}


def test_lab_factory_is_deterministic(tmp_path):
    r = labfactory.load_recipe("lab-fat-overwrite")
    a = labfactory.build(r, tmp_path / "a")[1]["image_sha256"]
    b = labfactory.build(r, tmp_path / "b")[1]["image_sha256"]
    assert a == b


def test_fat_delete_semantics():
    fs = Fat16Image()
    e = fs.add("A.TXT", b"x" * 3000, 1735689600)
    fs.delete("A.TXT")
    assert all(fs.fat[c] == 0 for c in e.clusters)          # chain zeroed
    assert fs.data_view(e.clusters, 3000) == b"x" * 3000    # data untouched
    n = fs.add("B.TXT", b"y" * 1024, 1735689700)
    assert n.clusters[0] == e.clusters[0]                   # lowest-free reuse => overwrite


def test_recovery_matches_manifest(labs, tmp_path):
    path, m = labs["lab-fat-basic"]
    img = disk.open_image(path)
    dl = disk.deleted_with_recoverability(img, 1048576)
    assert {d["grade"] for d in dl} == {"A"}
    res = disk.recover(img, 1048576, [d["inode"] for d in dl], tmp_path / "out", path)
    truth = {f["sha256"] for f in m["files"] if f["deleted"]}
    assert {r["sha256"] for r in res} == truth


def test_grades_reflect_overwrite(labs):
    path, m = labs["lab-fat-overwrite"]
    grades = {d["name"][1:]: d["grade"] for d in disk.deleted_with_recoverability(disk.open_image(path), 1048576)}
    assert grades == {"ECRET.PDF": "C", "RIP1.JPG": "B", "EMO.TXT": "A"}


def test_carving_finds_contiguous_deleted(labs):
    path, m = labs["lab-fat-fragment"]
    img = disk.open_image(path)
    carved = {h["sha256"] for h in carve.carve(img.read, img.get_size())}
    pdf = next(f for f in m["files"] if f["name"] == "PAPER.PDF")
    frag = next(f for f in m["files"] if f["name"] == "FRAG.JPG")
    assert pdf["sha256"] in carved and frag["sha256"] not in carved


def test_partition_scan_and_overlay_do_not_modify_evidence(labs):
    path, m = labs["lab-fat-partition"]
    before = hashlib.sha256(path.read_bytes()).hexdigest()
    img = disk.open_image(path)
    c = carve.scan_partitions(img.read, img.get_size())[0]
    assert c["start_lba"] == m["partition_damage"]["true_start_lba"] and c["confidence"] == "high"
    fixed = disk.PatchedImg(img, {0: disk.mbr_with_partition(img, c["start_lba"], c["sectors"])})
    assert disk.filesystems(fixed)["filesystems"][0]["fs"] == "FAT16"
    assert hashlib.sha256(path.read_bytes()).hexdigest() == before


def test_imaging_bad_sectors_and_resume(labs, tmp_path):
    path, m = labs["lab-fat-badsectors"]
    stop = {"n": 0}

    def should_stop():
        stop["n"] += 1
        return stop["n"] == 20  # pause mid-way once
    r1 = imaging.image(imaging.SimulatedBadReader(path, m["bad_sectors"]), tmp_path / "x.dd", path,
                       should_stop=should_stop)
    assert r1["status"] == "paused"
    r2 = imaging.image(imaging.SimulatedBadReader(path, m["bad_sectors"]), tmp_path / "x.dd", path)
    assert r2["status"] == "done"
    truth = {(b["lba"], b["count"]) for b in m["bad_sectors"]}
    # overlapping simulated ranges merge, so compare covered sectors
    cov = lambda s: {l + i for l, n in s for i in range(n)}
    assert cov(truth) == cov({tuple(x) for x in r2["bad_sectors"]})
    good = path.read_bytes()
    out = (tmp_path / "x.dd").read_bytes()
    bad = cov(truth)
    assert all(out[s * 512:(s + 1) * 512] == good[s * 512:(s + 1) * 512] for s in range(0, len(good) // 512, 97)
               if s not in bad)


def test_safety_guards(tmp_path):
    src = tmp_path / "ev.img"
    src.write_bytes(b"\0" * 1024)
    with pytest.raises(safety.SafetyError):
        safety.check_output_dir(src, src)
    with pytest.raises(safety.SafetyError):
        safety.check_output_dir(src / "x", src)
    p = safety.safe_join(tmp_path, "../../etc/passwd")
    assert tmp_path in p.parents


def test_hex_templates():
    mbr = bytearray(512)
    mbr[510:512] = b"\x55\xaa"
    mbr[446 + 8:446 + 12] = (2048).to_bytes(4, "little")
    assert templates.guess(bytes(mbr)) == "mbr"
    f = {x["name"]: x["value"] for x in templates.apply("mbr", bytes(mbr))}
    assert f["Partition 1: LBA start"] == 2048


def test_validate_bytes():
    assert disk.validate_bytes("a.png", labfactory.gen_png(__import__("random").Random(1), 500))["ok"]
    assert disk.validate_bytes("a.jpg", b"\xff\xd8\xff\xe0" + b"\0" * 100)["ok"] is False


def test_imaging_refuses_evidence_and_linked_outputs(tmp_path):
    src = tmp_path / "evidence.img"
    original = b"synthetic evidence"
    src.write_bytes(original)
    def link(p):  # Windows accounts without the symlink privilege: a hard link must be refused just the same
        try:
            p.symlink_to(src)
        except OSError:
            assert os.name == "nt"
            os.link(src, p)
    symlink = tmp_path / "symlink.dd"
    link(symlink)
    hardlink = tmp_path / "hardlink.dd"
    os.link(src, hardlink)
    map_target = tmp_path / "image.dd.map.json"
    link(map_target)
    for output in (src, symlink, hardlink, tmp_path / "image.dd"):
        with pytest.raises(safety.SafetyError):
            imaging.image(imaging.SimulatedBadReader(src, []), output, src)
    assert src.read_bytes() == original
    assert not (tmp_path / "image.dd").exists()


def _superblock(blocks, log, per_group, group=0):
    b = bytearray(512)
    for at, v in ((0, 1000), (4, blocks), (20, int(log == 0)), (24, log), (28, log), (32, per_group), (36, per_group)):
        b[at:at + 4] = v.to_bytes(4, "little")
    b[56:58], b[90:92] = b"\x53\xef", group.to_bytes(2, "little")
    return bytes(b)


def test_partition_scan_is_not_fooled_by_the_two_byte_ext_magic():
    """Random data holds the ext magic now and then; an absurd block size there once made the whole scan fail."""
    img = bytearray(4 << 20)
    chance = bytearray(b"\x5a" * 512)
    chance[56:58] = b"\x53\xef"  # block size 1024 << 0x5a5a5a5a
    img[100 * 512:101 * 512] = chance
    start = 2048 * 512
    for at, group in ((1024, 0), ((1 + 512) * 1024, 1), ((1 + 1024) * 1024, 2)):  # primary and two backup copies
        img[start + at:start + at + 512] = _superblock(3000, 0, 512, group)
    read = lambda o, n: bytes(img[o:o + n])
    found = carve.scan_partitions(read, len(img))
    assert [(c["start_lba"], c["offset"], c["sectors"]) for c in found] == [(2048, start, 6000)]
    img[start + 1024:start + 1536] = bytes(512)  # the primary is gone: a backup still leads to the start
    found = carve.scan_partitions(read, len(img))
    assert [c["start_lba"] for c in found] == [2048] and "백업" in found[0]["evidence"][0]


@pytest.mark.skipif(not engines.which("mkfs.ext4"), reason="mkfs.ext4 not installed")
@pytest.mark.parametrize("args", [
    ["-t", "ext2", "-b", "1024"], ["-t", "ext4", "-b", "4096", "-g", "2048"], ["-t", "ext4", "-b", "1024", "-O", "meta_bg,^resize_inode"],
    ["-t", "ext4", "-b", "4096", "-g", "2048", "-O", "64bit"], ["-t", "ext4", "-b", "4096", "-g", "2048", "-O", "sparse_super2"],
    ["-t", "ext4", "-b", "4096", "-O", "bigalloc", "-C", "16384", "-g", "1024"],
    ["-t", "ext4", "-b", "1024", "-O", "bigalloc", "-C", "8192", "-g", "1024"]], ids=lambda a: " ".join(a[1:]))
def test_partition_scan_finds_real_ext_layouts(tmp_path, args):
    """Images made by mke2fs itself: found by the primary superblock, and by a backup alone once the primary is gone."""
    size, start = 48 << 20, 1 << 20
    fs = tmp_path / "fs.img"
    fs.write_bytes(b"")
    os.truncate(fs, size)
    r = engines.run([engines.which("mkfs.ext4"), "-q", "-F", *args, "fs.img"], cwd=tmp_path)
    assert r.returncode == 0, r.stderr
    img = bytearray(start) + fs.read_bytes() + bytearray(start)
    read = lambda o, n: bytes(img[o:o + n])
    assert [(c["offset"], c["sectors"]) for c in carve.scan_partitions(read, len(img))] == [(start, size // 512)]
    img[start + 1024:start + 2048] = bytes(1024)
    found = carve.scan_partitions(read, len(img))
    assert [(c["offset"], c["sectors"]) for c in found] == [(start, size // 512)] and "백업" in found[0]["evidence"][0]


def test_exact_size_pictures_are_real_pictures():
    """The Visual Lab export asks for an exact size; the smallest and the exactly fitting ones must still be pictures."""
    from PIL import Image
    from dfc.labfactory import artgen
    for size in [*range(1100, 1420), 1949, 2095, 2358, 9000, 70000, 200000]:
        data = artgen.named({"path": "A.JPG", "size": size}, random.Random(size))
        assert len(data) == size
        Image.open(io.BytesIO(data)).load()
