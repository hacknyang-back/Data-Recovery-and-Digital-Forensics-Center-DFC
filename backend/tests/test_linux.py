"""Linux behaviour behind the shared code: which disk a path is on, read-only engines, file names, lab tools, loop devices."""
import hashlib
import json
import os
import shutil
import stat
import subprocess
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from dfc import api, config, disk, engines, jobs, labfactory, safety, services
from dfc.engines import adapters
from dfc.labfactory import multifs

if os.name == "nt":
    pytest.skip("Linux behaviour", allow_module_level=True)

c = TestClient(api.app, base_url="http://127.0.0.1", raise_server_exceptions=False)
READONLY = Path(engines.__file__).with_name("readonly.py")


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def landlock():
    import ctypes
    return ctypes.CDLL(None, use_errno=True).syscall(444, None, 0, 1) >= 1


# ---------------- which physical disk is under a path ----------------
@pytest.fixture
def sysfs(tmp_path, monkeypatch):
    """A PC with two disks. sda: sda1 is btrfs together with sdb1, sda2 holds LVM (dm-0). loop0 is an image file on sda1."""
    root = tmp_path / "sys"
    dev = root / "devices"

    def disk_dir(name, *parts):
        for d in (name, *(f"{name}/{p}" for p in parts)):
            (dev / d).mkdir(parents=True)
        for p in parts:
            (dev / name / p / "partition").write_text("1")
    disk_dir("sda", "sda1", "sda2")
    disk_dir("sdb", "sdb1")
    disk_dir("sdc")
    disk_dir("dm-0")
    disk_dir("loop0")
    (dev / "dm-0" / "slaves").mkdir()
    (dev / "dm-0" / "slaves" / "sda2").symlink_to(dev / "sda" / "sda2")
    (dev / "loop0" / "loop").mkdir()
    (dev / "loop0" / "loop" / "backing_file").write_text("/mnt/btrfs/disk.img\n")
    by_number = root / "dev" / "block"
    by_number.mkdir(parents=True)
    numbers = {"sda": (8, 0), "sda/sda1": (8, 1), "sda/sda2": (8, 2), "sdb": (8, 16), "sdb/sdb1": (8, 17), "sdc": (8, 32),
               "dm-0": (252, 0), "loop0": (7, 0)}
    for name, (a, b) in numbers.items():
        (by_number / f"{a}:{b}").symlink_to(dev / name)
    pool = root / "fs" / "btrfs" / "uuid" / "devices"
    pool.mkdir(parents=True)
    (pool / "sda1").symlink_to(dev / "sda" / "sda1")
    (pool / "sdb1").symlink_to(dev / "sdb" / "sdb1")
    monkeypatch.setattr(safety, "SYSFS", root)
    files = {"/lvm": (252, 0), "/mnt/btrfs": (0, 51), "/mnt/btrfs/disk.img": (0, 51), "/loop": (7, 0), "/usb": (8, 32), "/odd": (0, 77),
             "/shm": (0, 24)}
    nodes = {f"/dev/{n.rsplit('/', 1)[-1]}": v for n, v in numbers.items()}
    mounts = {"/mnt/btrfs": ("btrfs", "/dev/sda1", "rw"), "/odd": ("zfs", "rpool/data", "rw"), "/shm": ("tmpfs", "tmpfs", "rw")}
    real = os.stat

    def fake_stat(p, *a, **k):
        p = str(p)
        if p in files or p in nodes:
            node = p in nodes
            num = os.makedev(*(nodes[p] if node else files[p]))
            return type("S", (), {"st_mode": stat.S_IFBLK if node else stat.S_IFDIR, "st_rdev": num if node else 0, "st_dev": 6 if node else num})()
        return real(p, *a, **k)
    monkeypatch.setattr(safety.os, "stat", fake_stat)
    monkeypatch.setattr(safety, "_mount_of", lambda p: mounts[next(m for m in mounts if str(p).startswith(m))])
    return numbers


def test_disks_below_lvm_btrfs_and_loop_are_found(sysfs):
    on = safety._disks_of_file
    assert on("/lvm") == {"sda"}  # used to answer "dm-0", which never equals the source disk
    assert on("/mnt/btrfs") == {"sda", "sdb"}  # used to answer None, which counted as "somewhere else"
    assert on("/loop") == {"loop0", "sda", "sdb"}
    assert on("/usb") == {"sdc"} and on("/shm") == set() and on("/odd") is None
    assert safety.disk_of_source("/dev/sda2") == safety.disk_of_source("/dev/dm-0") == "sda"
    assert safety.disk_of_source("/dev/loop0") == "loop0"  # the image behind it is a file like any other


