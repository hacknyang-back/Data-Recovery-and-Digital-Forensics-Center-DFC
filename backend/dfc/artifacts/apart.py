"""Parsers of other projects, each file of evidence in a process of its own. A hive or log that was made to keep its parser busy for ever, or to
take all memory of the PC, ends with that process: DFC goes on and says why there is no result."""
import json
import subprocess
import tempfile
import time
from pathlib import Path

from .. import config, engines, jobs, winplat

SECONDS = 1800
MEMORY = 4 << 30
RESULT = 600 << 20  # the database takes 1 GB
START = "import sys; sys.path.insert(0, sys.argv[1]); from dfc import winplat; from dfc.artifacts import apart; winplat.limit_memory(int(sys.argv[2])); winplat.end_with_parent(); "
WORK = "apart.work(*sys.argv[3:])"


def parse(kind, path):
    """The result of windows.<kind>(path). RuntimeError with the reason when there is none."""
    with tempfile.TemporaryDirectory(prefix="dfc-") as td:
        out, err = Path(td) / "out", Path(td) / "err"
        env = {**engines.tool_env(), "TMPDIR": td, "TEMP": td, "TMP": td}
        cmd = [winplat.python_worker(env), "-P", "-X", "utf8", "-c", START + WORK, str(config.ROOT / "backend"), str(MEMORY), kind, str(path)]
        with open(out, "wb") as o, open(err, "wb") as e:
            p = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=o, stderr=e, env=env, creationflags=subprocess.CREATE_NO_WINDOW if engines.IS_WINDOWS else 0)
        try:
            end, wait = time.monotonic() + SECONDS, 0.02
            while p.poll() is None:
                jobs.stop_here()
                if time.monotonic() > end:
                    raise RuntimeError(f"{SECONDS // 60}분({SECONDS}초) 안에 끝나지 않아 멈췄습니다. 분석을 방해하려고 만든 파일일 수 있습니다 / stopped after {SECONDS} seconds: the "
                                       "file may have been made to keep its parser busy")
                time.sleep(wait)
                wait = min(0.3, wait * 1.5)
        finally:
            if p.poll() is None:
                p.kill()
            p.wait()
        with err.open("rb") as stream:
            stream.seek(max(0, err.stat().st_size - 20_000))
            said = stream.read().decode("utf-8", "replace").strip().splitlines()
        if p.returncode:
            why = said[-1][:500] if said else f"exit {p.returncode}"
            if why.startswith("MemoryError") or not said:
                why = (f"메모리를 {MEMORY >> 20} MB 넘게 쓰려고 해서 멈췄습니다. 분석을 방해하려고 만든 파일일 수 있습니다 / stopped, it wanted more than {MEMORY >> 20} MB of memory: "
                       f"the file may have been made to use up the PC ({why})")
            raise RuntimeError(why)
        if out.stat().st_size > RESULT:
            raise RuntimeError(f"결과가 {RESULT >> 20} MB를 넘어 저장할 수 없습니다 / the result is larger than {RESULT >> 20} MB and cannot be stored")
        return json.loads(out.read_bytes())


def work(kind, path):
    """In the new process."""
    import sys
    from . import windows
    r = {"registry": windows.registry, "evtx": windows.evtx}[kind](path)
    sys.stdout.reconfigure(encoding="utf-8")
    json.dump(r, sys.stdout, default=str)
