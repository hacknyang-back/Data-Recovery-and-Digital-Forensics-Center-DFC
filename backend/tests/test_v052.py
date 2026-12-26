"""What was left open in v0.5.1: a journal that outgrows the database, files that turn up beside the evidence, memory images in several files,
captures and logs made to use up the PC, and who may open DFC and its data folder on Windows. Each was tried on v0.5.1 first."""
import json
import os
import re
import struct
import subprocess
import sys
import tracemalloc
import urllib.error
import urllib.request
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from dfc import api, config, disk, engines, jobs, network, safety, services, winplat
from dfc.artifacts import linux, memory, windows
from test_evidence_untouched import add, case, journal, run
from test_security import server  # noqa: F401 - a fixture

c = TestClient(api.app, base_url="http://127.0.0.1", raise_server_exceptions=False)
windows_only = pytest.mark.skipif(not winplat.IS_WINDOWS, reason="Win32 behaviour")
tshark = pytest.mark.skipif(not engines.detect("tshark")["available"], reason="TShark not installed")


# ---------------- a large journal ----------------
@pytest.mark.parametrize("letter", ["\U0001f63a", "가", "\x01", "y"])
def test_a_journal_is_measured_as_it_is_stored(letter):
    """The table is stored as JSON, where one emoji takes 12 bytes: 256 MB of them were 3 GB, more than the database takes, and the analysis failed."""
    big, limits, room = letter * 100_000, [], 8 << 20
    entries = [{"ts": 1.7e9, "ts_us": 1, "fields": {"MESSAGE": big, "N": str(i)}} for i in range(500)]
    table = linux.shown(entries, limits, room)
    assert len(json.dumps(table)) <= room and len(table) >= 100 and limits
    small = [{"ts": 1.7e9, "ts_us": 1, "fields": {"MESSAGE": letter}} for _ in range(300_000)]  # what stands around the text counts too
    assert len(json.dumps(linux.shown(small, limits, room))) <= room


def test_several_partitions_share_the_room_of_one_analysis(tmp_path, monkeypatch):
    """Four Linux partitions, each with a journal that just fits, were again more than the database takes."""
    img = tmp_path / "ev.dd"
    img.write_bytes(bytes(1 << 20))
    cid = case()
    eid, _ = add(cid, img)
    real, given = linux.shown, []

    def analyze(img, offset, year=None, errors=None, limits=None, room=linux.SHOWN_LIMIT):
        given.append(room)
        return {"auth": [], "packages": [], "journal": real([], limits, room), "assumptions": []}
    monkeypatch.setattr(linux, "analyze", analyze)
    monkeypatch.setattr(disk, "filesystems", lambda i: {"filesystems": [{"fs": "EXT4", "offset": n} for n in range(4)]})
    assert run("artifacts", cid, eid)["status"] == "done"
    assert len(given) == 4 and sum(given) <= linux.SHOWN_LIMIT


# ---------------- DFC's own folder in the evidence ----------------
@windows_only
def test_evidence_that_holds_the_data_folder_is_not_accepted(tmp_path, monkeypatch):
    """DFC only said that its own case records were being written into the evidence, and went on."""
    img = tmp_path / "disk.vhd"
    img.write_bytes(bytes(1 << 20))
    monkeypatch.setattr(winplat, "backing_files", lambda p: ([str(img)] if Path(p) == config.DATA_DIR else [], True))
    cid = case()
    r = c.post(f"/api/cases/{cid}/evidence", json={"path": str(img)})
    assert r.status_code == 403 and "DFC_DATA_DIR" in r.json()["detail"]
    assert c.get(f"/api/cases/{cid}").json()["evidence"] == []
    other = tmp_path / "other.dd"
    other.write_bytes(bytes(1 << 20))
    assert add(cid, other)[1]["status"] == "done"


