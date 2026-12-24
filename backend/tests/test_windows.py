"""Windows platform layer: evidence protection, device identification, paths. Synthetic files only: no test opens a
real disk for reading or writing (the two volume queries below ask Windows for a disk number and read no content)."""
import ctypes
import hashlib
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from dfc import api, config, disk, engines, imaging, jobs, labfactory, safety, services, winplat
from dfc.engines import adapters

WIN = sys.platform == "win32"
windows_only = pytest.mark.skipif(not WIN, reason="Win32 behaviour; the lexical rules are tested on every OS")
c = TestClient(api.app, base_url="http://127.0.0.1", raise_server_exceptions=False)


# ---------------- lexical rules (every OS) ----------------
@pytest.mark.parametrize("p", [
    r"\\.\PhysicalDrive0", r"\\.\physicaldrive12", "//./PhysicalDrive0", r"\\?\PhysicalDrive1", r"\\.\C:", "//./d:",
    r"\\?\Volume{01234567-89ab-cdef-0123-456789abcdef}", r"\\?\GLOBALROOT\Device\Harddisk0\Partition1",
    r"\??\C:", r"\Device\Harddisk0\DR0", r"\\.\CdRom0", r"\\.\pipe\x", "NUL", "nul", r"C:\case\con", r"C:\case\COM1.dd",
    r"C:\case\lpt9 .txt", r"C:\aux\image.dd", "C:/case/prn.img", "CONIN$", "COM\u00b9"])
def test_device_names_are_recognised_from_the_text(p):
    assert winplat.device_path(p)


@pytest.mark.parametrize("p", [
    r"C:\case\usb.dd", r"\\?\C:\case\usb.dd", r"\\server\share\usb.dd", r"\\?\UNC\server\share\usb.dd",
    r"C:\case\console.dd", r"C:\case\com10.dd", r"C:\nullified\x.img", r"D:\증거\사진 백업.E01", "relative.dd"])
def test_ordinary_paths_are_not_devices(p):
    assert not winplat.device_path(p)


def test_streams_and_extended_paths():
    assert winplat.stream_path(r"C:\case\ev.dd:hidden") and winplat.stream_path(r"\\?\C:\case\ev.dd::$DATA")
    assert not winplat.stream_path(r"C:\case\ev.dd") and not winplat.stream_path(r"\\srv\s\ev.dd")
    long = "C:\\" + "\\".join(["folder" * 6] * 9) + "\\ev.dd"
    assert winplat.extended(long) == "\\\\?\\" + long and winplat.strip_extended(winplat.extended(long)) == long
    unc = r"\\srv\share" + "\\x" * 150
    assert winplat.extended(unc).startswith("\\\\?\\UNC\\srv") and winplat.strip_extended(winplat.extended(unc)) == unc


def test_volume_extents_lists_every_disk_of_a_spanned_volume():
    import struct
    ext = lambda n: struct.pack("<IIQQ", n, 0, 1 << 20, 1 << 30)
    buf = struct.pack("<II", 3, 0) + ext(2) + ext(5) + ext(2)
    assert winplat.volume_extents(buf) == [2, 5]
    assert winplat.volume_extents(struct.pack("<II", 2, 0) + ext(1)) == []  # truncated answer = no answer


# ---------------- devices: identification and fail-closed output rule ----------------
_watch = {"to": None}


def _opened_paths(monkeypatch):
    """Every path Python itself opens from now on, whichever module does it (audit hooks stay installed, so one is shared)."""
    if "hook" not in _watch:
        def hook(event, args):
            if _watch["to"] is not None and event in ("open", "winapi.CreateFile", "_winapi.CreateFile") and isinstance(args[0], (str, os.PathLike)):
                _watch["to"].append(str(args[0]))
        sys.addaudithook(hook)
        _watch["hook"] = True
    seen = []
    monkeypatch.setitem(_watch, "to", seen)
    open(os.__file__, "rb").close()  # proves the watch works
    return seen


@windows_only
def test_partition_to_disk_mapping_agrees_between_file_volume_and_drive_letter():
    letter = os.environ["SystemDrive"]
    by_file, by_drive = winplat.disks_of_path(letter + "\\Windows"), winplat.disks_of_device("\\\\.\\" + letter)
    assert by_file and by_file == by_drive
    assert winplat.disks_of_device(r"\\.\PhysicalDrive7") == {7}
    assert safety.disk_of_source(letter + "\\Windows").startswith("PhysicalDrive")


@windows_only
@pytest.mark.parametrize("src, src_disks, out_disks, ok", [
    (r"\\.\PhysicalDrive3", {3}, {0}, True),
    (r"\\.\PhysicalDrive3", {3}, {3}, False),           # another partition of the same disk
    (r"\\.\X:", {2, 3}, {0, 3}, False),                  # spanned volumes that share one disk
    (r"\\.\X:", None, {0}, False),                       # source cannot be identified
    (r"\\.\PhysicalDrive3", {3}, None, False),           # output cannot be identified (share, RAM disk, unplugged)
    (r"\\.\PhysicalDrive3", None, None, False)])
