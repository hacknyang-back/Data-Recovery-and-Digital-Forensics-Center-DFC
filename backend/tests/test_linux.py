"""Linux behaviour behind the shared code: which disk a path is on, read-only engines, file names, lab tools, loop devices."""
import hashlib
import json
import os
import shutil
import stat
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from dfc import api, config, disk, engines, imaging, jobs, labfactory, safety, services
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
    """A PC with three disks. sda: sda1 is btrfs together with sdb1, sda2 holds LVM (dm-0). loop0 and loop1 are one image file on
    that btrfs, with a btrfs of its own; loop2 was made on the disk sdc, loop3 on a file that has been deleted since."""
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
    for name, behind in (("loop0", "/mnt/btrfs/disk.img"), ("loop1", "/mnt/btrfs/disk.img"), ("loop2", "/dev/sdc"), ("loop3", "/gone (deleted)")):
        disk_dir(name)
        (dev / name / "loop").mkdir()
        (dev / name / "loop" / "backing_file").write_text(behind + "\n")
    (dev / "dm-0" / "slaves").mkdir()
    (dev / "dm-0" / "slaves" / "sda2").symlink_to(dev / "sda" / "sda2")
    by_number = root / "dev" / "block"
    by_number.mkdir(parents=True)
    numbers = {"sda": (8, 0), "sda/sda1": (8, 1), "sda/sda2": (8, 2), "sdb": (8, 16), "sdb/sdb1": (8, 17), "sdc": (8, 32),
               "dm-0": (252, 0), "loop0": (7, 0), "loop1": (7, 1), "loop2": (7, 2), "loop3": (7, 3)}
    for name, (a, b) in numbers.items():
        (by_number / f"{a}:{b}").symlink_to(dev / name)
    for uuid, members in (("one", ("sda/sda1", "sdb/sdb1")), ("inner", ("loop0",))):
        pool = root / "fs" / "btrfs" / uuid / "devices"
        pool.mkdir(parents=True)
        for m in members:
            (pool / m.rsplit("/", 1)[-1]).symlink_to(dev / m)
    (root / "fs" / "btrfs" / "features").mkdir()
    monkeypatch.setattr(safety, "SYSFS", root)
    files = {"/lvm": (252, 0), "/mnt/btrfs": (0, 51), "/mnt/btrfs/disk.img": (0, 51), "/loop": (7, 0), "/usb": (8, 32), "/odd": (0, 77),
             "/shm": (0, 24), "/inner": (0, 60), "/loop1": (7, 1), "/loop3": (7, 3), "/fuse": (0, 78), "/nopool": (0, 61),
             "/mnt/btrfs/other.img": (0, 51)}
    nodes = {f"/dev/{n.rsplit('/', 1)[-1]}": v for n, v in numbers.items()}
    mounts = {"/mnt/btrfs": ("btrfs", "/dev/sda1", "rw"), "/inner": ("btrfs", "/dev/loop0", "rw"), "/nopool": ("btrfs", "/dev/sdc", "rw"),
              "/fuse": ("fuse.ntfs", "/mnt/btrfs/disk.img", "rw"), "/odd": ("zfs", "rpool/data", "rw"), "/shm": ("tmpfs", "tmpfs", "rw")}
    real = os.stat

    def fake_stat(p, *a, **k):
        p = str(p)
        if p in files or p in nodes:
            node = p in nodes
            num = os.makedev(*(nodes[p] if node else files[p]))
            kind = stat.S_IFBLK if node else stat.S_IFREG if p.endswith(".img") else stat.S_IFDIR
            return type("S", (), {"st_mode": kind, "st_rdev": num if node else 0, "st_dev": 6 if node else num, "st_ino": hash(p)})()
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
    assert on("/nopool") is None  # btrfs whose other disks the kernel does not name
    assert safety.disk_of_source("/dev/sda2") == safety.disk_of_source("/dev/dm-0") == "sda"
    assert safety.disk_of_source("/dev/loop0") == "loop0"  # the image behind it is a file like any other