# ---------------- evidence in several files ----------------
def test_a_file_that_turned_up_later_is_not_read(tmp_path):
    """The check of the hash said "mismatch", and every analysis went on to read the stranger's file as the second half of the disk."""
    first, stranger = tmp_path / "disk.001", tmp_path / "disk.002"
    first.write_bytes(bytes(1 << 20))
    cid = case()
    eid, _ = add(cid, first)
    assert c.get(f"/api/evidence/{eid}/fs").status_code == 200
    stranger.write_bytes(b"y" * (1 << 20))
    for url in ("fs", "files", "deleted", "hex", "blockmap", "triage"):
        r = c.get(f"/api/evidence/{eid}/{url}")
        assert r.status_code == 403 and "disk.002" in r.json()["detail"], url
    for kind, more in (("carve", {}), ("recover_deleted", {"offset": 0}), ("partition_scan", {}), ("artifacts", {}), ("timeline", {}), ("image", {})):
        j = run(kind, cid, eid, **more)
        assert j["status"] == "failed" and "disk.002" in j["message"], (kind, j["message"])
    assert any("disk.002" in h["text"] for h in c.get(f"/api/cases/{cid}/search", params={"q": "zzz"}).json())
    stranger.unlink()
    assert c.get(f"/api/evidence/{eid}/fs").status_code == 200 and run("carve", cid, eid)["status"] == "done"


def test_a_part_that_is_gone_is_said(tmp_path):
    """Without ev.002 the disk was just half as long."""
    for n in "12":
        (tmp_path / f"ev.00{n}").write_bytes(bytes(1 << 20))
    cid = case()
    eid, _ = add(cid, tmp_path / "ev.001")
    (tmp_path / "ev.002").unlink()
    r = c.get(f"/api/evidence/{eid}/fs")
    assert r.status_code == 403 and "ev.002" in r.json()["detail"]


LIME = b"EMiL" + struct.pack("<IQQQ", 1, 0, 0xFFFFF, 0)


def memory_in_parts(folder):
    a, b = folder / "mem.001", folder / "mem.002"
    a.write_bytes((LIME + b"http://first.example/a ").ljust((1 << 20) - 12, b"\0") + b"http://over.")
    b.write_bytes(b"example/border \0" + b"http://second.example/b ".ljust(1 << 20, b"\0"))
    return a, b


def test_a_change_in_the_second_part_of_a_memory_image_is_found(tmp_path):
    first, second = memory_in_parts(tmp_path)
    cid = case()
    eid, _ = add(cid, first)
    assert services.evidence(eid)["kind"] == "memory" and str(second) in services.registered_files()
    assert run("hash_evidence", cid, eid)["result"]["verify"] is True
    second.write_bytes(second.read_bytes()[:-1] + b"x")
    j = run("hash_evidence", cid, eid)
    assert j["result"]["verify"] is False and "mem.002" in j["result"]["limits"][0]


def test_all_parts_of_a_memory_image_are_analysed(tmp_path, monkeypatch):
    """Only mem.001 was searched and given to Volatility, and nothing said so."""
    first, second = memory_in_parts(tmp_path)
    cid, whole, seen = case(), first.read_bytes() + second.read_bytes(), []
    eid, _ = add(cid, first)

    def vol(dump, plugin, timeout=0):
        seen.append(Path(dump).read_bytes() == whole)
        return [], ["vol"], None
    monkeypatch.setattr(memory, "vol", vol)
    real = engines.detect
    monkeypatch.setattr(engines, "detect", lambda e: {**real(e), "available": True} if e == "volatility3" else real(e))
    j = run("artifacts", cid, eid)
    assert j["status"] == "done", j["message"]
    r = j["result"]["memory"]["ioc"]
    assert {u for u, _ in r["urls"]} == {"http://first.example/a", "http://over.example/border", "http://second.example/b"}
    assert r["scanned"] == len(whole) and seen and all(seen)
    left = [p for p in Path(config.DATA_DIR).rglob("*") if p.is_file() and p.stat().st_size == len(whole)]
    assert not left  # the copy for Volatility is gone


