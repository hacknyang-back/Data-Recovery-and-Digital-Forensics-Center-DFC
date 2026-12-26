"""3파전: 파티션 찾기와 카빙을 같은 자료, 같은 정답으로 겨룬다.

    python scripts/bench/contest.py small 3000                          작은 이미지 3,000개로 정확도와 '셋이 같은 답인가'
    python scripts/bench/contest.py big data/bench/r1.img --times 5     큰 이미지 하나로 시간과 메모리

후보: old = 태그 v0.5.2의 carve.py 그대로 / python = 지금 저장소의 carve.py / rust = 같은 carve.py에 Rust 모듈. 3파전에서 져서 가지 candidate/rust-scan에만 있다: 다른 곳에서는 건너뛴다.
잰 것마다 새 프로세스에서 돌린다. 앞의 것이 남긴 메모리와 캐시가 뒤의 것을 돕지 않게 하기 위해서이다.
"찬 것"은 재기 전에 Windows/Linux가 기억해 둔 파일 내용을 비우고, "데운 것"은 한 번 다 읽어 둔 뒤에 잰다(이미지가 메모리보다 작을 때).
결과는 화면의 표와 --json 파일."""
import argparse
import json
import os
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "backend"), str(Path(__file__).parent)]
ENGINES = ("old", "python", "rust")
BLOCK = 1 << 16  # 작은 이미지에서 한 번에 읽을 크기: 경계에 걸친 자료가 많이 나오게 작게


def carver(name):
    """후보의 carve 모듈."""
    import importlib.util
    if name == "old":
        src = subprocess.run(["git", "-C", str(ROOT), "show", "v0.5.2:backend/dfc/carve.py"], capture_output=True, check=True).stdout
        spec = importlib.util.spec_from_loader("dfc.carve_v052", loader=None)
        m = importlib.util.module_from_spec(spec)
        m.__package__ = "dfc"
        exec(compile(src, "carve_v052.py", "exec"), m.__dict__)
        return m
    from dfc import carve
    if hasattr(carve, "ENGINE"):  # 가지 candidate/rust-scan에서만
        carve.ENGINE = name
        return carve if name != "rust" or carve.engine() == "rust" else None
    return carve if name == "python" else None


# ---------------- 채점 ----------------
def grade_files(truth, hits, unread=()):
    """정확히 맞힌 것(자리, 크기, 해시), 자리는 맞지만 내용이 다른 것, 못 찾은 것, 정답에 없는 것.
    읽히지 않는 섹터에 걸린 파일은 온전히 찾을 수 없으니 빼고 센다."""
    def lost(f):
        return any(a < f["offset"] + f["size"] and f["offset"] < a + n for a, n in truth["bad"])
    want = {(f["offset"], f["type"]): f for f in truth["files"] if not lost(f)}
    got = {}
    for h in hits:
        for o in (h["offset"], *h.get("copies", ())):
            got[o, h["type"]] = h
    exact = sum(k in got and got[k]["sha256"] == f["sha256"] for k, f in want.items())
    inside = lambda o: any(f["offset"] < o < f["offset"] + f["size"] for f in truth["files"])
    extra = [k for k in got if k not in want and not any((f["offset"], f["type"]) == k for f in truth["files"])]
    sound = [k for k in extra if got[k]["valid"]["ok"]]
    return {"answers": len(want), "exact": exact, "wrong": sum(k in got and got[k]["sha256"] != f["sha256"] for k, f in want.items()),
            "missed": sum(k not in got for k in want), "extra_inside_a_file": sum(inside(o) for o, _ in extra),
            "extra_elsewhere": sum(not inside(o) for o, _ in extra), "extra_called_valid": sum(not inside(o) for o, _ in sound)}


def grade_partitions(truth, found):
    def lost(p):  # 앞 정보와 백업이 모두 읽히지 않는 곳에 있을 수 있다: 섹터 하나라도 걸리면 센 것에서 뺀다
        return any(a < (p["start_lba"] + p["sectors"]) * 512 and p["start_lba"] * 512 < a + n for a, n in truth["bad"])
    want = {(p["start_lba"], p["sectors"], p["fs"]) for p in truth["partitions"] if not lost(p)}
    every = {(p["start_lba"], p["sectors"], p["fs"]) for p in truth["partitions"]}
    got = [(c["start_lba"], c["sectors"], c["fs"]) for c in found]
    return {"answers": len(want), "exact": len(want & set(got)), "missed": len(want - set(got)), "extra": sum(g not in every for g in got)}


def faulty(data, bad):
    """읽는 함수. `bad`에 닿으면 진짜 디스크처럼 오류를 낸다."""
    def read(off, n):
        if any(a < off + n and off < a + m for a, m in bad):
            raise OSError(5, "Input/output error")
        return data[off:off + n]
    return read