def test_a_btrfs_image_that_lies_on_btrfs(sysfs):
    """LXD, virtual machines: every copy of a disk to the outer btrfs ended with RecursionError."""
    assert safety._disks_of_file("/mnt/btrfs") == {"sda", "sdb"}
    assert safety._disks_of_file("/inner") == {"loop0", "sda", "sdb"}


@pytest.mark.parametrize("source, out, allowed", [
    ("/dev/sda", "/lvm", False), ("/dev/sda", "/mnt/btrfs", False), ("/dev/sdb", "/mnt/btrfs", False), ("/dev/sda", "/loop", False),
    ("/dev/dm-0", "/mnt/btrfs", False), ("/dev/sda", "/odd", False), ("/dev/sda", "/usb", True), ("/dev/sda", "/shm", True),
    ("/dev/sdc", "/lvm", True), ("/dev/loop0", "/mnt/btrfs", True), ("/dev/sdc", "/inner", True), ("/dev/sda", "/inner", False),
    # evidence that is an image file, and results inside that image while it is mounted
    ("/mnt/btrfs/disk.img", "/loop", False), ("/mnt/btrfs/disk.img", "/loop1", False), ("/mnt/btrfs/disk.img", "/inner", False),
    ("/mnt/btrfs/disk.img", "/fuse", False), ("/mnt/btrfs/disk.img", "/mnt/btrfs", True), ("/mnt/btrfs/disk.img", "/usb", True),
    ("/mnt/btrfs/disk.img", "/odd", True), ("/mnt/btrfs/other.img", "/loop", True),
    # evidence that is a loop device: the same image through another one, or the disk it was made on
    ("/dev/loop0", "/loop1", False), ("/dev/loop1", "/inner", False), ("/dev/loop2", "/usb", False), ("/dev/sdc", "/usb", False),
    ("/dev/loop2", "/mnt/btrfs", True), ("/dev/loop3", "/usb", True), ("/dev/loop3", "/loop3", False), ("/dev/sda", "/loop3", False)])
def test_results_never_go_to_the_disk_they_come_from(sysfs, monkeypatch, source, out, allowed):
    monkeypatch.setattr(Path, "resolve", lambda self, strict=False: self if str(self).startswith(("/dev/", "/mnt/")) else Path(os.path.realpath(self)))
    monkeypatch.setattr(Path, "exists", lambda self, _real=Path.exists: str(self) == out or _real(self))
    if allowed:
        assert str(safety.check_output_dir(out, source)) == out
    else:
        with pytest.raises(safety.SafetyError):
            safety.check_output_dir(out, source)


@pytest.mark.parametrize("data, evidence, holds", [
    ("/mnt/btrfs", "/dev/sda", True), ("/mnt/btrfs", "/dev/sdb1", True), ("/mnt/btrfs", "/dev/sdc", False), ("/lvm", "/dev/sda", True),
    ("/loop", "/dev/loop1", True),  # another loop device over the same file
    ("/loop", "/mnt/btrfs/disk.img", True), ("/inner", "/mnt/btrfs/disk.img", True), ("/loop", "/mnt/btrfs/other.img", False),
    ("/mnt/btrfs", "/mnt/btrfs/disk.img", False), ("/mnt/btrfs", "/dev/loop0", False),  # an image beside the data folder, not around it
    ("/mnt/btrfs", "/dev/sda2", False), ("/lvm", "/dev/sda1", False), ("/mnt/btrfs", "/dev/dm-0", False),  # another partition of the same disk
    ("/lvm", "/dev/sda2", True), ("/lvm", "/dev/dm-0", True), ("/mnt/btrfs", "/dev/sda1", True), ("/usb", "/dev/loop2", True), ("/inner", "/dev/sda", True)])
def test_evidence_around_the_data_folder(sysfs, monkeypatch, data, evidence, holds):
    """DFC gave notice that it was writing to the evidence, and went on writing."""
    monkeypatch.setattr(safety.config, "DATA_DIR", data)
    if holds:
        with pytest.raises(safety.SafetyError, match="DFC_DATA_DIR"):
            safety.refuse_own_data(evidence, evidence.startswith("/dev/"))
    else:
        safety.refuse_own_data(evidence, evidence.startswith("/dev/"))


