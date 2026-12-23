"""Linux behaviour that protects the original: which disk a path is on, read-only engines, links, real loop devices."""
import hashlib
import os
import shutil
import stat
import subprocess
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from dfc import api, engines, jobs, labfactory, safety, services
from dfc.engines import adapters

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


# ---------------- links ----------------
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
