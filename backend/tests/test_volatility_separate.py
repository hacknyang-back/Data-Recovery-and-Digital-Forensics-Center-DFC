"""Volatility 3 is not in the Windows package. Without it only the process analysis is missing, and says so."""
import hashlib
import io
import re
import sys
import zipfile

import pytest
from fastapi.testclient import TestClient

from dfc import __main__ as cli
from dfc import api, config, engines, jobs, winplat
from dfc.artifacts import memory
from dfc.engines import volatility

c = TestClient(api.app, base_url="http://127.0.0.1", raise_server_exceptions=False)
windows_only = pytest.mark.skipif(not winplat.IS_WINDOWS, reason="the package is for Windows")


@pytest.fixture
def without(monkeypatch):
    """As in the package: `import volatility3` finds nothing."""
    for m in [m for m in sys.modules if m.split(".")[0] == "volatility3"]:
        monkeypatch.delitem(sys.modules, m)
    monkeypatch.setitem(sys.modules, "volatility3", None)
    engines.detect.cache_clear()
    yield
    engines.detect.cache_clear()


def test_the_package_leaves_it_out_and_keeps_what_it_needs():
    lock = (config.ROOT / "packaging/windows/requirements.lock").read_text(encoding="ascii")
    names = re.findall(r"^([\w.-]+)==", lock, re.M)
    assert "volatility3" not in names and "pefile" in names  # pefile is its only requirement
    wanted = re.findall(r"^([\w.-]+)==(\S+)", (config.ROOT / "backend/requirements.txt").read_text(encoding="utf-8"), re.M)
    assert ("volatility3", volatility.VERSION) in wanted  # a source checkout and the separate download use the same version
    assert {n.lower() for n, _ in wanted} - {n.lower() for n in names} <= {"volatility3", "pytest", "httpx"}


def test_only_the_process_analysis_is_missing(without, tmp_path):
    dump = tmp_path / "ram.mem"
    dump.write_bytes(b"\0" * 5000 + b"http://evil.example/payload\0 198.51.100.7 \0" + b"\0" * 5000)
    cid = c.post("/api/cases", json={"name": "memory"}).json()["id"]
    r = c.post(f"/api/cases/{cid}/evidence", json={"path": str(dump)}).json()
    jobs.wait(r["hash_job"])
    j = jobs.wait(c.post("/api/jobs", json={"kind": "artifacts", "case_id": cid, "params": {"evidence_id": r["id"], "os": "windows"}}).json()["id"])
    m = j["result"]["memory"]
    assert j["status"] == "done" and j["gaps"] == 1 and "준비되지 않아" in j["result"]["limits"][0]
    assert m["missing"] == "Volatility 3" and m["results"] == {"hidden": None, "tree": []}  # not "0 processes"
    assert m["ioc"]["urls"] == [["http://evil.example/payload", 1]] and [x["ip"] for x in m["ioc"]["ipv4"]] == ["198.51.100.7"]
    listed = {e["id"]: e for e in c.get("/api/system").json()["engines"]}
    assert not listed["volatility3"]["available"] and listed["sleuthkit"]["available"] and listed["yara"]["available"]
    if winplat.IS_WINDOWS:
        assert listed["volatility3"]["separate"] and "dfc.cmd volatility" in listed["volatility3"]["install"]


def test_nothing_is_downloaded_before_the_licence_is_accepted(without, monkeypatch, capsys):
    monkeypatch.setattr(volatility, "fetch", lambda: pytest.fail("downloaded"))
    monkeypatch.setattr(sys, "argv", ["dfc", "volatility"])
    cli.main()
    said = capsys.readouterr().out
    assert volatility.LICENSE in said and "--accept-license" in said


def served(monkeypatch, data):
    monkeypatch.setattr(volatility.urllib.request, "urlopen", lambda url, timeout: io.BytesIO(data))


def test_only_the_published_file_is_used(monkeypatch, tmp_path):
    monkeypatch.setattr(config, "DATA_DIR", tmp_path)
    served(monkeypatch, b"another file")
    with pytest.raises(ValueError, match="SHA-256"):
        volatility.fetch()
    assert not list(tmp_path.rglob("*"))


@windows_only
def test_the_fetched_copy_is_found_and_run(without, monkeypatch, tmp_path):
    """A stand-in with the same layout: found by the engine list, and started from the data folder in a process of its own."""
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        z.writestr("volatility3/__init__.py", "")
        z.writestr("volatility3/cli.py", "import json, sys\ndef main():\n    print(json.dumps([{'argv': sys.argv, 'from': __file__}]))\n")
        z.writestr(f"volatility3-{volatility.VERSION}.dist-info/METADATA", f"Metadata-Version: 2.1\nName: volatility3\nVersion: {volatility.VERSION}\n")
    monkeypatch.setattr(config, "DATA_DIR", tmp_path / "자료 폴더")
    monkeypatch.setattr(volatility, "SHA256", hashlib.sha256(b.getvalue()).hexdigest())
    monkeypatch.setattr(sys, "path", [p for p in sys.path if "site-packages" not in p])
    served(monkeypatch, b.getvalue())
    assert not engines.detect("volatility3")["available"]
    at = volatility.fetch()
    assert at == volatility.fetch() and at.is_dir() and not at.with_name(at.name + ".new").exists()
    monkeypatch.delitem(sys.modules, "volatility3")
    engines.detect.cache_clear()
    info = engines.detect("volatility3")
    assert info["available"] and info["version"] == volatility.VERSION
    monkeypatch.setattr(memory.sys, "executable", sys.base_prefix + "\\python.exe")  # a Python that has no volatility3 of its own
    dump = tmp_path / "x.mem"
    dump.write_bytes(b"x")
    rows, _, err = memory.vol(dump, "windows.pslist")
    assert err is None and rows[0]["from"].startswith(str(at)) and rows[0]["argv"][-1] == "windows.pslist"