@pytest.mark.parametrize("source, out, allowed", [
    ("/dev/sda", "/lvm", False), ("/dev/sda", "/mnt/btrfs", False), ("/dev/sdb", "/mnt/btrfs", False), ("/dev/sda", "/loop", False),
    ("/dev/dm-0", "/mnt/btrfs", False), ("/dev/sda", "/odd", False), ("/dev/sda", "/usb", True), ("/dev/sda", "/shm", True),
    ("/dev/sdc", "/lvm", True), ("/dev/loop0", "/mnt/btrfs", True)])
def test_results_never_go_to_the_disk_they_come_from(sysfs, monkeypatch, source, out, allowed):
    monkeypatch.setattr(Path, "resolve", lambda self, strict=False: self if str(self).startswith("/dev/") else Path(os.path.realpath(self)))
    monkeypatch.setattr(Path, "exists", lambda self, _real=Path.exists: str(self) == out or _real(self))
    if allowed:
        assert str(safety.check_output_dir(out, source)) == out
    else:
        with pytest.raises(safety.SafetyError):
            safety.check_output_dir(out, source)


def test_the_mount_table_names_this_folder(tmp_path):
    kind, source, _ = safety._mount_of(tmp_path)
    assert kind and source
    assert safety._disks_of_file("/dev/shm") == set()
    assert safety._disks_of_file(tmp_path / "missing") is None


# ---------------- TestDisk may ask, the kernel says no ----------------
@pytest.mark.skipif(not landlock(), reason="this kernel has no Landlock")
def test_a_confined_engine_can_only_write_in_its_own_folder(tmp_path):
    ev, own = tmp_path / "evidence.dd", tmp_path / "own"
    ev.write_bytes(b"evidence")
    own.mkdir()
    code = ("import os, sys\n"
            "def tried(f):\n    try: f(); return 'done'\n    except OSError as x: return x.errno\n"
            "ev = sys.argv[1]\n"
            "print([tried(lambda: open(ev, 'r+b')), tried(lambda: os.truncate(ev, 0)), tried(lambda: os.unlink(ev)),"
            " tried(lambda: os.rename(ev, ev + 'x')), tried(lambda: open(ev + '.new', 'wb')), tried(lambda: open('log', 'w').write('x')),"
            " open(ev).read()])")
    r = engines.run(engines.writes_only_in(own, [sys.executable, "-c", code, str(ev)]), cwd=own)
    assert r.stdout.strip() == "[13, 13, 13, 13, 13, 'done', 'evidence']", r.stderr
    assert ev.read_bytes() == b"evidence" and (own / "log").exists()


def test_without_landlock_the_command_still_runs(tmp_path):
    code = (f"import sys; sys.argv = ['x', {str(tmp_path)!r}]; import ctypes, runpy\n"
            f"m = runpy.run_path({str(READONLY)!r})\n"
            "class Old:\n    def syscall(self, *a): return -1\n"
            "ctypes.CDLL = lambda *a, **k: Old()\n"
            "print(m['confine'](sys.argv[1]))")
    assert subprocess.run([sys.executable, "-c", code], capture_output=True, text=True).stdout.strip() == "False"


@pytest.mark.skipif(not (landlock() and engines.detect("testdisk")["available"]), reason="needs TestDisk and Landlock")
def test_testdisk_opens_the_evidence_read_only(tmp_path):
    img, _ = labfactory.build(labfactory.load_recipe("lab-fat-basic"), tmp_path)
    before = sha(img), img.stat().st_mtime_ns
    found, _, log = adapters.testdisk_analyze(img)
    assert found and "(RO)" in log
    assert (sha(img), img.stat().st_mtime_ns) == before


# ---------------- names and links ----------------
@pytest.mark.parametrize("name", ["가" * 150 + ".hwp", "사건/" * 60 + "보고서.docx", "a" * 300 + ".pdf", "나" * 200, "." * 300 + "x"])
def test_long_names_fit_the_file_system_and_keep_their_extension(tmp_path, name):
    p = safety.safe_join(tmp_path, name)
    p.with_name(p.name + ".part").write_bytes(b"x")  # derived evidence is written under this name first
    p.write_bytes(b"x")
    assert p.parent == tmp_path and (p.suffix == Path(name).suffix or "." not in name.strip("."))