def plain(hits):
    return [{k: v for k, v in h.items() if k != "data"} for h in hits]


def small(n, first=0):
    import corpus
    total, differ, silent, crashed = {}, [], {}, {}
    for seed in range(first, first + n):
        img, truth = corpus.small(seed, BLOCK)
        answers = {}
        for name in ENGINES:
            m = carver(name)
            if not m:
                continue
            for what in ("carve", "partitions"):
                sums = total.setdefault(f"{what} {name}", {"images": 0})
                limits, kw = [], {}
                if name != "old":
                    kw = {"limits": limits, "chunk": BLOCK}
                elif what == "carve":
                    kw = {"chunk": BLOCK}
                read = faulty(img, truth["bad"])
                try:
                    r = plain(m.carve(read, len(img), **kw)) if what == "carve" else m.scan_partitions(read, len(img), **kw)
                except OSError:  # 읽기 오류 하나로 작업 전체가 실패한 것
                    crashed[f"{what} {name}"] = crashed.get(f"{what} {name}", 0) + 1
                    continue
                if truth["bad"] and not limits:
                    silent[f"{what} {name}"] = silent.get(f"{what} {name}", 0) + 1
                answers[what, name] = (r, limits)
                sums["images"] += 1
                for k, v in (grade_files if what == "carve" else grade_partitions)(truth, r).items():
                    sums[k] = sums.get(k, 0) + v
        for what in ("carve", "partitions"):
            if (what, "rust") in answers and answers[what, "rust"] != answers[what, "python"]:
                differ.append([what, seed])
    return {"images": n, "first_seed": first, "scores": total, "stopped_by_a_read_error": crashed, "said_nothing_about_unread_places": silent,
            "python_and_rust_differ": differ}


# ---------------- 큰 이미지: 한 번 재기 (새 프로세스에서) ----------------
def usage():
    """(이 프로세스가 쓴 CPU 초, 가장 많이 쓴 메모리 바이트)"""
    if os.name == "nt":
        import ctypes
        from ctypes import wintypes as w

        class Counters(ctypes.Structure):
            _fields_ = [("cb", w.DWORD), ("faults", w.DWORD), *((n, ctypes.c_size_t) for n in ("peak", "now", "a", "b", "c", "d", "pagefile", "peakpagefile"))]
        c = Counters()
        k = ctypes.WinDLL("kernel32")
        k.GetCurrentProcess.restype = w.HANDLE
        ctypes.WinDLL("psapi").GetProcessMemoryInfo(w.HANDLE(k.GetCurrentProcess()), ctypes.byref(c), ctypes.sizeof(c))
        peak = c.peak
    else:
        import resource
        peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * 1024
    t = os.times()
    return t.user + t.system, peak


def forget(path):
    if os.name == "nt":
        from dfc import winplat
        winplat.forget(path)
    else:
        fd = os.open(path, os.O_RDONLY)
        os.posix_fadvise(fd, 0, 0, os.POSIX_FADV_DONTNEED)
        os.close(fd)


def only_cores(n):
    """이 프로세스를 앞의 n개 논리 코어에 묶는다: 코어가 적은 PC를 흉내 낸다."""
    if os.name == "nt":
        import ctypes
        k = ctypes.WinDLL("kernel32")
        k.GetCurrentProcess.restype = ctypes.c_void_p
        k.SetProcessAffinityMask.argtypes = ctypes.c_void_p, ctypes.c_size_t
        assert k.SetProcessAffinityMask(k.GetCurrentProcess(), (1 << n) - 1)
    else:
        os.sched_setaffinity(0, range(n))
    os.cpu_count = lambda: n