def test_device_output_needs_two_known_and_different_disks(tmp_path, monkeypatch, src, src_disks, out_disks, ok):
    monkeypatch.setattr(winplat, "disks_of_device", lambda p: src_disks and frozenset(src_disks))
    monkeypatch.setattr(winplat, "disks_of_path", lambda p: out_disks and frozenset(out_disks))
    if ok:
        safety.check_output_dir(tmp_path / "out", src)
    else:
        with pytest.raises(safety.SafetyError):
            safety.check_output_dir(tmp_path / "out", src)
        with pytest.raises(safety.SafetyError):
            safety.check_output_file(tmp_path / "out" / "x.dd", src)


@windows_only
@pytest.mark.parametrize("p", [r"\\.\PhysicalDrive0", r"\\.\C:", "//./PhysicalDrive0", r"\\?\GLOBALROOT\Device\Harddisk0\DR0", "NUL"])
def test_real_devices_are_refused_with_the_reason_before_anything_opens_them(p, monkeypatch, tmp_path):
    def boom(*a, **k):
        raise AssertionError("a device was opened")
    monkeypatch.setattr(disk, "open_image", boom)
    monkeypatch.setattr(disk, "image_kind", boom)
    monkeypatch.setattr(adapters, "run", boom)
    opened = _opened_paths(monkeypatch)
    cid = c.post("/api/cases", json={"name": "device"}).json()["id"]
    r = c.post(f"/api/cases/{cid}/evidence", json={"path": p})
    assert r.status_code == 403 and "Windows" in r.json()["detail"]
    assert c.get(f"/api/cases/{cid}").json()["evidence"] == []
    monkeypatch.setattr(adapters, "require", lambda e: {"path": "x.exe"})
    for call in (lambda: adapters.smart(p), lambda: adapters.ddrescue_image(p, tmp_path / "a.dd"),
                 lambda: adapters.ewf_acquire(p, tmp_path / "a")):
        with pytest.raises(safety.SafetyError):
            call()
    assert opened and not [x for x in opened if winplat.device_path(x)], opened  # nothing in this process opened a device
    s = c.get("/api/system").json()
    assert s["platform"] == "windows" and s["real_devices"]["enabled"] is False and s["real_devices"]["reason"]["ko"]


@windows_only
def test_engines_run_without_elevation_or_console():
    env = engines.tool_env()
    assert env["__COMPAT_LAYER"] == "RunAsInvoker"  # no UAC prompt, no way to reach a raw disk
    assert engines.which("definitely-not-there") is None


@windows_only
def test_current_folder_is_never_searched_for_engines(tmp_path, monkeypatch):
    (tmp_path / "foremost.exe").write_bytes(b"MZ planted")
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("PATH", ".;;" + os.environ["SystemRoot"])
    assert engines.which("foremost") is None


# ---------------- output targets ----------------
@pytest.fixture
def ev(tmp_path):
    p = tmp_path / "evidence.img"
    p.write_bytes(os.urandom(4096))
    before = (hashlib.sha256(p.read_bytes()).hexdigest(), p.stat().st_mtime_ns, p.stat().st_size)
    yield p
    assert (hashlib.sha256(p.read_bytes()).hexdigest(), p.stat().st_mtime_ns, p.stat().st_size) == before


def _junction(link, target):
    import _winapi
    _winapi.CreateJunction(str(target), str(link))


@windows_only
def test_outputs_that_would_reach_the_evidence_are_refused(ev, tmp_path):
    os.link(ev, tmp_path / "hard.dd")
    _junction(tmp_path / "same", tmp_path)
    short = ctypes.create_unicode_buffer(600)
    ctypes.windll.kernel32.GetShortPathNameW(str(ev), short, 600)
    targets = [ev, tmp_path / "EVIDENCE.IMG", f"{tmp_path}\\.\\x\\..\\evidence.img", "\\\\?\\" + str(ev), str(ev) + ".",
               str(ev) + " ", str(ev) + ":stream", str(ev) + "::$DATA", tmp_path / "hard.dd",
               tmp_path / "same" / "evidence.img", short.value, str(ev).replace("\\", "/")]
    for t in targets:
        with pytest.raises(safety.SafetyError):
            safety.check_output_file(t, ev)
        with pytest.raises(safety.SafetyError):
            imaging.image(imaging.SimulatedBadReader(ev, []), Path(t), ev)
    for t in (r"\\.\PhysicalDrive9", r"\\.\C:", "NUL", tmp_path / "con.dd", tmp_path / "COM1"):
        with pytest.raises(safety.SafetyError):
            safety.check_output_file(t, ev)
    os.rmdir(tmp_path / "same")