def test_results_never_go_into_another_mounted_evidence_image(sysfs, monkeypatch):
    monkeypatch.setattr(Path, "exists", lambda self, _real=Path.exists: str(self) == "/loop" or _real(self))
    assert safety.check_output_dir("/loop", "/mnt/btrfs/other.img")
    monkeypatch.setattr(safety, "protected_files", lambda: ["/unplugged.img", "/mnt/btrfs/disk.img"])
    with pytest.raises(safety.SafetyError):
        safety.check_output_dir("/loop", "/mnt/btrfs/other.img")


MOUNTINFO = """\
22 60 0:20 / /proc rw - proc proc rw
25 60 0:24 / /run rw shared:5 - tmpfs tmpfs rw
60 1 8:2 / / rw shared:1 - ext4 /dev/sda2 rw
70 60 0:47 / /mnt/out rw - tmpfs none rw
71 60 0:48 /@home /mnt rw - btrfs /dev/sdb1 rw,subvol=/@home
72 71 8:33 / /mnt/usb\\040stick rw - ext4 /dev/sdc1 rw
73 72 8:34 / /mnt/usb\\040stick rw - ext4 /dev/sdc2 rw
74 60 0:50 / /ntfs rw - fuseblk /srv/my\\040case/disk.img rw
"""


@pytest.mark.parametrize("path, source", [
    ("/home/x", "/dev/sda2"), ("/run/user", "tmpfs"),  # mounted before the root folder was switched
    ("/mnt/out/x", "/dev/sdb1"),  # an older mount that a later one on its parent folder has covered
    ("/ntfs/x", "/srv/my case/disk.img"),  # ntfs-3g over an image file
    ("/mnt/usb stick/x", "/dev/sdc2"), ("/mnt/usb stick2", "/dev/sdb1"), ("/mntx", "/dev/sda2")])
def test_the_mount_that_holds_a_path(tmp_path, monkeypatch, path, source):
    (tmp_path / "mountinfo").write_text(MOUNTINFO)
    monkeypatch.setattr(safety, "MOUNTINFO", tmp_path / "mountinfo")
    monkeypatch.setattr(safety.os.path, "realpath", str)
    assert safety._mount_of(path)[1] == source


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
    code = (f"import sys; sys.argv = ['x', [{str(tmp_path)!r}]]; import ctypes, runpy\n"
            f"m = runpy.run_path({str(READONLY)!r})\n"
            "class Old:\n    def syscall(self, *a): return -1\n"
            "ctypes.CDLL = lambda *a, **k: Old()\n"
            "print(m['confine'](sys.argv[1]))")
    assert subprocess.run([sys.executable, "-c", code], capture_output=True, text=True).stdout.strip() == "False"


def test_smartctl_writes_to_nothing_but_the_drive(tmp_path, monkeypatch):
    """It reads what the drive answers, and a drive can be made to answer anything. All other tools were confined already."""
    if not landlock():
        pytest.skip("needs Landlock")
    drive, elsewhere, tool = tmp_path / "sdx", tmp_path / "elsewhere", tmp_path / "smartctl"
    drive.write_bytes(b"drive\n")
    tool.write_text(f"#!/bin/sh\necho bad > {elsewhere}\necho asked >> \"$3\"\necho '{{\"smart_status\": {{\"passed\": true}}}}'\n")
    tool.chmod(0o755)
    monkeypatch.setattr(adapters, "require", lambda e: {"path": str(tool)})
    assert adapters.smart(drive)[0]["passed"] is True
    assert not elsewhere.exists()
    assert drive.read_text() == "drive\nasked\n"  # some drives only answer when their device is opened for writing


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


def made(*args):
    return subprocess.run(args, check=True, capture_output=True, text=True).stdout.strip()


@pytest.fixture
def undo():
    """Root, and a place to note what has to be undone. Everything here is an image file or a loop device over one."""
    if os.geteuid() != 0 or not all(shutil.which(x) for x in ("losetup", "mount", "mkfs.ext4")):
        pytest.skip("needs root")
    todo = []
    yield todo
    for cmd in reversed(todo):
        subprocess.run(cmd, check=True)
        if cmd[0] == "losetup":  # while udev still looks at the device, the kernel lets go of it, and of the image below it, a moment later
            image, until = Path(f"/sys/block/{Path(cmd[-1]).name}/loop/backing_file"), time.monotonic() + 10
            while image.exists() and time.monotonic() < until:
                time.sleep(0.02)