def once(name, what, path, warm):
    """한 후보로 한 번. what: read(읽기만) | carve(찾기만) | partitions | save(카빙해서 파일로 쓰기까지)"""
    from dfc import disk, winplat
    winplat.backing_files = lambda p: ([], True)  # 이 PC의 디스크 목록을 묻지 않는다(docs/windows/VERIFICATION.md). 디스크 번호 확인은 그대로 돈다
    if warm:
        with open(path, "rb", buffering=0) as f:
            while f.read(8 << 20):
                pass
    else:
        forget(path)
    m = None if name == "none" else carver(name)
    if name != "none" and not m:
        return None
    cpu0, base = usage()
    t0 = time.perf_counter()
    if what == "read":
        with open(path, "rb", buffering=0) as f:
            b = bytearray(8 << 20)
            while f.readinto(b):
                pass
        out = {}
    else:
        img, waiting = disk.open_image(path), 0.0

        def read(o, n):
            nonlocal waiting
            a = time.perf_counter()
            b = img.read(o, n)
            waiting += time.perf_counter() - a
            return b
        limits = []
        with tempfile.TemporaryDirectory(dir=Path(path).parent) as td:
            if name == "old":
                if what == "carve":
                    r = plain(m.carve(read, img.get_size()))
                elif what == "partitions":
                    r = m.scan_partitions(read, img.get_size(), limits=limits)
                else:
                    r = m.carve_to_dir(path, Path(td) / "out", limits)
            else:
                src, kw = m.source(path) if what != "save" else None, {"chunk": 4 << 20} if name == "rust" else {}  # 저마다 가장 빨랐던 크기
                if what == "carve":
                    r = plain(m.carve(src, src.size, limits=limits, **kw))
                elif what == "partitions":
                    r = m.scan_partitions(src, src.size, limits=limits, **kw)
                else:
                    r = m.carve_to_dir(path, Path(td) / "out", limits, **kw)
            sec = time.perf_counter() - t0
        out = {"found": len(r), "limits": limits, "score": None}
        truth = json.loads(Path(f"{path}.truth.json").read_text(encoding="utf-8"))
        out["score"] = (grade_partitions if what == "partitions" else grade_files)(truth, r)
        if waiting:
            out["reading"] = round(waiting, 3)
    cpu, peak = usage()
    return {"seconds": round(time.perf_counter() - t0 if what == "read" else sec, 3), "cpu": round(cpu - cpu0, 3), "memory_mb": round(peak / 2**20), "start_mb": round(base / 2**20), **out}


def big(path, times, warm, whats, engines, cores=None):
    rows = {}
    jobs = [("none", "read")] + [(e, w) for w in whats for e in engines]
    for turn in range(times):  # 한 후보를 몰아서 재지 않고 돌아가며 잰다: 다른 프로그램이 바쁜 때가 한 후보에만 몰리지 않는다
        for name, what in jobs if turn % 2 == 0 else jobs[::-1]:
            r = subprocess.run([sys.executable, "-X", "utf8", __file__, "once", name, what, str(path), *(["--warm"] * warm), *(["--cores", str(cores)] if cores else [])], capture_output=True, text=True, encoding="utf-8")
            if r.returncode:
                raise SystemExit(r.stderr)
            got = json.loads(r.stdout.splitlines()[-1])
            if got:
                rows.setdefault(f"{what} {name}", []).append(got)
                print(f"{what:10} {name:7} {got['seconds']:8.2f}s CPU {got['cpu']:7.2f}s 메모리 {got['memory_mb']:5}MB {got.get('score') or ''}", flush=True)
    out = {}
    for k, v in rows.items():
        out[k] = {"seconds": statistics.median(x["seconds"] for x in v), "all_seconds": [x["seconds"] for x in v], "cpu": statistics.median(x["cpu"] for x in v),
                  "memory_mb": statistics.median(x["memory_mb"] for x in v), "reading": statistics.median(x["reading"] for x in v) if "reading" in v[0] else None,
                  "score": v[0].get("score"), "limits": v[0].get("limits")}
    print(f"\n{Path(path).name} ({'데운 것' if warm else '찬 것'}), {times}번의 가운데 값")
    for k, v in out.items():
        print(f"{k:18} {v['seconds']:8.2f}s  CPU {v['cpu']:7.2f}s  {v['memory_mb']:5.0f}MB  {v['score'] or ''}")
    return {"image": Path(path).name, "warm": warm, "times": times, "cores": cores or os.cpu_count(), "rows": out}


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="do", required=True)
    s = sub.add_parser("small")
    s.add_argument("n", type=int)
    s.add_argument("--first", type=int, default=0)
    s.add_argument("--json")
    b = sub.add_parser("big")
    b.add_argument("path")
    b.add_argument("--times", type=int, default=5)
    b.add_argument("--warm", action="store_true")
    b.add_argument("--what", default="carve,partitions,save")
    b.add_argument("--engines", default=",".join(ENGINES))
    b.add_argument("--json")
    b.add_argument("--cores", type=int)
    o = sub.add_parser("once")
    o.add_argument("name")
    o.add_argument("what")
    o.add_argument("path")
    o.add_argument("--warm", action="store_true")
    o.add_argument("--cores", type=int)
    a = ap.parse_args()
    if a.do == "once":
        if a.cores:
            only_cores(a.cores)
        print(json.dumps(once(a.name, a.what, a.path, a.warm)))
        sys.exit()
    res = small(a.n, a.first) if a.do == "small" else big(a.path, a.times, a.warm, a.what.split(","), a.engines.split(","), a.cores)
    if a.do == "small":
        print(json.dumps(res, ensure_ascii=False, indent=1))
    if a.json:
        Path(a.json).write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