@windows_only
def test_output_folder_rules(ev, tmp_path):
    for d in (ev, ev / "x", str(ev).upper(), str(ev) + ":d", r"\\.\C:\x"):
        with pytest.raises(safety.SafetyError):
            safety.check_output_dir(d, ev)
    free = next(f"{x}:\\out" for x in "ZYXWVUTSRQPONML" if not os.path.exists(f"{x}:\\"))
    with pytest.raises(safety.SafetyError):  # unplugged drive: cannot be checked, so it is refused
        safety.check_output_dir(free, ev)
    assert safety.check_output_dir(tmp_path / "new" / "deep", ev) == (tmp_path / "new" / "deep").resolve()


@windows_only
def test_reparse_points_are_seen_and_not_written_through(ev, tmp_path, monkeypatch):
    _junction(tmp_path / "j", tmp_path)
    assert winplat.is_reparse(tmp_path / "j") and not winplat.is_reparse(ev)
    with pytest.raises(safety.SafetyError):
        safety.check_output_file(tmp_path / "j", ev)
    os.rmdir(tmp_path / "j")
    # A file symlink needs a privilege most accounts lack; its marker is the same reparse attribute.
    target = tmp_path / "link.dd"
    target.write_bytes(b"")
    monkeypatch.setattr(winplat, "is_reparse", lambda p: Path(p) == target)
    with pytest.raises(safety.SafetyError):
        safety.check_output_file(target, ev)


@windows_only
def test_cleaning_temp_folders_never_follows_a_junction_into_evidence(ev, tmp_path, monkeypatch):
    """TestDisk gets a junction to the evidence folder. If DFC dies in between, the next start cleans <data>/tmp."""
    from dfc import appserver
    data = tmp_path / "data"
    (data / "tmp" / "old").mkdir(parents=True)
    _junction(data / "tmp" / "old" / "d", tmp_path)
    monkeypatch.setattr(config, "DATA_DIR", data)
    for k in ("TMP", "TEMP", "TMPDIR"):
        monkeypatch.setenv(k, "x")
    import tempfile
    monkeypatch.setattr(tempfile, "tempdir", None)
    appserver._private_temp()
    assert list((data / "tmp").iterdir()) == [] and ev.exists() and tempfile.gettempdir() == str(data / "tmp")
    link = tmp_path / "again"
    adapters.link_folder(link, tmp_path)
    assert (link / ev.name).exists()
    adapters.unlink_folder(link)
    assert not link.exists() and ev.exists()


@windows_only
def test_evidence_through_a_junction_is_stored_under_its_real_path(tmp_path):
    real = tmp_path / "실제 폴더"
    real.mkdir()
    (real / "usb.dd").write_bytes(b"\0" * 2048)
    _junction(tmp_path / "alias", real)
    p = safety.source_path(tmp_path / "alias" / "USB.DD")
    assert p == (real / "usb.dd").resolve()
    with pytest.raises(safety.SafetyError):  # and an output through the alias still meets the same file
        safety.check_output_file(tmp_path / "alias" / "usb.dd", p)
    os.rmdir(tmp_path / "alias")


@windows_only
@pytest.mark.parametrize("name, want", [
    ("CON", "_CON"), ("nul.txt", "_nul.txt"), ("a:b*c?.jpg", "a_b_c_.jpg"), ("trail. . ", "trail"), ("사진 1월.jpg", "사진 1월.jpg"),
    ("..\\..\\evil.exe", "_.._evil.exe"), ("x" * 400 + ".jpg", None)])
def test_recovered_names_are_made_safe_for_windows(tmp_path, name, want):
    p = safety.safe_join(tmp_path, name)
    assert p.parent == tmp_path.resolve() and len(str(p)) <= winplat.MAX_PLAIN
    if want:
        assert p.name == want
    else:
        assert p.suffix == ".jpg"
    p.write_bytes(b"ok")
    assert p.read_bytes() == b"ok" and [x.name for x in tmp_path.iterdir()] == [p.name]


# ---------------- whole flow on awkward paths ----------------
def _flow(cid, path):
    r = c.post(f"/api/cases/{cid}/evidence", json={"path": str(path)})
    assert r.status_code == 200, r.text
    r = r.json()
    j = jobs.wait(r["hash_job"])
    assert j["status"] == "done", j
    return r["id"]


@pytest.fixture(scope="module")
def lab(tmp_path_factory):
    return labfactory.build(labfactory.load_recipe("lab-fat-basic"), tmp_path_factory.mktemp("lab"))


def _awkward(kind, base):
    if kind == "korean":
        return base / "홍길동 사건" / "증거 사본 (1)" / "유에스비 #1 100%.dd"
    if kind == "symbols":
        return base / "a&b;c 'd' [e] {f} $(g)" / "ev !^~`,.dd"
    return base.joinpath(*["아주 긴 폴더 이름 " + "가" * 30] * 7) / "usb.dd"  # beyond MAX_PATH


