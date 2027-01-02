"""Compare two backends against one dense synthetic file per size. Never consumes an existing image."""
import hashlib
import json
import os
import random
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from windows_files import digest

MIB = 1 << 20


def trial(path, expected):
    import psutil
    from dfc import carve, disk

    proc = psutil.Process()
    carve.WORKERS = min(3, carve.WORKERS)
    results = []
    for iteration in range(3):
        img = disk.open_image(path)
        ms = {}

        def run(key, call):
            start = time.perf_counter()
            answer = call()
            ms[key] = round((time.perf_counter() - start) * 1000, 2)
            return answer

        info = run("partition_table", lambda: disk.filesystems(img))
        assert info["filesystems"][0]["offset"] == MIB
        limits = []
        parts = run("scan", lambda: carve.scan_partitions(img.read, img.get_size(), limits))
        assert not limits and any(p["offset"] == MIB for p in parts)
        hits = run("carve", lambda: [(h["offset"], h["size"], h["sha256"]) for h in
                                     carve.carve(img.read, img.get_size(), limits=limits)])
        assert hits and not limits
        rows = run("grade", lambda: disk.deleted_with_recoverability(img, MIB))
        selected = [d["inode"] for d in rows if d["grade"] == "A"]
        with tempfile.TemporaryDirectory(dir=path.parent) as dest:
            saved = run("recover", lambda: disk.recover(img, MIB, selected, Path(dest), path))
            assert saved and all(digest(f["out"]) == f["sha256"] for f in saved)
        assert run("verify", lambda: digest(path)) == expected
        answers = [parts, hits, rows, [(f["path"], f["size"], f["sha256"]) for f in saved]]
        key = hashlib.sha256(json.dumps(answers, sort_keys=True).encode()).hexdigest()
        del img
        results.append(dict(ms=ms, answer=key, carved=len(hits), saved=len(saved), handles=proc.num_handles(),
                            peak=proc.memory_info().peak_wset))
    print(json.dumps(results))


def compare(base, current, size, folder):
    from dfc import labfactory

    free = shutil.disk_usage(folder).free
    if folder.drive.lower() != "c:" or free < (15 << 30) + size * MIB:
        raise SystemExit("Insufficient free space on C:")
    with tempfile.TemporaryDirectory(dir=folder) as td:
        src, _ = labfactory.build(labfactory.load_recipe("lab-fat-basic"), td)
        rng = random.Random(7301)
        # The FAT partition is at the beginning. The unpartitioned remainder is fully written pseudorandom data.
        with src.open("ab") as out:
            while out.tell() < size * MIB:
                out.write(rng.randbytes(min(4 * MIB, size * MIB - out.tell())))
        expected = digest(src)
        print(json.dumps(dict(mib=size, free=free, sha256=expected)), flush=True)
        keys = set()
        for label, backend in [("base", base), ("current", current)]:
            env = dict(os.environ, PYTHONPATH=os.pathsep.join([str(backend), str(current.parent / "tools/metrics")]))
            result = json.loads(subprocess.check_output([sys.executable, __file__, "--trial", str(src), expected], env=env))
            keys.update(r["answer"] for r in result)
            stats = {key: [round(fn([r["ms"][key] for r in result]), 2) for fn in (statistics.median, statistics.pstdev)]
                     for key in result[0]["ms"]}
            print(json.dumps(dict(version=label, mib=size, runs=result, median_sd=stats)), flush=True)
        assert len(keys) == 1 and digest(src) == expected


if __name__ == "__main__":
    if sys.argv[1] == "--trial":
        trial(Path(sys.argv[2]), sys.argv[3])
    else:
        for size in (100, 1024, 4096, 8192):
            compare(Path(sys.argv[1]).resolve(), Path(__file__).resolve().parents[2] / "backend", size,
                    Path(tempfile.gettempdir()).resolve())
