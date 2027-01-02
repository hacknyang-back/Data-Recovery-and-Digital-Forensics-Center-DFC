"""Opt-in Windows soak. Needs project Playwright, psutil, built UI and TestDisk. Creates its own FAT16 and data folder."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import psutil

from windows_files import digest, make

clock = time.monotonic


def log(**values):
    print(json.dumps(dict(wall=round(time.time(), 3), t=round(clock() - started, 3), **values)), flush=True)


def session(home, image, duration, browser):
    before = clock()
    env = dict(os.environ, DFC_DATA_DIR=str(home), DFC_DATASETS_DIR=str(home / "datasets"))
    if continuous:
        scratch = home / "tmp"
        scratch.mkdir(parents=True, exist_ok=True)
        env.update(TMP=str(scratch), TEMP=str(scratch), TMPDIR=str(scratch))
    app = subprocess.Popen([sys.executable, "-m", "dfc", "app", "--parent-pipe", "--port", "0"], env=env,
                           stdin=subprocess.PIPE, stdout=subprocess.PIPE)
    try:
        ready = json.loads(app.stdout.readline())
        assert ready["event"] == "ready"
        p = psutil.Process(ready["pid"])
        log(pid=p.pid, ready_ms=round((clock() - before) * 1000), handles=p.num_handles(), rss=p.memory_info().rss)
        p.cpu_percent()
        with subprocess.Popen(["node", str(Path(__file__).with_suffix(".cjs"))], stdin=subprocess.PIPE) as driver:
            driver.stdin.write(json.dumps(dict(url=ready["url"], image=str(image), seconds=duration, engine=browser)).encode())
            driver.stdin.close()
            last = clock()
            while driver.poll() is None:
                try:
                    driver.wait(timeout=1)
                except subprocess.TimeoutExpired:
                    pass
                now = clock()
                children = p.children(recursive=True)
                def rss(procs):
                    size = 0
                    for proc in procs:
                        try:
                            size += proc.memory_info().rss
                        except psutil.NoSuchProcess:
                            pass
                    return size
                web = [driver.pid] if driver.poll() is None else []
                try:
                    web_rss = rss(psutil.Process(web[0]).children(recursive=True)) if web else 0
                except psutil.NoSuchProcess:
                    web_rss = 0
                log(gap=round(now - last, 3), cpu=p.cpu_percent(), rss=p.memory_info().rss, handles=p.num_handles(),
                    engines=len(children), child_rss=rss(children), browser_rss=web_rss,
                    tmp=sum(f.is_file() for f in (home / "tmp").rglob("*")))
                last = now
            assert driver.returncode == 0
        if continuous:
            assert p.is_running()
            log(pid=p.pid, browser_closed=True, handles=p.num_handles(), rss=p.memory_info().rss,
                peak=p.memory_info().peak_wset)
        drain = clock()
        while children := p.children(recursive=True):
            assert clock() - drain < 15, "engine still running after 15 seconds"
            time.sleep(0.1)
        log(pid=p.pid, drain_ms=round((clock() - drain) * 1000), handles=p.num_handles(), rss=p.memory_info().rss)
    finally:
        app.stdin.close()
        assert app.wait(timeout=30) == 0
    log(stopped=True, storage=sum(f.stat().st_size for f in home.rglob("*") if f.is_file()))


if __name__ == "__main__":
    continuous = os.environ.get("DFC_TEST_CONTINUOUS") == "1"
    duration = int(sys.argv[1])
    browser = sys.argv[2] if len(sys.argv) > 2 else "chromium"
    with tempfile.TemporaryDirectory(prefix="dfc-soak-") as folder:
        root = Path(folder)
        assert root.drive.lower() == "c:" and shutil.disk_usage(root).free >= 15 << 30
        image = root / "practice.img"
        large_list = os.environ.get("DFC_TEST_LIST") == "1"
        make(image, 100000 if large_list else 1000)
        expected = digest(image)
        started = clock()
        if continuous:
            assert browser == "chromium" and not large_list and os.environ.get("DFC_TEST_STARTUP") != "1"
            session(root / "work", image, duration, browser)
            assert digest(image) == expected
            log(completed=True, sha256=expected)
            sys.exit()
        if large_list:
            session(root / "work", image, 0, browser)
            assert digest(image) == expected
            log(completed=True, sha256=expected)
            sys.exit()
        if os.environ.get("DFC_TEST_STARTUP") == "1":
            for _ in range(3):
                session(root / "work", image, 0, browser)
                assert digest(image) == expected
            sys.exit()
        while True:
            session(root / "work", image, min(300, max(1, duration - (clock() - started))), browser)
            assert digest(image) == expected
            if clock() - started >= duration:
                break
        log(completed=True, sha256=expected)