@pytest.mark.parametrize("kind", ["korean", "symbols", "long"])
def test_full_flow_on_awkward_paths(kind, lab, tmp_path):
    src, m = lab
    p = _awkward(kind, tmp_path)
    os.makedirs(winplat.extended(p.parent) if WIN else p.parent)
    real = Path(winplat.extended(p)) if WIN else p
    real.write_bytes(src.read_bytes())
    if kind == "long":
        assert len(str(p)) > 260
    cid = c.post("/api/cases", json={"name": "경로 시험"}).json()["id"]
    eid = _flow(cid, p)
    fs = c.get(f"/api/evidence/{eid}/fs").json()["filesystems"][0]
    dl = c.get(f"/api/evidence/{eid}/deleted?offset={fs['offset']}").json()
    assert dl
    j = jobs.wait(c.post("/api/jobs", json={"kind": "recover_deleted", "case_id": cid,
                                            "params": {"evidence_id": eid, "offset": fs["offset"]}}).json()["id"])
    assert j["status"] == "done", j
    truth = {f["sha256"] for f in m["files"] if f["deleted"] and f["expected"] == "recoverable"}
    assert truth <= {f["sha256"] for f in j["result"]["files"]}
    missing = []
    for eng in ("dfc", "ddrescue", "e01"):
        need = {"ddrescue": "ddrescue", "e01": "ewf_tools"}.get(eng)
        if need and not engines.detect(need)["available"]:
            missing.append(need)
            continue
        j = jobs.wait(c.post("/api/jobs", json={"kind": "image", "case_id": cid, "params": {
            "evidence_id": eid, "engine": eng, "dest": str(config.DATA_DIR / "cases" / str(cid) / "images" / f"{eng}.dd")}}).json()["id"])
        assert j["status"] == "done", (eng, j)
        if eng == "e01":
            assert j["result"]["md5_match"] is True, j
        else:
            assert j["result"]["sha256"] == m["image_sha256"]
    for what, params in (("carve", {"engine": "photorec", "types": ["jpg", "png", "pdf"]}), ("partition_scan", {}), ("timeline", {})):
        if what == "carve" and not engines.detect("photorec")["available"]:
            missing.append("photorec")
            continue
        j = jobs.wait(c.post("/api/jobs", json={"kind": what, "case_id": cid, "params": {"evidence_id": eid, **params}}).json()["id"])
        assert j["status"] == "done", (what, j)
        if what == "partition_scan" and engines.detect("testdisk")["available"]:
            assert not any("error" in t for t in j["result"]["testdisk"]), j["result"]["testdisk"]
    bm = c.get(f"/api/evidence/{eid}/blockmap?offset={fs['offset']}").json()
    if engines.which("blkls"):
        assert bm["source"].startswith("TSK blkls"), bm["source"]
    j = jobs.wait(c.post(f"/api/evidence/{eid}/verify").json()["job"])
    assert j["result"]["verify"] is True
    assert hashlib.sha256(real.read_bytes()).hexdigest() == m["image_sha256"]
    if missing:  # everything else above passed, but this must not count as a full pass
        pytest.skip("not checked, engine missing: " + ", ".join(missing))


@pytest.mark.parametrize("rid", ["lab-fat32-lfn", "lab-ntfs-basic", "lab-linux-server"])
def test_labs_are_identical_when_the_data_folder_has_spaces_and_korean(rid, tmp_path, monkeypatch):
    """The portable package runs wherever the ZIP was extracted; the generators' tools get paths below that folder."""
    import tempfile
    if not engines.detect({"lab-fat32-lfn": "mtools", "lab-ntfs-basic": "ntfsprogs"}.get(rid, "debugfs"))["available"]:
        pytest.skip("lab tools not installed")
    recipe = labfactory.load_recipe(rid)
    (tmp_path / "a").mkdir()
    plain = labfactory.build(recipe, tmp_path / "a")[1]["image_sha256"]
    odd = tmp_path / "홍길동 자료 (1) & 'x'"
    (odd / "tmp").mkdir(parents=True)
    monkeypatch.setattr(tempfile, "tempdir", str(odd / "tmp"))
    assert labfactory.build(recipe, odd)[1]["image_sha256"] == plain


# ---------------- evidence that misbehaves ----------------
@windows_only
def test_locked_readonly_missing_and_quoted_evidence(tmp_path):
    cid = c.post("/api/cases", json={"name": "상태"}).json()["id"]
    p = tmp_path / "locked.dd"
    p.write_bytes(b"\1" * 4096)
    k = winplat.k32
    h = k.CreateFileW(str(p), 0x80000000, 0, None, 3, 0, None)  # GENERIC_READ, share nothing
    try:
        r = c.post(f"/api/cases/{cid}/evidence", json={"path": str(p)})
        assert r.status_code == 403 and "in use" in r.json()["detail"]
    finally:
        k.CloseHandle(h)
    os.chmod(p, 0o444)  # read-only attribute: fine for evidence
    _flow(cid, f'"{p}"')  # Explorer's "Copy as path" puts quotes around it
    os.chmod(p, 0o666)
    assert c.post(f"/api/cases/{cid}/evidence", json={"path": str(tmp_path / "none.dd")}).status_code == 404
    assert c.post(f"/api/cases/{cid}/evidence", json={"path": str(tmp_path)}).status_code == 400
    assert c.post(f"/api/cases/{cid}/evidence", json={"path": ""}).status_code == 400
    assert c.post(f"/api/cases/{cid}/evidence", json={"path": str(p) + ":ads"}).status_code == 403