def test_memory_registered_before_its_parts_were_looked_for(tmp_path):
    """v0.5.1 noted "no further files" without looking. That is no change of the evidence."""
    from dfc import db
    first, second = memory_in_parts(tmp_path)
    cid = case()
    eid, _ = add(cid, first)
    db.ex("DELETE FROM evidence_parts WHERE evidence_id=?", (eid,))
    db.ex("INSERT INTO evidence_parts(evidence_id, path, size, sha256) VALUES(?,'',0,'')", (eid,))
    assert run("artifacts", cid, eid)["status"] == "done"
    j = run("hash_evidence", cid, eid)
    assert j["result"]["verify"] is True and j["result"]["limits"]  # says that an earlier change cannot be told
    second.unlink()
    assert run("hash_evidence", cid, eid)["result"]["verify"] is False


def test_a_file_beside_a_single_memory_image_later(tmp_path):
    first, second = memory_in_parts(tmp_path)
    kept = second.read_bytes()
    second.unlink()
    cid = case()
    eid, _ = add(cid, first)
    second.write_bytes(kept)
    j = run("artifacts", cid, eid)
    assert j["status"] == "failed" and "mem.002" in j["message"]


# ---------------- files that are made to use up the PC ----------------
def lookups(path, n, name="a.example"):
    network.write_pcap(path, [(1.7e9 + i, network._eth(network._udp(f"10.{i >> 16 & 255}.{i >> 8 & 255}.{i & 255}", "8.8.8.8", 1024 + i % 60000, 53,
                                                                   network.dns_query(name, i & 0xFFFF)))) for i in range(n)])


@tshark
def test_a_capture_is_not_held_in_memory(tmp_path, monkeypatch):
    """Every line of TShark was in memory three times: a capture of some GB took all memory of the PC."""
    lookups(tmp_path / "x.pcap", 20_000, "a" * 60 + ".example")
    monkeypatch.setattr(network, "ROWS", 500, raising=False)
    tracemalloc.start()
    r = network.analyze(tmp_path / "x.pcap")
    peak = tracemalloc.get_traced_memory()[1]
    tracemalloc.stop()
    assert r["packets"] == 20_000 and len(r["dns"]) == 500 and len(r["conversations"]) <= 500
    assert peak < 4 << 20, peak
    assert any("DNS" in x and "500" in x for x in r["limits"]) and any("대화" in x for x in r["limits"])


@tshark
def test_a_capture_that_fits_has_no_limits(tmp_path):
    lookups(tmp_path / "x.pcap", 50)
    r = network.analyze(tmp_path / "x.pcap")
    assert r["limits"] == [] and r["packets"] == len(r["dns"]) == len(r["conversations"]) == 50


@tshark
def test_the_timeline_says_what_a_capture_left_out(tmp_path, monkeypatch):
    lookups(tmp_path / "x.pcap", 50)
    monkeypatch.setattr(network, "ROWS", 20, raising=False)
    cid = case()
    eid, _ = add(cid, tmp_path / "x.pcap")
    assert any("DNS" in x for x in run("timeline", cid, eid)["result"]["limits"])


@pytest.mark.parametrize("kind", ["artifacts", "timeline"])
def test_an_analysis_can_be_stopped(tmp_path, monkeypatch, kind):
    """An image with very many files kept the PC busy, and there was no way to stop it."""
    from dfc import labfactory
    img, _ = labfactory.build(labfactory.load_recipe("lab-fat-basic"), tmp_path)
    cid = case()
    eid, _ = add(cid, img)
    assert jobs.cancellable(kind, {"evidence_id": eid})
    monkeypatch.setattr(jobs.Ctx, "should_stop", lambda self: True)  # "stop" was pressed at once
    assert run(kind, cid, eid)["status"] == "cancelled"