def attach(undo, *args):
    r = subprocess.run(["losetup", "-f", "--show", *map(str, args)], capture_output=True, text=True)
    if r.returncode:
        pytest.skip(f"no loop device here: {r.stderr.strip()}")
    undo.append(["losetup", "-d", r.stdout.strip()])
    return r.stdout.strip()


def mount(undo, dev, at, *opts):
    at.mkdir()
    if subprocess.run(["mount", *opts, dev, str(at)], capture_output=True).returncode:
        pytest.skip("this kernel cannot mount it")
    undo.append(["umount", str(at)])


@pytest.mark.parametrize("evidence", ["the image file", "a second loop device over it", "a loop device made on the disk"])
def test_a_mounted_evidence_image_is_not_written_to(tmp_path, undo, evidence):
    """Evidence is an image file, and it is mounted writable. The registered hash used to change."""
    img, at = tmp_path / "evidence.img", tmp_path / "mnt"
    with open(img, "wb") as f:
        f.truncate(32 << 20)
    made("mkfs.ext4", "-q", str(img))
    dev = attach(undo, img)
    source = str(img) if evidence == "the image file" else attach(undo, "-r", img if evidence.startswith("a second") else dev)
    mount(undo, dev, at)
    cid = c.post("/api/cases", json={"name": "mounted"}).json()["id"]
    r = c.post(f"/api/cases/{cid}/evidence", json={"path": source}).json()
    jobs.wait(r["hash_job"])
    for kind, p in (("carve", {"out_dir": str(at / "out")}), ("image", {"dest": str(at / "copy.dd")})):
        j = jobs.wait(c.post("/api/jobs", json={"kind": kind, "case_id": cid, "params": {"evidence_id": r["id"], **p}}).json()["id"])
        assert j["status"] == "failed", j
    assert [p.name for p in at.iterdir()] == ["lost+found"]


def test_a_copy_onto_btrfs_that_holds_a_mounted_btrfs_image(tmp_path, undo):
    if not shutil.which("mkfs.btrfs"):
        pytest.skip("needs mkfs.btrfs")
    source = tmp_path / "source.img"
    source.write_bytes(os.urandom(1 << 20))
    where = tmp_path
    for name, size in (("outer", 400), ("inner", 200)):
        img = where / f"{name}.img"
        with open(img, "wb") as f:
            f.truncate(size << 20)
        made("mkfs.btrfs", "-q", str(img))
        where = tmp_path / name
        mount(undo, attach(undo, img), where)
    dev = attach(undo, "-r", source)
    for name in ("outer", "inner"):
        assert safety.check_output_dir(tmp_path / name, dev) == tmp_path / name
        with pytest.raises(safety.SafetyError):
            safety.check_output_dir(tmp_path / name, undo[0][-1])  # the disk below both


@pytest.mark.parametrize("engine", ["", "ddrescue", "e01"])
def test_an_output_disk_that_loses_data_later(tmp_path, undo, engine):
    """The disk says it has more room than it really has (a fake stick): it takes the data, and writing fails afterwards. The copy
    was checked against what was still in memory and called good."""
    if engine and not engines.detect("ddrescue" if engine == "ddrescue" else "ewf_tools")["available"]:
        pytest.skip(f"{engine} not installed")
    small, at, src = tmp_path / "small", tmp_path / "out", tmp_path / "src.img"
    small.mkdir()
    made("mount", "-t", "tmpfs", "-o", "size=24M", "none", str(small))
    undo.append(["umount", str(small)])
    with open(small / "stick.img", "wb") as f:
        f.truncate(120 << 20)
    made("mkfs.ext4", "-q", "-O", "^has_journal", str(small / "stick.img"))
    mount(undo, attach(undo, small / "stick.img"), at)
    src.write_bytes(os.urandom(48 << 20))
    cid = c.post("/api/cases", json={"name": "stick"}).json()["id"]
    r = c.post(f"/api/cases/{cid}/evidence", json={"path": str(src)}).json()
    jobs.wait(r["hash_job"])
    j = jobs.wait(c.post("/api/jobs", json={"kind": "image", "case_id": cid, "params": {
        "evidence_id": r["id"], "engine": engine or None, "dest": str(at / "copy.dd")}}).json()["id"])
    assert j["status"] == "failed", j