@windows_only
def test_evidence_is_not_locked_or_touched_by_analysis(lab, tmp_path):
    src, m = lab
    p = tmp_path / "usb.dd"
    p.write_bytes(src.read_bytes())
    st = p.stat()
    cid = c.post("/api/cases", json={"name": "handles"}).json()["id"]
    eid = _flow(cid, p)
    c.get(f"/api/evidence/{eid}/hex?offset=0"), c.get(f"/api/evidence/{eid}/fs")
    assert (p.stat().st_mtime_ns, p.stat().st_size) == (st.st_mtime_ns, st.st_size)
    import gc
    gc.collect()
    p.rename(tmp_path / "moved.dd")  # a leaked handle would make Windows refuse this
    j = jobs.wait(c.post(f"/api/evidence/{eid}/verify").json()["job"])
    assert j["status"] == "failed"  # disconnected source: reported, not shown as a match
    assert c.get(f"/api/evidence/{eid}").json()["verify_ok"] is None


# ---------------- web surface ----------------
@windows_only
@pytest.mark.parametrize("url", [
    "/%5C%5C127.0.0.1%5Cshare%5Cx", "/assets/%5C%5C127.0.0.1%5Cshare%5Cx", "///127.0.0.1/share/x", "/C:/Windows/win.ini",
    "/assets/C:%5CWindows%5Cwin.ini", "/api/files?path=%5C%5C127.0.0.1%5Cshare%5Cx", "/api/files?path=//127.0.0.1/share/x",
    "/api/files?path=%5C%5C.%5CC:", "/api/files?path=C:%5CWindows%5Cwin.ini"])
def test_no_url_makes_windows_open_a_share_or_leave_the_folder(url, monkeypatch):
    seen = []
    real_resolve = Path.resolve
    monkeypatch.setattr(Path, "resolve", lambda self, strict=False: (seen.append(str(self)), real_resolve(self, strict))[1])
    r = c.get(url)
    assert b"[fonts]" not in r.content and r.status_code in (200, 400, 403, 404)
    assert not [s for s in seen if s.startswith(("\\\\", "//", "C:\\Windows"))], seen  # stayed inside the UI folder


@windows_only
def test_case_output_is_served_and_the_rest_is_not():
    cid = c.post("/api/cases", json={"name": "files"}).json()["id"]
    f = services.case_dir(cid) / "recovered" / "결과.txt"
    f.parent.mkdir(parents=True)
    f.write_text("ok", encoding="utf-8")
    assert c.get("/api/files", params={"path": str(f)}).text == "ok"
    assert c.get("/api/files", params={"path": str(f).upper()}).status_code in (200, 403)
    assert c.get("/api/files", params={"path": str(f.parent / ".." / ".." / ".." / ".." / "dfc.sqlite3")}).status_code == 403
    assert c.get("/api/files", params={"path": str(f) + ":x"}).status_code == 403


# ---------------- process: one instance, port fallback, clean stop, crash ----------------
def _app(data, *extra, **kw):
    env = {**os.environ, "DFC_DATA_DIR": str(data), "PYTHONPATH": str(config.ROOT / "backend")}
    return subprocess.Popen([sys.executable, "-m", "dfc", "app", *extra], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                            stderr=subprocess.DEVNULL, env=env, **kw)


def _line(p):
    import json
    return json.loads(p.stdout.readline())


def _browser():
    """Like the window: opens the address with the key once, then keeps the cookie."""
    import http.cookiejar
    import urllib.request
    return urllib.request.build_opener(urllib.request.ProxyHandler({}), urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))


def _status(opener, url, **headers):
    import urllib.error
    import urllib.request
    try:
        return opener.open(urllib.request.Request(url, headers=headers), timeout=10).status
    except urllib.error.HTTPError as x:
        return x.code


