"""Data folders made by the real code of v0.3.1, v0.3.2 and v0.4.0 (from the git tags), opened by this version. The other update test writes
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


@pytest.fixture(scope="module", params=["v0.3.1", "v0.3.2", "v0.4.0"])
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
