"""Synthetic images and isolated case data only."""
import errno
import hashlib
import os
import subprocess
import sys
import struct
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

from dfc import accuracy, disk, jobs, labfactory, safety, services, winplat
from dfc.labfactory.fat16 import Fat16Image

OFF = 1 << 20


def test_worker_pid_is_the_process_doing_the_work(tmp_path):
    env = os.environ.copy()
    cmd = [winplat.python_worker(env), "-P", "-X", "utf8", "-c",
           "import os,sys,pytsk3;print(os.getpid());print(sys.prefix)"]
    with subprocess.Popen(cmd, cwd=tmp_path, stdout=subprocess.PIPE, env=env, encoding="utf-8") as worker:
        info = worker.communicate(timeout=15)[0].splitlines()
        assert worker.returncode == 0
        assert int(info[0]) == worker.pid and Path(info[1]).samefile(sys.prefix)


@pytest.mark.parametrize("failure", ["short", "permission", "space"])
def test_storage_fault_keeps_source_and_allows_retry(tmp_path, monkeypatch, failure):
    src, target = tmp_path / "evidence", tmp_path / "copy"
    src.write_bytes(b"synthetic")
    with monkeypatch.context() as m:
        if failure == "short":
            real = safety.os.fdopen

            class ShortWriter:
                def __init__(self, *args):
                    self.out = real(*args)

                def __enter__(self):
                    return self

                def __exit__(self, *args):
                    self.out.close()

                def write(self, b):
                    return self.out.write(b[:-1])

            m.setattr(safety.os, "fdopen", ShortWriter)
            expected = errno.EIO
        elif failure == "permission":
            def refuse(*args):
                raise PermissionError(errno.EACCES, "simulated denial")

            m.setattr(safety.os, "rename" if safety.IS_WINDOWS else "link", refuse)
            expected = errno.EACCES
        else:
            m.setattr(safety.shutil, "disk_usage", lambda path: SimpleNamespace(free=1))
            expected = errno.ENOSPC
        with pytest.raises(OSError) as error:
            safety.save_result(target, [b"synthetic"], src)
        assert error.value.errno == expected
    assert list(tmp_path.iterdir()) == [src]
    safety.save_result(target, [b"synthetic"], src)
    assert src.read_bytes() == target.read_bytes() == b"synthetic"


def test_early_eof_cannot_publish_a_partial_file(tmp_path, monkeypatch):
    src = tmp_path / "input.bin"
    src.write_bytes(b"test")
    meta = SimpleNamespace(size=9)
    file = SimpleNamespace(info=SimpleNamespace(meta=meta), read_random=lambda off, n: b"" if off else b"test")
    monkeypatch.setattr(disk.pytsk3, "FS_Info", lambda *a, **kw: SimpleNamespace(open_meta=lambda **kw: file))
    dest = tmp_path / "result"
    assert disk.sample_bytes(None, 0, 1) == b"test"
    with pytest.raises(disk.Unread):
        disk.read_file(None, 0, 1)
    with pytest.raises(disk.Unread):
        safety.save_result(dest, disk.pieces(None, 0, 1), src)
    assert list(tmp_path.iterdir()) == [src]


def test_recovery_keeps_a_short_fat_prefix_separate(tmp_path):
    image, manifest = labfactory.build(labfactory.load_recipe("lab-fat-overwrite"), tmp_path)
    img = disk.open_image(image)
    deleted = disk.deleted_with_recoverability(img, OFF)
    errors = []
    results = disk.recover(img, OFF, [d["inode"] for d in deleted], tmp_path / "out", image, errors)
    assert len(results) == len(deleted) == 3
    partials = [r for r in results if r["partial"]]
    assert partials and len(partials) == len(errors)
    for r in partials:
        path = Path(r["out"])
        assert path.name.startswith("partial_") and not path.with_name(path.name[8:]).exists()
        data = path.read_bytes()
        assert 0 < len(data) == r["size"] < r["expected_size"] and r["valid"]["ok"] is False
        assert data == disk.sample_bytes(img, OFF, r["inode"])
        assert hashlib.sha256(data).hexdigest() == r["sha256"]
    assert hashlib.sha256(image.read_bytes()).hexdigest() == manifest["image_sha256"]


def test_competing_output_is_not_replaced(tmp_path):
    src, dst = tmp_path / "src", tmp_path / "result"
    src.write_bytes(b"source")

    def race():
        yield b"result"
        dst.write_bytes(b"prior")

    with pytest.raises(safety.SafetyError):
        safety.save_result(dst, race(), src)
    assert dst.read_bytes() == b"prior"
    assert not list(tmp_path.glob(".dfc-*"))