def test_app_host_lifecycle(tmp_path):
    import json
    import urllib.request
    data = tmp_path / "데이터"
    a = _app(data, "--port", "8795", "--parent-pipe")
    try:
        ra = _line(a)
        assert ra["event"] == "ready"
        b = _app(data, "--port", "8795")
        rb = _line(b)
        assert (rb["event"], rb["url"], b.wait(20)) == ("already-running", ra["url"], 3)
        o = _app(tmp_path / "other", "--port", "8795", "--parent-pipe")  # other data folder, same port
        ro = _line(o)
        assert ro["event"] == "ready" and ro["url"] != ra["url"]
        o.stdin.close()
        assert o.wait(20) == 0
        base = ra["url"].split("?")[0]
        web = _browser()
        # another account or program on this PC knows the port but not the key
        assert _status(web, base + "api/system") == _status(web, base + "api/cases", Cookie="dfc_8795=guess") == 401
        assert _status(web, base + "?key=wrong") == 403 and _status(web, base + "api/system") == 401
        assert _status(web, ra["url"]) == 200
        s = json.loads(web.open(base + "api/system").read())
        assert s["data_dir"] == str(data.resolve())
        assert json.loads(web.open(base + "api/jobs/active").read()) == {"active": 0}
        assert _status(web, base + "api/system", Origin="http://127.0.0.1:5760") == 403  # the dev UI's origin
        assert _status(web, base + "api/system", Origin=base.rstrip("/")) == 200
        log = (data / "logs" / "dfc.log").read_text(encoding="utf-8")
        assert "key=" not in log and ra["url"].split("key=")[1] not in log
        a.kill()  # crash
        a.wait(20)
        again = _app(data, "--port", "8795", "--parent-pipe")  # the lock and port are free again, state is kept
        r2 = _line(again)
        assert r2["event"] == "ready"
        again.stdin.close()  # owner gone: the backend stops by itself
        assert again.wait(20) == 0
        assert not (data / "runtime.json").exists()
    finally:
        for p in (a,):
            p.poll() is None and p.kill()


def _dfc(data, *args):
    env = {**os.environ, "DFC_DATA_DIR": str(data), "PYTHONPATH": str(config.ROOT / "backend")}
    return subprocess.run([sys.executable, "-m", "dfc", *args], capture_output=True, text=True, encoding="utf-8", env=env, timeout=60)


def test_stop_command_ends_a_window_owned_backend_cleanly(tmp_path):
    """The thread that waits for the owner's pipe must not abort the interpreter on the way out."""
    a = _app(tmp_path / "d", "--port", "8797", "--parent-pipe")
    try:
        assert _line(a)["event"] == "ready"
        shown = _dfc(tmp_path / "d", "status").stdout
        assert '"running": true' in shown and "token" not in shown and "key=" not in shown
        assert _dfc(tmp_path / "d", "stop").stdout.strip() == "stopped"
        assert a.wait(20) == 0
    finally:
        a.poll() is None and a.kill()


def test_stop_never_talks_to_a_stranger_on_the_old_port(tmp_path):
    """After a crash runtime.json still names a port; whoever listens there now must not receive the token."""
    import json
    import socket
    d = tmp_path / "d"
    d.mkdir()
    (d / "dfc.lock").write_bytes(b"")
    s = socket.create_server(("127.0.0.1", 0))
    s.settimeout(1)
    (d / "runtime.json").write_text(json.dumps({"url": f"http://127.0.0.1:{s.getsockname()[1]}/", "pid": 1, "token": "secret"}), encoding="utf-8")
    assert _dfc(d, "stop").stdout.strip() == "not-running"
    with pytest.raises(TimeoutError):
        s.accept()
    s.close()


def test_a_backend_that_cannot_start_says_why(tmp_path):
    """A windowed program has no console: the reason has to reach the window and the log."""
    code = ("import sys; sys.modules['pytsk3'] = None; from dfc import appserver; sys.exit(appserver.main(8798))")
    env = {**os.environ, "DFC_DATA_DIR": str(tmp_path / "d"), "PYTHONPATH": str(config.ROOT / "backend")}
    p = subprocess.run([sys.executable, "-c", code], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, env=env, timeout=60)
    import json
    said = json.loads(p.stdout)
    assert p.returncode == 4 and said["event"] == "error" and "pytsk3" in said["message"]
    log = (tmp_path / "d" / "logs" / "dfc.log").read_text(encoding="utf-8")
    assert "could not start" in log and "Traceback" in log
    assert not (tmp_path / "d" / "runtime.json").exists()


@windows_only
def test_engine_processes_die_with_the_backend(tmp_path):
    code = ("import subprocess,sys,time; from dfc import winplat; assert winplat.own_process_tree();"
            "p=subprocess.Popen([sys.executable,'-c','import time; time.sleep(120)']); print(p.pid, flush=True); time.sleep(120)")
    env = {**os.environ, "PYTHONPATH": str(config.ROOT / "backend")}
    p = subprocess.Popen([sys.executable, "-c", code], stdout=subprocess.PIPE, env=env)
    child = int(p.stdout.readline())
    k = ctypes.WinDLL("kernel32")
    h = k.OpenProcess(0x00100000, False, child)  # SYNCHRONIZE
    assert h
    p.kill()
    try:
        assert k.WaitForSingleObject(h, 5000) == 0
    finally:
        k.CloseHandle(h)