def test_what_linux_has_in_memory(tmp_path):
    """The Python that the install guide has for Ubuntu 22.04 knows no RWF_NOWAIT."""
    src = tmp_path / "src.img"
    src.write_bytes(os.urandom(1 << 20))
    if subprocess.run(["stat", "-f", "-c", "%T", str(src)], capture_output=True, text=True).stdout.strip() in ("tmpfs", "fuseblk", "9p"):
        pytest.skip("this file system does not say")
    reader = imaging.FileReader(src)
    try:
        assert imaging._in_memory(reader, 512 << 10)
        os.fsync(reader.fd)
        imaging.forget(reader)
        assert not imaging._in_memory(reader, 512 << 10)
    finally:
        reader.close()


@pytest.mark.parametrize("ends", ["disappears", "hangs", "hangs in the second pass"])
@pytest.mark.parametrize("source", ["an image file on it", "the disk", "the disk, mounted"])
def test_a_source_that_is_gone_goes_on_answering_from_memory(tmp_path, undo, source, ends):
    """Linux keeps what it has read. Places that were read before "answered" after the disk had been pulled out, so the rest was
    marked as bad and the copy was called finished.

    "hangs": the image behind the loop device is cut off while the device keeps its size. Up to some kernel after 6.8 a loop device
    then answers with zeros and no error, as no real disk does, unless it reads its image with direct I/O; hence that option."""
    stick, at, out = tmp_path / "stick.img", tmp_path / "usb", tmp_path / "o.dd"
    with open(stick, "wb") as f:
        f.truncate(40 << 20)
    made("mkfs.ext4", "-q", str(stick))
    dev = attach(undo, *([] if ends == "disappears" else ["--direct-io=on"]), stick)
    mount(undo, dev, at)
    (at / "case.dd").write_bytes(os.urandom(24 << 20))
    made("umount", str(at))
    made("mount", "-o", "ro", dev, str(at))
    if source == "the disk":
        made("umount", str(at))
        undo.pop()
    src = at / "case.dd" if source.startswith("an image") else Path(dev)
    data, want = stick.read_bytes(), sha(src)

    def pull():
        os.truncate(stick, 0)
        if ends == "disappears":
            made("losetup", "-c", dev)
        elif not subprocess.run(["dd", f"if={dev}", "of=/dev/null", "iflag=direct", "bs=4096", "count=1"], capture_output=True).returncode:
            pytest.skip("a loop device cannot play a dead disk here: it answers without an error")

    class Pulled(imaging.FileReader):
        gone = False

        def pread(self, off, n):
            if not self.gone and (n == 512 if "second" in ends else off >= 12 << 20):
                self.gone = True
                pull()
                os.posix_fadvise(self.fd, 12 << 20, 0, os.POSIX_FADV_DONTNEED)  # the rest has not been read yet
            if off == 1 << 20 and not self.gone:
                raise OSError(5, "I/O error")  # one bad block for the second pass
            return super().pread(off, n)

    def copy(reader):
        try:
            return imaging.image(reader, out, src)
        finally:
            reader.close()
    try:
        with pytest.raises(OSError, match="no longer answers"):
            copy(Pulled(src))
    finally:
        stick.write_bytes(data)
        made("losetup", "-c", dev)
    if source.startswith("an image"):
        made("umount", str(at))
        made("mount", "-o", "ro", dev, str(at))
    r = copy(imaging.FileReader(src))
    assert r["bad_bytes"] == 0 and r["sha256"] == want == sha(src)


# ---------------- evidence behind a virtual disk, and other evidence disks ----------------
@pytest.mark.parametrize("program_has_open, allowed", [("/mnt/btrfs/disk.img", False), ("/mnt/btrfs/other.img", True), (None, False)],
                         ids=["the evidence", "another file", "unknown"])
