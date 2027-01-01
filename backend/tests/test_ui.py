"""The built screens in a real browser. Needs frontend/dist, Node.js and Playwright with Chromium; skipped without them:
`npm install -g playwright && npx playwright install chromium` (nothing of it is needed to use DFC)."""
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import time
from pathlib import Path
from urllib import error, request

import pytest

from dfc import config

NODE = shutil.which("node")


def node_env():
    r = subprocess.run([shutil.which("npm"), "root", "-g"], capture_output=True, text=True) if shutil.which("npm") else None
    paths = [str(config.ROOT / "frontend" / "node_modules"), *([r.stdout.strip()] if r else [])]
    return {**os.environ, "NODE_PATH": os.pathsep.join([*paths, *filter(None, [os.environ.get("NODE_PATH")])])}


@pytest.fixture
def server(tmp_path_factory):
    if not NODE or not (config.ROOT / "frontend" / "dist" / "index.html").exists():
        pytest.skip("needs Node.js and frontend/dist")
    browser = os.environ.get("DFC_TEST_BROWSER", "chromium")
    if browser not in ("chromium", "firefox", "webkit"):
        pytest.fail(f"unknown DFC_TEST_BROWSER: {browser}")
    if subprocess.run([NODE, "-e", f"const p=require('playwright').{browser}.executablePath(); process.exit(require('fs').existsSync(p)?0:1)"],
                      env=node_env(), capture_output=True).returncode:
        pytest.skip(f"needs Playwright with {browser}")
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    home = tmp_path_factory.mktemp("ui")
    env = {**os.environ, "DFC_DATA_DIR": str(home / "data"), "DFC_PORT": str(port), "DFC_HOST": "127.0.0.1"}
    with open(home / "server.log", "wb") as log:
        p = subprocess.Popen([sys.executable, "-m", "dfc", "serve"], cwd=config.ROOT / "backend", env=env, stdout=log, stderr=log)
    url = f"http://127.0.0.1:{port}"
    web = request.build_opener(request.HTTPCookieProcessor())

    def api(path, body=None, method=None):
        r = request.Request(url + path, json.dumps(body).encode() if body is not None else None, {"Content-Type": "application/json"},
                            method=method or ("GET" if body is None else "POST"))
        with web.open(r, timeout=60) as x:
            return json.load(x)
    start = url
    try:
        for _ in range(200):
            try:
                if os.name == "nt":  # there DFC opens only with the address that it prints
                    printed = re.search(r"http://\S+\?key=\S+", (home / "server.log").read_text(encoding="utf-8", errors="replace"))
                    start = printed[0] if printed else url
                    web.open(start, timeout=60).close()
                api("/api/jobs/active")
                break
            except (error.URLError, ConnectionError):
                assert p.poll() is None, (home / "server.log").read_text(encoding="utf-8", errors="replace")
                time.sleep(0.1)
        yield url, start, api, home
    finally:
        p.terminate()
        p.wait(20)


def test_screens_in_a_browser(server):
    url, start, api, home = server

    def job(kind, cid, **params):
        jid = api("/api/jobs", {"kind": kind, "case_id": cid, "params": params})["id"]
        for _ in range(600):
            j = api(f"/api/jobs/{jid}")
            if j["status"] not in ("queued", "running"):
                assert j["status"] == "done", j
                return j["result"]
            time.sleep(0.1)
        raise TimeoutError(kind)
    cid = api("/api/cases", {"name": "화면 시험"})["id"]
    lab = lambda name: job("build_lab", None, recipe=name)["image"]
    disk = api(f"/api/cases/{cid}/evidence", {"path": lab("lab-ntfs-basic")})["id"]
    scenario = api("/api/edu/scenario/s-insider-leak/start", {}, "POST")
    pcap = api(f"/api/cases/{cid}/evidence", {"path": api(f"/api/evidence/{scenario['evidence'][1]}")["path"]})["id"]
    off = next(f["offset"] for f in api(f"/api/evidence/{disk}/fs")["filesystems"] if f["fs"])
    pictures = [[f for f in job(k, cid, evidence_id=disk, **p)["files"] if re.search(r"\.(jpe?g|png|gif|bmp|webp)$", f["out"], re.I)]
                for k, p in (("recover_deleted", {"offset": off}), ("carve", {}))]
    job("artifacts", cid, evidence_id=disk)
    job("timeline", cid, evidence_id=disk)
    found = re.findall(r'\{ id: "(\w+)", group: "\w+".*?(?:href: "#([^"]+)")? \}', (config.ROOT / "frontend/src/areas.ts").read_text(encoding="utf-8"))
    assert len(found) >= 24, found
    e = api(f"/api/evidence/{disk}")
    for _ in range(100):  # its hash is computed in the background
        if e["sha256"]:
            break
        time.sleep(0.1)
        e = api(f"/api/evidence/{disk}")
    setup = {"open": start, "win": os.name == "nt", "case": cid, "disk": disk, "pcap": pcap, "file": e["path"], "fileSha": e["sha256"], "pictures": len(sum(pictures, [])), "carved": len(pictures[1]),
             "events": len(api(f"/api/cases/{cid}/timeline?limit=1000000")), "areas": [a for a, _ in found], "href": {a: h or f"/pro/{a}" for a, h in found}}
    (home / "setup.json").write_text(json.dumps(setup, ensure_ascii=False), encoding="utf-8")
    r = subprocess.run([NODE, str(Path(__file__).with_name("ui_check.cjs")), url, str(home / "setup.json")], capture_output=True, text=True,
                       encoding="utf-8", env=node_env(), timeout=600)
    assert r.returncode == 0, r.stderr[-2000:]
    got = json.loads(r.stdout)
    assert not got["problems"], "\n".join(got["problems"][:40])
    assert got["pages"] == len(found) * 8 and got["facts"]["concepts"] >= 10


@pytest.mark.parametrize("lang", ["ko", "en"])
def test_academy_in_a_browser(server, lang):
    """Each language starts with a new data directory. Only the browser advances the course."""
    from dfc import academy

    def inputs(v):
        def index(field):
            return next(i for i, o in enumerate(field["options"]) if o["id"] == field["answer"])

        if v["type"] == "numbers":
            return [str(f["answer"]) for f in v["fields"]]
        if v["type"] == "pair":
            return [index(f) for f in v["fields"]]
        if v["type"] == "multi":
            return [i for i, o in enumerate(v["options"]) if o["id"] in v["answer"]]
        return [index(v)]

    _, start, api, home = server
    assert api("/api/academy/map")["done"] == 0
    units = {uid: [inputs(k["variants"][0]) for k in u["checks"]] for uid, u in academy.course()[1].items()}
    r = subprocess.run([NODE, str(Path(__file__).with_name("academy_ui.cjs")), start, lang,
                        sys.executable, str(home / "data" / "dfc.sqlite3")],
                       input=json.dumps(units), capture_output=True, text=True, encoding="utf-8", env=node_env(), timeout=300)
    assert r.returncode == 0, r.stdout + r.stderr[-2000:]
    assert api("/api/academy/map")["done"] == 18 and api("/api/academy")["badge"]
    if os.environ.get("DFC_TEST_PRACTICE") == "1":
        for uid, lesson in academy.course()[1].items():
            unit = api(f"/api/academy/units/{uid}")
            if lesson.get("lab"):
                assert api(f"/api/cases/{unit['case']['case_id']}")["kind"] == "training", uid
            if lesson.get("practice"):
                assert unit["practice"]["done"], uid