@tshark
def test_the_analysis_of_a_capture_can_be_stopped(tmp_path, monkeypatch):
    lookups(tmp_path / "x.pcap", 50)
    cid = case()
    eid, _ = add(cid, tmp_path / "x.pcap")
    monkeypatch.setattr(jobs.Ctx, "should_stop", lambda self: True)
    assert run("timeline", cid, eid)["status"] == "cancelled"


def test_folders_in_folders_do_not_fill_the_memory(monkeypatch):
    """200,000 folders, each in the one before: every path holds all names above it, terabytes together."""
    import pytsk3

    class Meta:
        type, flags = pytsk3.TSK_FS_META_TYPE_DIR, pytsk3.TSK_FS_META_FLAG_ALLOC

        def __init__(self, n):
            self.addr = n

    class Folder:
        def __init__(self, n):
            self.info = type("I", (), {"meta": Meta(n), "name": type("N", (), {"name": b"x" * 200, "flags": 0})()})()
            self.n = n

        def as_directory(self):
            return [Folder(self.n + 1)]

    class Fs:
        info = type("I", (), {"root_inum": 1})()

        def open_dir(self, inode):
            return [Folder(2)]
    limits, total = [], 0
    for path, _ in disk.walk(Fs(), limits=limits):
        total += len(path)
        assert total < 300 << 20
    assert limits


@pytest.mark.parametrize("kind", ["registry", "evtx"])
def test_a_parser_that_does_not_end_is_ended(tmp_path, monkeypatch, kind):
    """A hive or log that is made to keep its parser busy kept DFC busy for ever."""
    from dfc.artifacts import apart
    f = tmp_path / "x"
    f.write_bytes({"registry": b"regf", "evtx": b"ElfFile\0"}[kind] + bytes(8192))
    cid = case()
    eid, _ = add(cid, f)
    monkeypatch.setattr(apart, "SECONDS", 1)
    monkeypatch.setattr(apart, "WORK", "import time; time.sleep(60)")
    j = run("artifacts", cid, eid)
    assert j["status"] == "failed" and "1" in j["message"] and j["updated"] - j["created"] < 30
    monkeypatch.setattr(apart, "SECONDS", 60)
    assert jobs.cancellable("artifacts", {"evidence_id": eid})
    monkeypatch.setattr(jobs.Ctx, "should_stop", lambda self: True)
    assert run("artifacts", cid, eid)["status"] == "cancelled"


def test_a_parser_cannot_take_all_memory(tmp_path, monkeypatch):
    from dfc.artifacts import apart
    monkeypatch.setattr(apart, "MEMORY", 512 << 20)
    monkeypatch.setattr(apart, "WORK", "b = bytearray(2 << 30); print(len(b))")
    with pytest.raises(RuntimeError, match="512 MB"):
        apart.parse("registry", tmp_path / "x")


def test_parsers_say_why_they_failed(tmp_path):
    f = tmp_path / "x.hve"
    f.write_bytes(b"regf" + bytes(100))
    cid = case()
    eid, _ = add(cid, f)
    j = run("artifacts", cid, eid)
    assert j["status"] == "failed" and re.search(r"\w+(Error|Exception)", j["message"])