def test_save_failure_is_reported_and_leaves_evidence_alone(lab, tmp_path, monkeypatch):
    """A full or failing output disk ends the job as failed with the reason; the source stays as it was."""
    src, m = lab
    cid = c.post("/api/cases", json={"name": "저장 실패"}).json()["id"]
    eid = _flow(cid, src)

    def full(self, data):
        raise OSError(28, "No space left on device")
    monkeypatch.setattr(Path, "write_bytes", full)
    j = jobs.wait(c.post("/api/jobs", json={"kind": "carve", "case_id": cid, "params": {"evidence_id": eid}}).json()["id"])
    monkeypatch.undo()
    assert j["status"] == "failed" and "No space" in j["message"]
    assert hashlib.sha256(src.read_bytes()).hexdigest() == m["image_sha256"]


# ---------------- what Windows still has in memory ----------------
@windows_only
def test_reading_from_the_disk_gives_exactly_what_was_asked_for(tmp_path):
    p, data = tmp_path / "증거 e.img", os.urandom(100_123)
    p.write_bytes(data)
    reader = imaging.FileReader(p)
    reader.pread(0, 10)
    for at, n in ((0, 512), (511, 2), (4095, 4098), (99_840, 512), (100_000, 512), (200_000, 512)):
        assert winplat.read_from_disk(reader.fileno(), at, n) == data[at:at + n]
    assert reader.pread(10, 5) == data[10:15]
    gone = reader.fileno()
    reader.close()
    with pytest.raises(OSError):
        winplat.read_from_disk(gone, 0, 512)
    winplat.forget(p)
    winplat.forget(tmp_path / "missing")
    assert p.read_bytes() == data


@windows_only
@pytest.mark.parametrize("answer, ends", [("gone", "stopped"), ("cannot be asked", "done")])
def test_a_source_that_is_gone_goes_on_answering_from_memory(tmp_path, monkeypatch, answer, ends):
    """An image file on a USB disk that is pulled out: Windows can still have in memory what was read before. That looked like a disk
    that is there, and the rest was marked as bad sectors of a finished copy. (test_linux.py does this with a real loop device.)"""
    src = tmp_path / "src.img"
    src.write_bytes(os.urandom(3 << 20))
    real, gone = winplat.read_from_disk, threading.Event()

    def from_disk(fd, at, n):
        if gone.is_set():
            if answer == "gone":
                raise OSError(5, "device not connected")
            return None
        return real(fd, at, n)
    monkeypatch.setattr(winplat, "read_from_disk", from_disk)

    class Pulled(imaging.FileReader):
        def pread(self, off, n):
            if off + n > 1 << 20:  # never read before: only the disk could tell
                gone.set()
                raise OSError(5, "device not connected")
            return super().pread(off, n)  # from memory
    out = tmp_path / "o.dd"
    if ends == "done":  # nobody can tell: as before, and the missing end is reported
        assert imaging.image(Pulled(src), out, src)["unread_end"] == 2 << 20
        return
    with pytest.raises(OSError, match="no longer answers"):
        imaging.image(Pulled(src), out, src)
    gone.clear()
    r = imaging.image(imaging.FileReader(src), out, src)
    assert r["bad_bytes"] == 0 and r["sha256"] == hashlib.sha256(src.read_bytes()).hexdigest()


@windows_only
def test_the_hash_of_a_copy_is_read_from_the_disk(tmp_path, monkeypatch):
    """Not from memory, where the data is fine even when the output disk lost it."""
    src, seen, real = tmp_path / "src.img", [], winplat.forget
    src.write_bytes(os.urandom(200_000))
    monkeypatch.setattr(winplat, "forget", lambda p: (seen.append(Path(p).name), real(p)))
    imaging.image(imaging.FileReader(src), tmp_path / "a.dd", src)
    assert seen[-1] == "a.dd"
    seen.clear()
    imaging._compare(imaging.FileReader(src), tmp_path / "a.dd", [(0, 4096)], lambda part: None)
    imaging.to_disk(tmp_path / "a.dd")
    assert seen == ["a.dd"] * 2
    if engines.detect("ddrescue")["available"]:
        adapters.ddrescue_image(src, tmp_path / "b.dd")
        assert "b.dd" in seen