def test_short_names_are_not_changed(tmp_path):
    for name in ("보고서 (최종).hwp", "a" * 196 + ".pdf", "가" * 78 + ".txt"):
        assert safety.safe_join(tmp_path, name).name == name


def test_recovery_of_a_long_korean_name(tmp_path):
    """One such name used to end the whole job with 'File name too long'."""
    img, m = labfactory.build(labfactory.load_recipe("lab-ntfs-basic"), tmp_path)
    im = disk.open_image(img)
    off = next(f["offset"] for f in disk.filesystems(im)["filesystems"] if f["fs"])
    d = next(x for x in disk.deleted_with_recoverability(im, off) if x["grade"] == "A")
    walk = disk.walk

    def renamed(fs, *a, **k):
        for p, f in walk(fs, *a, **k):
            yield ("/" + "증거물" * 40 + ".jpg" if f.info.meta and f.info.meta.addr == d["inode"] else p), f
    disk.walk = renamed
    try:
        r = disk.recover(im, off, [d["inode"]], tmp_path / "out", img)
    finally:
        disk.walk = walk
    assert r[0]["out"].endswith(".jpg") and sha(r[0]["out"]) == r[0]["sha256"]


def test_evidence_replaced_by_a_link_is_not_followed(tmp_path):
    img, other = tmp_path / "ev.dd", tmp_path / "other.dd"
    img.write_bytes(b"\1" * 4096)
    other.write_bytes(b"\2" * 4096)
    cid = c.post("/api/cases", json={"name": "link"}).json()["id"]
    r = c.post(f"/api/cases/{cid}/evidence", json={"path": str(img)}).json()
    jobs.wait(r["hash_job"])
    img.rename(tmp_path / "moved.dd")
    img.symlink_to(other)
    j = jobs.wait(c.post("/api/jobs", json={"kind": "carve", "case_id": cid, "params": {"evidence_id": r["id"]}}).json()["id"])
    assert j["status"] == "failed" and "link" in j["message"]


def test_case_data_and_the_key_are_private(tmp_path):
    """`dfc app` protects the API with a key; on a shared computer the file that holds it must not be readable by others."""
    env = {**os.environ, "DFC_DATA_DIR": str(tmp_path / "d"), "PYTHONPATH": str(config.ROOT / "backend")}
    old = os.umask(0o022)
    try:
        p = subprocess.Popen([sys.executable, "-m", "dfc", "app", "--port", "8801", "--parent-pipe"], stdin=subprocess.PIPE,
                             stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, env=env)
    finally:
        os.umask(old)
    try:
        assert json.loads(p.stdout.readline())["event"] == "ready"
        for f in ("runtime.json", "dfc.sqlite3", "logs/dfc.log", "cases"):
            assert (tmp_path / "d" / f).stat().st_mode & 0o077 == 0, f
        p.stdin.close()
        assert p.wait(20) == 0
    finally:
        p.poll() is None and p.kill()


# ---------------- lab images ----------------
@pytest.mark.skipif(not shutil.which("sgdisk"), reason="sgdisk not installed")
@pytest.mark.parametrize("fs, code", [("fat32", "0700"), ("ext4", "8300")])
def test_our_partition_table_is_what_sgdisk_writes(tmp_path, fs, code):
    a, b = tmp_path / "a.img", tmp_path / "b.img"
    for p in (a, b):
        with open(p, "wb") as f:
            f.truncate(8 << 20)
    disk_id, part_id, last = "11111111-2222-4333-8444-555555555555", "AAAAAAAA-BBBB-4CCC-8DDD-EEEEEEEEEEEE", 2048 + 8192 - 1
    subprocess.run(["sgdisk", "-U", disk_id, "-n", f"1:2048:{last}", "-t", f"1:{code}", "-u", f"1:{part_id}", "-c", "1:DFC-LAB", str(a)],
                   check=True, capture_output=True)
    multifs.write_gpt(str(b), disk_id, multifs.GPT_GUID[fs], part_id, 2048, 8192, "DFC-LAB")
    x, y = a.read_bytes(), b.read_bytes()
    assert x[512:] == y[512:]  # both headers and tables with their checksums
    assert x[450] == y[450] == 0xEE and x[454:512] == y[454:512]  # the protective MBR differs only in the old CHS address