# ---------------- Windows: virtual disks, other accounts ----------------
@pytest.mark.parametrize("deep", [False, True], ids=["short path", "beyond 260 characters"])
def test_a_virtual_disk_that_is_not_unpacked_is_named(tmp_path, deep):
    """DFC showed the bytes of the container as if they were the disk in it, and said nothing: "no file system found"."""
    folder = tmp_path / ("a" * 120) / ("b" * 120) if deep else tmp_path / "s"
    folder = Path(winplat.extended(folder)) if winplat.IS_WINDOWS else folder
    os.makedirs(folder)
    text = b'# Disk DescriptorFile\nversion=1\ncreateType="monolithicFlat"\nRW 2048 FLAT "d-flat.vmdk" 0\n'
    (folder / "d-flat.vmdk").write_bytes(bytes(1 << 20))
    foot = (b"conectix" + struct.pack(">IIQ", 2, 0x10000, 512)).ljust(512, b"\0")
    cid = case()
    for name, content, named in (("d.vmdk", text, "VMDK"), ("sparse.vmdk", b"KDMV".ljust(4096, b"\0"), "VMDK"), ("d.vhdx", b"vhdxfile".ljust(4096, b"\0"), "VHDX"),
                                 ("dynamic.vhd", foot + bytes(4096) + foot, "VHD"), ("d.qcow2", b"QFI\xfb".ljust(4096, b"\0"), "QCOW"),
                                 ("fixed.vhd", bytes(1 << 20) + foot, None), ("d.dd", bytes(4096), None)):
        (folder / name).write_bytes(content)
        eid, j = add(cid, folder / name)
        notes = [x["detail"] for x in c.get(f"/api/evidence/{eid}").json()["custody"] if x["action"] == "notice" and "qemu-img" in x["detail"]]
        assert j["status"] == "done" and len(notes) == bool(named) and all(named in n for n in notes), name


@windows_only
def test_dfc_serve_on_windows_wants_the_key(server):  # noqa: F811
    """Every account of the PC could read all cases at 127.0.0.1: Windows does not say who is at the other end, and nothing else was asked."""
    start, port, _ = server
    p = start()
    base = f"http://127.0.0.1:{port}/"
    web = urllib.request.build_opener(urllib.request.ProxyHandler({}), urllib.request.HTTPCookieProcessor())
    with pytest.raises(urllib.error.HTTPError) as x:
        web.open(base + "api/cases", timeout=5)
    assert x.value.code == 401
    key = re.search(re.escape(base) + r"\?key=(\S+)", p.log.read_text(encoding="utf-8"))[1]
    try:
        web.open(base + "?key=" + key, timeout=5)
    except urllib.error.HTTPError as e:  # no user interface built: the key was accepted all the same
        assert e.code == 404
    assert web.open(base + "api/cases", timeout=5).status == 200


def rights(p):
    return subprocess.run(["icacls", str(p)], capture_output=True).stdout


@windows_only
def test_the_portable_data_folder_is_for_this_account_only(tmp_path):
    """The portable folder in C:\\Tools: every account of the PC could read the cases in it."""
    root = tmp_path / "Tools"
    data = root / "DFC-Data"
    (data / "cases").mkdir(parents=True)
    (root / "portable.txt").write_text("")
    (data / "cases" / "old.txt").write_text("old")
    everyone = "*S-1-1-0"
    subprocess.run(["icacls", str(root), "/grant", f"{everyone}:(OI)(CI)M"], check=True, capture_output=True)
    who = subprocess.run(["icacls", str(root)], capture_output=True).stdout.splitlines()[0].split()[-1].split(b":")[0]  # "Everyone" in this language
    assert who in rights(data) and who in rights(data / "cases" / "old.txt")
    env = {**os.environ, "DFC_APP_DIR": str(root), "PYTHONPATH": str(config.ROOT / "backend")}
    env.pop("DFC_DATA_DIR")
    p = subprocess.Popen([sys.executable, "-m", "dfc", "app", "--port", "8791", "--parent-pipe"], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                         stderr=subprocess.DEVNULL, env=env)
    try:
        ready = json.loads(p.stdout.readline())
        assert ready["event"] == "ready" and Path(ready["data_dir"]) == data
        for f in (data, data / "runtime.json", data / "dfc.sqlite3", data / "cases" / "old.txt"):
            assert who not in rights(f), f
        assert who in rights(root)  # only DFC's own folder
        assert (data / "cases" / "old.txt").read_text() == "old"
    finally:
        p.stdin.close()
        p.wait(20)