@pytest.mark.parametrize("kind", ["fat16", "ntfs"])
def test_two_partitions_keep_their_own_extracted_bytes(tmp_path, kind):
    # Two actual file systems with the same directory layout and inode.
    src = tmp_path / "two.img"
    expected = []
    with src.open("xb") as stream:
        for seed in (1, 2):
            originals = {}
            recipe = {"id": f"part{seed}", "fs": kind, "seed": seed, "size_mb": 16, "ops": [
                {"op": "add", "path": "FILE.LNK", "gen": "bin", "size": 4096}]}
            part, manifest = labfactory._build(recipe, tmp_path, originals)
            expected.append(originals[manifest["files"][0]["sha256"]])
            if seed == 2:
                second = stream.tell() + OFF
            stream.write(part.read_bytes())
        stream.seek(446 + 16)
        stream.write(struct.pack("<B3sB3sII", 0, b"", 7 if kind == "ntfs" else 14, b"",
                                 second // 512, (part.stat().st_size - OFF) // 512))
    assert expected[0] != expected[1]
    before = hashlib.sha256(src.read_bytes()).digest()
    cid = services.create_case("two")
    eid, jid = services.add_evidence(cid, src)
    assert jobs.wait(jid)["status"] == "done"
    parent = services.evidence(eid)
    img = disk.open_image(src)
    assert [x["offset"] for x in disk.filesystems(img)["filesystems"] if x["fs"]] == [OFF, second]
    ids, inodes = [], []
    for offset in (OFF, second):
        entry = next(x for x in disk.list_files(img, offset) if x["name"] == "FILE.LNK")
        inodes.append(entry["inode"])
        ids.append(services.derive_evidence(parent, img, offset, entry["inode"], entry["path"],
                                            services.case_dir(cid) / "derived"))
    assert inodes[0] == inodes[1]
    assert [Path(services.evidence(i)["path"]).read_bytes() for i in ids] == expected
    assert hashlib.sha256(src.read_bytes()).digest() == before


def test_deleted_duplicates_are_counted_by_entry_and_use_one_walk(tmp_path, monkeypatch):
    fs = Fat16Image()
    data = b"duplicate" * 500
    timestamp = 1735689600
    for name in ("ONE", "TWO"):
        fs.mkdir(name, timestamp)
        fs.add(f"{name}/COPY.BIN", data, timestamp)
    for name in ("ONE", "TWO"):
        fs.delete(f"{name}/COPY.BIN")
    src = tmp_path / "duplicates.img"
    src.write_bytes(fs.build())
    img = disk.open_image(src)
    walk = disk.walk
    calls = []

    def counted(*args, **kw):
        calls.append(1)
        return walk(*args, **kw)

    monkeypatch.setattr(disk, "walk", counted)
    deleted = disk.block_map(img, OFF)["deleted"]
    assert len(calls) == 1 and len(deleted) == 2
    truth = fs.manifest()["files"]
    for d in deleted:
        original = accuracy._pair({**d, "name": Path(d["path"]).name}, truth)
        assert original["path"].split("/")[1] == d["path"].split("/")[1]
        # FAT stores wall time without a zone. TSK interprets that clock in local time.
        assert time.localtime(d["mtime"])[:6] == time.gmtime(timestamp)[:6]
        assert d["size"] == len(data)
    assert not truth
    files = disk.recover(img, OFF, [d["inode"] for d in deleted], tmp_path / "out", src)
    assert len({f["out"] for f in files}) == 2
    assert all(Path(f["out"]).read_bytes() == data for f in files)


def test_content_requires_known_bytes():
    classify = accuracy._classification
    reference = b"A" * 512 + b"B" * 512
    assert classify(reference, reference, None) == "exact"
    assert classify(reference[:512], reference, True) == "partial"
    assert classify(bytes(1024), reference, True) == "structure_only"
    assert classify(bytes(1024), reference, False) == "unrecoverable"
    assert classify(reference, None, True) == "unverified"


def test_unicode_ntfs_roundtrip(tmp_path):
    name = "한글 자료 Ω 01.bin"
    recipe = {"id": "unicode", "fs": "ntfs", "size_mb": 16, "seed": 42, "ops": [
        {"op": "add", "path": name, "gen": "bin", "size": 5000}]}
    originals = {}
    path, manifest = labfactory._build(recipe, tmp_path, originals)
    img = disk.open_image(path)
    entry = next(e for e in disk.list_files(img, OFF) if e["name"] == name)
    assert entry["path"] == "/" + name and entry["size"] == 5000
    result, = disk.recover(img, OFF, [entry["inode"]], tmp_path / "out", path)
    assert Path(result["out"]).read_bytes() == originals[manifest["files"][0]["sha256"]]
    assert hashlib.sha256(path.read_bytes()).hexdigest() == manifest["image_sha256"]


def test_output_created_at_publication_wins(tmp_path, monkeypatch):
    src, target = tmp_path / "evidence", tmp_path / "output"
    src.write_bytes(b"source")
    operation = "rename" if safety.IS_WINDOWS else "link"
    publish = getattr(safety.os, operation)

    def competing_writer(stage, dst):
        Path(dst).write_bytes(b"other job")
        publish(stage, dst)

    monkeypatch.setattr(safety.os, operation, competing_writer)
    with pytest.raises(safety.SafetyError):
        safety.save_result(target, [b"result"], src)
    assert target.read_bytes() == b"other job" and not list(tmp_path.glob(".dfc-*"))


def test_cancelled_stream_is_absent_and_retry_is_identical(tmp_path):
    src, target = tmp_path / "evidence", tmp_path / "output"
    src.write_bytes(b"reference")

    def cancelled():
        yield b"ref"
        raise jobs.Cancelled()

    with pytest.raises(jobs.Cancelled):
        safety.save_result(target, cancelled(), src)
    assert list(tmp_path.iterdir()) == [src]
    result = safety.save_result(target, [b"ref", b"erence"], src)
    assert result[2] == hashlib.sha256(src.read_bytes()).hexdigest()
    assert target.read_bytes() == src.read_bytes()
    stamp = target.stat().st_mtime_ns
    safety.save_result(target, [b"reference"], src)
    assert target.stat().st_mtime_ns == stamp
