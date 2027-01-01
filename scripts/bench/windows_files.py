"""Synthetic directory and block map benchmark. Run with PYTHONPATH pointing at the version under test."""
import gc
import hashlib
import json
import shutil
import statistics
import sys
import time
from pathlib import Path

from dfc import disk
from dfc.labfactory.fat16 import Fat16Image

OFF = 1 << 20


def make(path, count):
    fs = Fat16Image(size_mb=64, spc=16)
    ts = 1735689600
    # Up to 400 directories. Keep the first 1,000 files nonempty, the rest test directory scale.
    for n in range(0, count, 250):
        fs.mkdir(f"D{n:06}", ts)
    for i in range(count):
        name = f"D{i // 250 * 250:06}/F{i:06}.BIN"
        fs.add(name, i.to_bytes(4, "little") * 256 if i < 1000 else b"", ts)
    for i in range(100):
        fs.delete(f"D000000/F{i:06}.BIN")
    with path.open("xb") as out:
        out.write(fs.build())


def digest(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def measure(path, count):
    before = digest(path)
    times = {}
    answers = {}

    def run(label, call):
        start = time.perf_counter()
        result = call()
        times.setdefault(label, []).append(round((time.perf_counter() - start) * 1000, 2))
        return result

    for _ in range(3):
        gc.collect()
        img = disk.open_image(path)
        rows = run("list", lambda: disk.list_files(img, OFF))
        assert sum(r["name"].endswith(".BIN") for r in rows) == count
        run("sort", lambda: sorted(rows, key=lambda r: r["path"]))
        run("search", lambda: [r for r in rows if "0001" in r["path"].lower()])
        del rows
        blocks = run("map", lambda: disk.block_map(img, OFF))
        assert len(blocks["deleted"]) == 100
        fingerprint = hashlib.sha256(json.dumps(blocks, sort_keys=True).encode()).hexdigest()
        assert answers.setdefault("map", fingerprint) == fingerprint
        del blocks, img
    assert before == digest(path)
    print(json.dumps(dict(files=count, sha256=before, answers=answers, ms=times,
                          median={k: statistics.median(v) for k, v in times.items()})), flush=True)


if __name__ == "__main__":
    root = Path(sys.argv[1]).resolve()
    root.mkdir(exist_ok=True)
    for count in (1000, 10000, 100000):
        if shutil.disk_usage(root).free < 15 << 30:
            raise SystemExit("Low disk space")
        path = root / f"files-{count}.img"
        if not path.exists():
            make(path, count)
        measure(path, count)