def test_a_network_block_device_over_the_evidence(sysfs, monkeypatch, tmp_path, program_has_open, allowed):
    """qemu-nbd shows the inside of an image as /dev/nbd0: results saved there ended up inside the evidence."""
    root = tmp_path / "sys"
    nbd = root / "devices" / "nbd0"
    nbd.mkdir()
    (nbd / "pid").write_text("77\n")
    (root / "dev" / "block" / "43:0").symlink_to(nbd)
    fds = tmp_path / "proc" / "77" / "fd"
    fds.mkdir(parents=True)
    if program_has_open:
        (fds / "3").symlink_to(program_has_open)
    known = safety.os.stat

    def with_nbd(p, *a, **k):
        if str(p) == "/nbd":
            return type("S", (), {"st_mode": stat.S_IFDIR, "st_rdev": 0, "st_dev": os.makedev(43, 0), "st_ino": 1})()
        if str(p) == str(fds / "3"):
            return known(program_has_open)
        return known(p, *a, **k)
    monkeypatch.setattr(safety.os, "stat", with_nbd)
    monkeypatch.setattr(safety, "PROC", tmp_path / "proc", raising=False)
    monkeypatch.setattr(Path, "exists", lambda self, _real=Path.exists: str(self) == "/nbd" or _real(self))
    if allowed:
        assert str(safety.check_output_dir("/nbd", "/mnt/btrfs/disk.img")) == "/nbd"
    else:
        with pytest.raises(safety.SafetyError):
            safety.check_output_dir("/nbd", "/mnt/btrfs/disk.img")


@pytest.mark.parametrize("kind, allowed", [("fuse.guestmount", False), ("fuse.fuse2fs", False), ("fuse", False), ("fuse.sshfs", True), ("fuse.rclone", True)])
def test_a_file_system_that_a_program_shows(sysfs, monkeypatch, kind, allowed):
    """guestmount and fuse2fs open an image for writing and do not say which one."""
    known = safety._mount_of
    monkeypatch.setattr(safety, "_mount_of", lambda p: (kind, "/dev/fuse", "rw") if str(p).startswith("/odd") else known(p))
    monkeypatch.setattr(Path, "exists", lambda self, _real=Path.exists: str(self) == "/odd" or _real(self))
    if allowed:
        assert safety.check_output_dir("/odd", "/mnt/btrfs/disk.img")
    else:
        with pytest.raises(safety.SafetyError):
            safety.check_output_dir("/odd", "/mnt/btrfs/disk.img")


def test_results_do_not_go_onto_another_evidence_disk(tmp_path, undo):
    """Disks A and B are both evidence. Saving the results of A to B was allowed: only the source of the job was protected."""
    a, b, at = tmp_path / "a.img", tmp_path / "b.img", tmp_path / "mnt"
    for p in (a, b):
        with open(p, "wb") as f:
            f.truncate(32 << 20)
        made("mkfs.ext4", "-q", str(p))
    disk_a, disk_b = attach(undo, "-r", a), attach(undo, b)
    cid = c.post("/api/cases", json={"name": "two disks"}).json()["id"]
    ids = []
    for d in (disk_a, disk_b):
        r = c.post(f"/api/cases/{cid}/evidence", json={"path": d}).json()
        jobs.wait(r["hash_job"])
        ids.append(r["id"])
    mount(undo, disk_b, at)
    j = jobs.wait(c.post("/api/jobs", json={"kind": "carve", "case_id": cid, "params": {"evidence_id": ids[0], "out_dir": str(at / "out")}}).json()["id"])
    assert j["status"] == "failed" and [p.name for p in at.iterdir()] == ["lost+found"], j
    facts = json.dumps(c.get(f"/api/evidence/{ids[1]}/triage").json(), ensure_ascii=False)
    assert "마운트되어 있습니다" in facts  # and DFC tells that the system itself can write to this disk