@windows_only
@pytest.mark.parametrize("name, beside", [("disk{1}.img", "disk1.img"), ("usb[1].img", "usb1.img"), ("kim's {a,b}.img", "kims a.img")])
@pytest.mark.parametrize("engine", ["ddrescue", "e01"])
def test_an_engine_opens_the_file_that_was_named_and_not_its_neighbour(tmp_path, engine, name, beside):
    """Cygwin programs took {1} and [1] for patterns: another disk was copied, and evidence beside the output was overwritten."""
    if not engines.detect("ddrescue" if engine == "ddrescue" else "ewf_tools")["available"]:
        pytest.skip(f"{engine} not installed")
    src, other = tmp_path / name, tmp_path / beside
    src.write_bytes(os.urandom(200 * 512))
    other.write_bytes(os.urandom(200 * 512))
    want = hashlib.sha256(src.read_bytes()).hexdigest()
    out, evidence = tmp_path / "out", tmp_path / "out" / f"{Path(beside).stem}.dd"
    out.mkdir()
    evidence.write_bytes(b"evidence")
    if engine == "ddrescue":
        adapters.ddrescue_image(src, out / f"{Path(name).stem}.dd")
        assert hashlib.sha256((out / f"{Path(name).stem}.dd").read_bytes()).hexdigest() == want
    else:
        e01, *_ = adapters.ewf_acquire(src, out / Path(name).stem, description='the "red {1,2}" stick\\')
        assert Path(e01).name == f"{Path(name).stem}.E01" and adapters.ewf_verify(e01)[0]["ok"]
        img = disk.open_image(e01)
        assert hashlib.sha256(img.read(0, img.get_size())).hexdigest() == want
        img.close()
    assert evidence.read_bytes() == b"evidence" and len(list(out.iterdir())) <= 4  # the copy, its notes and the evidence


@windows_only
def test_a_part_that_another_program_has_locked_is_no_bad_sector(tmp_path):
    import msvcrt
    src, out = tmp_path / "src.img", tmp_path / "o.dd"
    src.write_bytes(os.urandom(400_000))
    with open(src, "r+b") as other:
        other.seek(200_000)
        msvcrt.locking(other.fileno(), msvcrt.LK_NBLCK, 1000)
        reader = imaging.FileReader(src)
        with pytest.raises(PermissionError, match="has locked"):
            imaging.image(reader, out, src)
        reader.close()
        other.seek(200_000)
        msvcrt.locking(other.fileno(), msvcrt.LK_UNLCK, 1000)
    r = imaging.image(imaging.FileReader(src), out, src)
    assert r["bad_bytes"] == 0 and r["sha256"] == hashlib.sha256(src.read_bytes()).hexdigest()


@windows_only
def test_the_open_file_is_asked_and_not_what_is_at_its_path_now(tmp_path):
    for name in "ab":
        (tmp_path / name).mkdir()
        (tmp_path / name / "src.img").write_bytes(name.encode() * 5000)
    way = tmp_path / "way"
    winplat.junction(way, tmp_path / "a")
    reader = imaging.FileReader(way / "src.img")
    os.rmdir(way)
    winplat.junction(way, tmp_path / "b")
    assert (way / "src.img").read_bytes()[:3] == b"bbb" and winplat.read_from_disk(reader.fileno(), 512, 3) == b"aaa"
    reader.close()
    os.rmdir(way)


@windows_only
@pytest.mark.parametrize("error", [23, 27, 30, 1117], ids=["CRC", "sector not found", "read fault", "I/O device"])
def test_a_bad_sector_is_skipped_whatever_python_calls_the_error(tmp_path, monkeypatch, error):
    """Windows' C library makes "permission denied" of a bad sector (error 23, 27, 30): the copy must go on behind it."""
    src, real_read = tmp_path / "src.img", winplat.read_from_disk
    src.write_bytes(os.urandom(300_000))
    bad = range(100_352, 100_352 + 1024)

    def fail():
        raise ctypes.WinError(error) if error > 1000 else PermissionError(13, "Permission denied")

    class Damaged(imaging.FileReader):
        def pread(self, off, n):
            return fail() if off < bad.stop and off + n > bad.start else super().pread(off, n)

    def from_disk(fd, at, n):
        if at < bad.stop and at + n > bad.start:
            raise ctypes.WinError(error)
        return real_read(fd, at, n)
    monkeypatch.setattr(winplat, "read_from_disk", from_disk)
    r = imaging.image(Damaged(src), tmp_path / "o.dd", src)
    assert r["status"] == "done" and r["bad_bytes"] == 1024 and r["bad_sectors"] == [[196, 2]]


@windows_only
def test_a_progress_map_that_is_open_elsewhere_is_never_half_written(tmp_path, monkeypatch):
    src, out = tmp_path / "src.img", tmp_path / "o.dd"
    src.write_bytes(os.urandom(300_000))
    monkeypatch.setattr(time, "sleep", lambda s: None)
    monkeypatch.setattr(imaging, "SAVE_EVERY", 0)

    class Watched(imaging.FileReader):
        viewer = None

        def pread(self, off, n):
            if off >= 131_072 and not self.viewer:
                self.viewer = open(tmp_path / "o.dd.map.json", "rb")  # without the right to replace it
            return super().pread(off, n)
    reader = Watched(src)
    with pytest.raises(PermissionError):
        imaging.image(reader, out, src)
    kept = reader.viewer.read()
    reader.viewer.close()
    assert out.read_bytes() == src.read_bytes()  # it went on for as long as there was something to copy
    assert (tmp_path / "o.dd.map.json").read_bytes() == kept and __import__("json").loads(kept)["map"]
    r = imaging.image(imaging.FileReader(src), out, src)
    assert r["sha256"] == hashlib.sha256(src.read_bytes()).hexdigest()
