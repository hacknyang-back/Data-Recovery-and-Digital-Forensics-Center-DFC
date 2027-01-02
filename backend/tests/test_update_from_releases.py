"""Data folders made by the real code of v0.3.1, v0.3.2, v0.4.0 and v0.6.0 (from the git tags), opened by this version. The other update test writes
such files by hand. Skipped where the tags are not there, as in the Windows package."""
import hashlib
import io
import json
import os
import sqlite3
import subprocess
import sys
import tarfile
from pathlib import Path

import pytest

from dfc import config, labfactory

SIZE = 4 << 20


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def run(backend, what, setup, data, home):
    f = home / f"{what}.json"
    f.write_text(json.dumps(setup, ensure_ascii=False), encoding="utf-8")
    r = subprocess.run([sys.executable, "-X", "utf8", str(Path(__file__).with_name("old_release.py")), str(backend), what, str(f)], capture_output=True,
                       text=True, encoding="utf-8", timeout=300, env={**os.environ, "DFC_DATA_DIR": str(data), "PYTHONDONTWRITEBYTECODE": "1"})
    assert r.returncode == 0, r.stderr[-3000:]
    return json.loads(r.stdout.splitlines()[-1])


@pytest.fixture(scope="module", params=["v0.3.1", "v0.3.2", "v0.4.0", "v0.6.0"])
def old(request, tmp_path_factory):
    try:
        tar = subprocess.run(["git", "-C", str(config.ROOT), "archive", request.param, "backend", "content"], capture_output=True)
    except FileNotFoundError:
        pytest.skip("needs git")
    if tar.returncode:
        pytest.skip(f"needs the git tag {request.param}")
    home = tmp_path_factory.mktemp("old")
    with tarfile.open(fileobj=io.BytesIO(tar.stdout)) as t:
        t.extractall(home / "code", filter="data")
    data, sources = home / "data", {"lab": labfactory.build(labfactory.load_recipe("lab-fat-basic"), home)[0]}
    for name in ("finished", "stopped", "exchanged", "crashed"):
        sources[name] = str(home / f"{name}.img")
        Path(sources[name]).write_bytes(os.urandom(SIZE))
    made = run(home / "code" / "backend", "make", {"sources": {k: str(v) for k, v in sources.items()}, "linux_only": request.param < "v0.4"}, data, home)
    assert made["version"] == request.param[1:]
    return home, data, sources, made


def test_a_case_of_an_old_release_opens_and_its_copies_go_on(old):
    home, data, sources, made = old
    ev, images = made["evidence"], data / "cases" / str(made["case"]) / "images"
    before = {k: sha(p) for k, p in sources.items()}
    rows = lambda: sqlite3.connect(data / "dfc.sqlite3").execute("SELECT id, kind, params, result FROM jobs ORDER BY id").fetchall()
    jobs = rows()
    files = {p.name: sha(p) for p in images.iterdir()}
    assert {f"ev{ev[n]}.dd" for n in ("finished", "stopped", "exchanged", "crashed")} <= set(files)

    seen = run(config.ROOT / "backend", "read", made, data, home)  # looking at it changes nothing
    assert seen["version"] == config.VERSION and seen["notes"] == ["메모 note"] and seen["timeline"] > 5 and seen["artifacts"] and seen["report"] > 2000
    assert {seen["evidence"][str(ev[k])]["sha256"] for k in ev} == set(before.values())
    assert sorted(s for k, s in seen["jobs"].values() if k == "image")[-1] == "interrupted"  # the one that the power cut ended
    assert rows() == jobs and {p.name: sha(p) for p in images.iterdir()} == files

    Path(sources["exchanged"]).write_bytes(os.urandom(SIZE))  # another disk of the same size at the same place
    got = run(config.ROOT / "backend", "copy", made, data, home)
    for name in ("finished", "stopped", "crashed"):
        assert got[name]["status"] == "done", got[name]
        r = got[name]["result"]
        assert r["sha256"] == before[name] == sha(r["dest"]) and r["source_match"] is True and not r["limits"], (name, r)
    for name in ("finished", "stopped"):  # in the same file
        assert Path(got[name]["result"]["dest"]).name == f"ev{ev[name]}.dd"
    assert files[f"ev{ev['finished']}.dd"] == sha(images / f"ev{ev['finished']}.dd")
    mixed = got["exchanged"]
    assert sha(images / f"ev{ev['exchanged']}.dd") == files[f"ev{ev['exchanged']}.dd"]  # never a mix of two disks
    assert mixed["status"] == "failed" or mixed["result"]["source_match"] is False and mixed["result"]["limits"], mixed
    assert all(sha(sources[k]) == before[k] for k in ("lab", "finished", "stopped", "crashed"))