def test_a_disk_with_the_data_folder_in_it_is_not_accepted(tmp_path, undo, monkeypatch):
    """Registered with a notice only: case records and temporary copies kept being written into the evidence."""
    cid = c.post("/api/cases", json={"name": "own folder"}).json()["id"]
    img, at = tmp_path / "disk.img", tmp_path / "at"
    with open(img, "wb") as f:
        f.truncate(32 << 20)
    made("mkfs.ext4", "-q", str(img))
    dev = attach(undo, img)
    before = c.post(f"/api/cases/{cid}/evidence", json={"path": str(dev)}).json()  # registered while the folder was elsewhere
    jobs.wait(before["hash_job"])
    mount(undo, dev, at)
    (at / "DFC").mkdir()
    monkeypatch.setattr(safety.config, "DATA_DIR", at / "DFC")
    for evidence in (dev, img):
        r = c.post(f"/api/cases/{cid}/evidence", json={"path": str(evidence)})
        assert r.status_code == 403 and "DFC_DATA_DIR" in r.json()["detail"], evidence
    assert len(c.get(f"/api/cases/{cid}").json()["evidence"]) == 1
    assert c.get(f"/api/evidence/{before['id']}/fs").status_code == 403


def test_the_name_of_a_disk_that_was_replaced_protects_nothing(tmp_path, undo):
    """/dev/sdb of last week is another disk today: told apart by its size."""
    img = tmp_path / "a.img"
    with open(img, "wb") as f:
        f.truncate(32 << 20)
    dev = attach(undo, "-r", img)
    assert safety.registered_disks(dev, 32 << 20) == {Path(dev).name}
    assert safety.registered_disks(dev, 64 << 20) == set() == safety.registered_disks("/dev/not-there", 1)


def test_the_disk_a_tool_reads_from_cannot_be_unmounted(tmp_path, undo):
    """The system did not see the tool use it, called the USB stick safe to remove, and the tool went on reading from it."""
    img, media, out = tmp_path / "usb.img", tmp_path / "media", tmp_path / "out"
    media.mkdir()
    out.mkdir()
    made("mount", "--bind", str(media), str(media))
    undo.append(["umount", str(media)])
    made("mount", "--make-shared", str(media))
    with open(img, "wb") as f:
        f.truncate(32 << 20)
    made("mkfs.ext4", "-q", str(img))
    mount(undo, attach(undo, img), media / "usb")
    ev = media / "usb" / "ev.dd"
    ev.write_bytes(b"evidence")
    t = threading.Thread(target=lambda: engines.run_on(ev, ["/bin/sh", "-c", "echo up > up; exec sleep 4"], writes=out, cwd=out, timeout=20))
    t.start()
    while not (out / "up").exists():
        time.sleep(0.05)
    assert "busy" in subprocess.run(["umount", str(ev.parent)], capture_output=True, text=True).stderr
    t.join()
    subprocess.run(["umount", str(ev.parent)], check=True)
    undo.remove(["umount", str(ev.parent)])


def test_a_disk_that_is_unmounted_while_a_tool_runs_is_released(tmp_path, undo):
    """A tool with its own view of the mounts kept every disk of the PC mounted: a USB stick pulled after "safe to remove" lost data."""
    img, media, ev = tmp_path / "usb.img", tmp_path / "media", tmp_path / "ev.dd"
    media.mkdir()
    made("mount", "--bind", str(media), str(media))
    undo.append(["umount", str(media)])
    made("mount", "--make-shared", str(media))  # as everything is on a PC with systemd; a container has it otherwise
    at = media / "usb"
    ev.write_bytes(b"evidence")
    with open(img, "wb") as f:
        f.truncate(32 << 20)
    made("mkfs.ext4", "-q", str(img))
    dev = attach(undo, img)
    mount(undo, dev, at)
    tool = subprocess.Popen([str(a) for a in engines.writes_only_in(None, ["/bin/sh", "-c", "echo up; exec sleep 20"], ev)], stdout=subprocess.PIPE, text=True)
    try:
        assert tool.stdout.readline() == "up\n"
        assert str(ev) in Path(f"/proc/{tool.pid}/mountinfo").read_text()
        subprocess.run(["umount", str(at)], check=True)
        assert not Path("/proc/mounts").read_text().count(dev)
        with open(dev, "rb") as f:  # only a device that nobody has mounted any more can be claimed
            os.close(os.open(dev, os.O_RDONLY | os.O_EXCL))
    finally:
        tool.kill()
        tool.wait()
        undo.remove(["umount", str(at)])