def test_a_missing_lab_tool_is_named(tmp_path, monkeypatch):
    monkeypatch.setattr(engines, "which", lambda name: None)
    with pytest.raises(multifs.ToolError, match="mkntfs.*ADMIN_INSTALL"):
        labfactory.build(labfactory.load_recipe("lab-ntfs-basic"), tmp_path)


# ---------------- a real block device: a read-only loop device over a lab image ----------------
@pytest.fixture
def loop(tmp_path):
    if os.geteuid() != 0 or not Path("/dev/loop-control").exists() or not shutil.which("losetup"):
        pytest.skip("loop devices need root")
    img, m = labfactory.build(labfactory.load_recipe("lab-fat-basic"), tmp_path)
    r = subprocess.run(["losetup", "-r", "-f", "--show", str(img)], capture_output=True, text=True)
    if r.returncode:
        pytest.skip(f"no loop device here: {r.stderr.strip()}")
    dev = r.stdout.strip()
    try:
        yield dev, img, m
    finally:
        subprocess.run(["losetup", "-d", dev], check=True)
    assert sha(img) == m["image_sha256"]


def test_a_block_device_goes_through_the_whole_flow(loop, tmp_path):
    dev, img, m = loop
    assert safety.is_block_device(dev) and safety.disk_of_source(dev) == Path(dev).name
    cid = c.post("/api/cases", json={"name": "device"}).json()["id"]
    r = c.post(f"/api/cases/{cid}/evidence", json={"path": dev}).json()
    assert jobs.wait(r["hash_job"])["result"]["sha256"] == m["image_sha256"]
    e = services.evidence(r["id"])
    assert e["is_device"] and e["kind"] == "device" and e["size"] == img.stat().st_size

    def run(kind, **p):
        return jobs.wait(c.post("/api/jobs", json={"kind": kind, "case_id": cid, "params": {"evidence_id": r["id"], **p}}).json()["id"])
    for engine in ("", *(["ddrescue"] if engines.detect("ddrescue")["available"] else [])):
        j = run("image", engine=engine)
        assert j["status"] == "done" and j["result"]["sha256"] == m["image_sha256"], j
        assert run("image", engine=engine)["result"]["sha256"] == m["image_sha256"]  # again: recognised as the same source
    off = next(f["offset"] for f in c.get(f"/api/evidence/{r['id']}/fs").json()["filesystems"] if f["fs"])
    j = run("recover_deleted", offset=off)
    want = {f["sha256"] for f in m["files"] if f["deleted"] and f["expected"] == "recoverable"}
    assert j["status"] == "done" and want <= {f["sha256"] for f in j["result"]["files"]}
    assert c.get(f"/api/evidence/{r['id']}/triage").json()["steps"][0]["do"] in ("image", "imaging")
    for bad in (dev, dev + "/x"):
        with pytest.raises(safety.SafetyError):
            safety.check_output_dir(bad, dev)


@pytest.mark.parametrize("fs", ["btrfs", "ext4"])
def test_nothing_is_written_to_a_mounted_file_system_of_the_source(tmp_path, fs):
    """btrfs reports a device number that belongs to no disk; that used to count as "another disk"."""
    if os.geteuid() != 0 or not all(shutil.which(x) for x in ("losetup", "mount", f"mkfs.{fs}")):
        pytest.skip("needs root and mkfs")
    img, at = tmp_path / "disk.img", tmp_path / "mnt"
    with open(img, "wb") as f:
        f.truncate(300 << 20)
    at.mkdir()
    subprocess.run([f"mkfs.{fs}", "-q", str(img)], check=True, capture_output=True)
    dev = subprocess.run(["losetup", "-f", "--show", str(img)], capture_output=True, text=True).stdout.strip()
    if not dev:
        pytest.skip("no loop device here")
    try:
        if subprocess.run(["mount", dev, str(at)], capture_output=True).returncode:
            pytest.skip(f"this kernel cannot mount {fs}")
        try:
            with pytest.raises(safety.SafetyError):
                safety.check_output_dir(at / "results", dev)
            assert safety.check_output_dir(tmp_path / "elsewhere", dev)
        finally:
            subprocess.run(["umount", str(at)], check=True)
    finally:
        subprocess.run(["losetup", "-d", dev], check=True)