STUDY = """
import json, sys
from fastapi.testclient import TestClient
from dfc import api, config, db, jobs
c = TestClient(api.app, base_url="http://127.0.0.1")
if sys.argv[1] == "study":
    st = c.post("/api/edu/practice/p-partition/start").json()
    c.post("/api/edu/practice/p-partition/grade", json={"start_lba": 2048, "case_id": st["case_id"]})
    c.post("/api/edu/scenario/s-insider-leak/start")
    c.post("/api/edu/scenario/s-insider-leak/grade", json={"answers": {"q2": {"answer": "files.exfil-drop.example", "evidence": ["ev-pcap"]}}})
    c.post("/api/edu/assessment/grade", json={"answers": {}})
    for r in db.q("SELECT id FROM jobs"):  # the hashes of the new evidence
        jobs.wait(r["id"])
rows = [list(r.values()) for t in ("cases", "evidence", "jobs", "progress") for r in db.q(f"SELECT * FROM {t} ORDER BY id")]
print(json.dumps({"version": config.VERSION, "rows": rows, "progress": c.get("/api/edu/progress").json(), "course": c.get("/api/academy").json()}))
"""


def test_the_results_of_060_stay_and_open_no_lesson(tmp_path):
    """What was learned with v0.6.0 is kept as it was; the course starts at its first unit all the same."""
    tar = subprocess.run(["git", "-C", str(config.ROOT), "archive", "v0.6.0", "backend", "content"], capture_output=True)
    if tar.returncode:
        pytest.skip("needs the git tag v0.6.0")
    with tarfile.open(fileobj=io.BytesIO(tar.stdout)) as t:
        t.extractall(tmp_path / "code", filter="data")
    (tmp_path / "study.py").write_text(STUDY, encoding="utf-8")

    def go(backend, what):
        env = {**os.environ, "DFC_DATA_DIR": str(tmp_path / "data"), "PYTHONPATH": str(backend), "PYTHONDONTWRITEBYTECODE": "1"}
        r = subprocess.run([sys.executable, "-X", "utf8", str(tmp_path / "study.py"), what], cwd=backend, capture_output=True, text=True, encoding="utf-8", timeout=300, env=env)
        assert r.returncode == 0, r.stderr[-3000:]
        return json.loads(r.stdout.splitlines()[-1])
    then, now = go(tmp_path / "code" / "backend", "study"), go(config.ROOT / "backend", "look")
    assert then["version"] == "0.6.0" and now["version"] == config.VERSION and len(then["rows"]) > 6
    assert now["rows"] == then["rows"] == go(config.ROOT / "backend", "look")["rows"]  # opened twice, nothing was rewritten
    best = lambda d: {(r["item"], r["kind"]): r["best"] for r in d["progress"]["items"]}
    assert best(now) == best(then) and best(now)["p-partition", "practice"] == 1.0
    assert next(r for r in now["progress"]["items"] if r["item"] == "s-insider-leak")["old"]  # it answered the older questions
    assert now["course"]["now"]["id"] == "u01" and now["course"]["rank"]["id"] == "r1" and now["course"]["stage"]["done"] == 0
