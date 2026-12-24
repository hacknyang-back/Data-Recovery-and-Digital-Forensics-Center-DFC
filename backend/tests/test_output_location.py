"""Where results may be stored on Windows: folders on this PC's disks yes, folders inside an evidence image no, unknown disks no.
Only files made here are used. The ISO is attached without a drive letter and without administrator rights, and Windows
detaches it when its handle is closed."""
import ctypes
import hashlib
import os
import struct
import subprocess
import time
import uuid

import pytest
from fastapi.testclient import TestClient

from dfc import api, jobs, labfactory, safety, winplat

c = TestClient(api.app, base_url="http://127.0.0.1", raise_server_exceptions=False)
windows_only = pytest.mark.skipif(not winplat.IS_WINDOWS, reason="Win32 behaviour")
INSIDE, UNKNOWN = "inside a mounted evidence image", "virtual or unknown disk"


# ---------------- a small ISO 9660 image, attached for real ----------------
def make_iso(path, name=b"A.TXT;1", data=b"made for a test"):
    n4, n2 = (lambda v: struct.pack("<I", v) + struct.pack(">I", v)), (lambda v: struct.pack("<H", v) + struct.pack(">H", v))

    def record(name, sector, size, flags):
        r = b"\0" + n4(sector) + n4(size) + bytes((126, 1, 1, 0, 0, 0, 0, flags, 0, 0)) + n2(1) + bytes((len(name),)) + name
        return bytes((len(r) + 1 + (len(r) + 1) % 2,)) + r + b"\0" * ((len(r) + 1) % 2)
    root = record(b"\0", 20, 2048, 2)
    table = lambda e: b"\1\0" + struct.pack(e + "IH", 20, 1) + b"\0\0"
    volume = (b"\1CD001\1\0" + b" " * 32 + b"DFCTEST".ljust(32) + bytes(8) + n4(22) + bytes(32) + n2(1) + n2(1) + n2(2048) + n4(10)
              + struct.pack("<II", 18, 0) + struct.pack(">II", 19, 0) + root + b" " * 623 + (b"0" * 16 + b"\0") * 4 + b"\1\0")
    folder = root + record(b"\1", 20, 2048, 2) + record(name, 21, len(data), 0)
    path.write_bytes(bytes(32768) + b"".join(s.ljust(2048, b"\0") for s in (volume, b"\xffCD001\1", table("<"), table(">"), folder, data)))


class Attached:
    """The image as a volume of this PC while the object is open."""

    def __init__(self, path):
        from ctypes import wintypes as w
        self.api, self.k32, self.handle = ctypes.WinDLL("virtdisk"), winplat.k32, w.HANDLE()
        kind = struct.pack("<I", 1) + uuid.UUID("ec984aec-a0f9-47e9-901f-71415a66345b").bytes_le  # ISO, Microsoft
        r = self.api.OpenVirtualDisk(kind, ctypes.c_wchar_p(str(path)), 0x000D0000, 0, None, ctypes.byref(self.handle))
        rights = w.LPVOID()  # by default the volume takes over those of the image file, and pytest's folders are closed to a filtered account
        assert ctypes.windll.advapi32.ConvertStringSecurityDescriptorToSecurityDescriptorW("D:(A;;GA;;;WD)", 1, ctypes.byref(rights), None)
        r = r or self.api.AttachVirtualDisk(self.handle, rights, 3, 0, None, None)  # read only, no drive letter
        self.k32.LocalFree(rights)
        if r:
            self.close()
            pytest.skip(f"this Windows does not attach an ISO for this account ({r & 0xFFFFFFFF:#x})")
        size, name = w.DWORD(520), ctypes.create_unicode_buffer(260)
        assert not self.api.GetVirtualDiskPhysicalPath(self.handle, ctypes.byref(size), name)
        self.device = "\\Device\\CdRom" + name.value.upper().rpartition("CDROM")[2]
        for _ in range(100):
            self.volume = self._volume()
            if self.volume and os.path.exists(self.volume + "A.TXT"):
                return
            time.sleep(0.1)
        self.close()
        raise AssertionError("the attached image has no volume")

    def _volume(self):
        """Its \\\\?\\Volume{..}\\ name, looked up among the names Windows gives: no other volume is opened."""
        from ctypes import wintypes as w
        first, following, end = self.k32.FindFirstVolumeW, self.k32.FindNextVolumeW, self.k32.FindVolumeClose
        first.restype, following.argtypes, end.argtypes = w.HANDLE, [w.HANDLE, w.LPWSTR, w.DWORD], [w.HANDLE]
        name, target = ctypes.create_unicode_buffer(260), ctypes.create_unicode_buffer(1024)
        h, more = first(name, 260), True
        try:
            while more:
                if self.k32.QueryDosDeviceW(name.value[4:-1], target, 1024) and target.value.lower() == self.device.lower():
                    return name.value
                more = following(h, name, 260)
        finally:
            end(h)

    def close(self):
        if self.handle:
            self.k32.CloseHandle(self.handle)
            self.handle = None


@pytest.fixture
def iso(tmp_path):
    """(image file, folder of this PC that leads into the attached image)"""
    p, at = tmp_path / "evidence.iso", tmp_path / "opened image"
    make_iso(p)
    before = hashlib.sha256(p.read_bytes()).hexdigest()
    disc = Attached(p)
    try:
        subprocess.run(["cmd", "/c", "mklink", "/J", str(at), disc.volume], check=True, capture_output=True)
        assert (at / "A.TXT").read_bytes() == b"made for a test"
        yield p, at
    finally:
        if os.path.lexists(at):
            os.rmdir(at)
        disc.close()
    assert hashlib.sha256(p.read_bytes()).hexdigest() == before


def refused(folder, source):
    with pytest.raises(safety.SafetyError) as x:
        safety.check_output_dir(folder, source)
    with pytest.raises(safety.SafetyError) as y:
        safety.check_output_file(folder / "result.bin", source)
    assert str(x.value) == str(y.value)
    return str(x.value)


@windows_only
def test_the_file_behind_an_attached_image_is_found(iso):
    p, at = iso
    files, sure = winplat.backing_files(at)
    assert sure and len(files) == 1 and os.path.samefile(files[0], p)


@windows_only
def test_no_results_inside_an_attached_image_that_is_evidence(iso, tmp_path, monkeypatch):
    p, at = iso
    other = tmp_path / "other.dd"
    other.write_bytes(b"x" * 4096)
    assert INSIDE in refused(at / "out", p)  # the evidence that is being analysed
    assert safety.check_output_dir(at / "out", other)  # an image that nobody registered (Windows itself keeps an ISO read-only)
    monkeypatch.setattr(safety, "protected_files", lambda: [r"Z:\unplugged.dd", str(p)])
    assert INSIDE in refused(at / "out", other)  # the evidence of any other case item


@windows_only
def test_jobs_say_why_they_do_not_store_there(iso, tmp_path):
    p, at = iso
    img, _ = labfactory.build(labfactory.load_recipe("lab-fat-basic"), tmp_path)
    cid = c.post("/api/cases", json={"name": "location"}).json()["id"]
    ids = []
    for f in (img, p):
        r = c.post(f"/api/cases/{cid}/evidence", json={"path": str(f)}).json()
        jobs.wait(r["hash_job"])
        ids.append(r["id"])
    run = lambda kind, **params: jobs.wait(c.post("/api/jobs", json={"kind": kind, "case_id": cid, "params": {"evidence_id": ids[0], **params}}).json()["id"])
    for j in (run("carve", out_dir=str(at / "out")), run("image", dest=str(at / "copy.dd"))):
        assert j["status"] == "failed" and INSIDE in j["message"], j
    plain = tmp_path / "결과 폴더"
    assert run("carve", out_dir=str(plain))["result"]["files"] and any(plain.iterdir())
    assert run("image", dest=str(plain / "copy.dd"))["status"] == "done"


# ---------------- ordinary folders ----------------
@windows_only
def test_ordinary_folders_are_accepted(tmp_path):
    ev = tmp_path / "evidence.img"
    ev.write_bytes(b"x" * 4096)
    long = tmp_path.joinpath(*["long folder name " + "x" * 40] * 5)
    os.makedirs("\\\\?\\" + str(long))
    (tmp_path / "real").mkdir()
    winplat.junction(tmp_path / "link", tmp_path / "real")
    for folder in (tmp_path, tmp_path / "한글 폴더 (1)" / "not made yet", long, tmp_path / "link" / "out", tmp_path / "real"):
        assert safety.check_output_dir(folder, ev) and safety.check_output_file(folder / "a.bin", ev)
    assert winplat.backing_files(tmp_path) == ([], True)
    os.rmdir(tmp_path / "link")


# ---------------- disks nobody can look behind ----------------
@windows_only
@pytest.mark.parametrize("part, answer", [
    ("_mounted_from", lambda h: None),              # Windows does not say what the folder is stored on
    ("_remote", lambda h: False),                   # a network path that leads back to this PC
    ("_hardware", lambda above: False),             # a disk that a program makes up
    ("_Devices.disks_of", lambda self, v: [])])     # a volume that belongs to no disk
def test_an_unknown_disk_is_refused_and_another_folder_suggested(tmp_path, monkeypatch, part, answer):
    ev = tmp_path / "evidence.img"
    ev.write_bytes(b"x" * 4096)
    assert safety.check_output_dir(tmp_path / "out", ev)
    monkeypatch.setattr(f"dfc.winplat.{part}", answer)
    said = refused(tmp_path / "out", ev)
    assert UNKNOWN in said and "다른 폴더를 고르세요" in said


@windows_only
def test_a_file_behind_the_folder_that_cannot_be_seen_is_refused(tmp_path, monkeypatch):
    ev = tmp_path / "evidence.img"
    ev.write_bytes(b"x" * 4096)
    monkeypatch.setattr(winplat, "backing_files", lambda p: ([str(tmp_path / "gone.vhdx")], True))
    assert UNKNOWN in refused(tmp_path / "out", ev)
    (tmp_path / "gone.vhdx").write_bytes(b"a disk of the user's own")  # visible, and not evidence
    assert safety.check_output_dir(tmp_path / "out", ev)
    monkeypatch.setattr(winplat, "backing_files", lambda p: ([str(tmp_path / "gone.vhdx"), str(ev)], False))
    assert INSIDE in refused(tmp_path / "out", ev)  # a differencing disk over the evidence, on a disk that is unknown itself


@windows_only
def test_another_computer_is_not_an_unknown_disk(tmp_path, monkeypatch):
    ev = tmp_path / "evidence.img"
    ev.write_bytes(b"x" * 4096)
    monkeypatch.setattr(winplat, "_remote", lambda h: True)
    assert safety.check_output_dir(tmp_path / "out", ev)


PC = [(r"PCI\VEN_1022&DEV_1634\3&1", "pci"), (r"ACPI\PNP0A08\0", "pci"), (r"ACPI_HAL\PNP0C08\0", "ACPI"), (r"ROOT\ACPI_HAL\0000", ""), (r"HTREE\ROOT\0", "")]


@pytest.mark.parametrize("above, real", [
    ([(r"PCI\VEN_144D&DEV_A80A\4&1", "stornvme"), *PC], True),
    ([(r"USB\VID_090C&PID_1000\1", "USBSTOR"), (r"USB\ROOT_HUB30\4&1", "USBHUB3"), *PC], True),
    ([(r"VMBUS\{f8615163}\1", "storvsc"), (r"ACPI\VMBUS\0", "vmbus"), *PC[2:]], True),   # inside a virtual machine
    ([(r"ROOT\SPACEPORT\0000", "spaceport"), (r"HTREE\ROOT\0", "")], True),               # Storage Spaces: made of real disks
    ([(r"ROOT\SCSIADAPTER\0000", "somedriver"), (r"HTREE\ROOT\0", "")], False),
    ([(r"ROOT\ISCSIPRT\0000", "iScsiPrt"), (r"HTREE\ROOT\0", "")], False),
    ([], False)], ids=["nvme", "usb", "vm", "spaces", "made up", "iscsi", "nothing known"])
def test_real_and_made_up_disks_are_told_apart(above, real):
    assert winplat._hardware(above) is real


def test_the_answer_of_windows_about_image_files_is_read_in_full():
    """Two entries as Windows lays them out: the disk that is attached and the parent it was derived from."""
    base, texts, at = 0x10000, b"", 8 + 64 * 2
    entries = b""
    for host, inside in (("\\\\?\\Volume{a}\\", "\\사건\\child.vhdx"), ("\\\\?\\Volume{b}\\", "parent.vhdx")):
        where = []
        for t in ("dev", host, "own", inside):
            where.append(base + at + len(texts))
            texts += t.encode("utf-16-le") + b"\0\0"
        entries += bytes(32) + struct.pack("<4Q", *where)
    buf = struct.pack("<II", 2, 2) + entries + texts
    assert winplat.dependency_files(buf, base) == ["\\\\?\\Volume{a}\\사건\\child.vhdx", "\\\\?\\Volume{b}\\parent.vhdx"]
    assert winplat.dependency_files(buf[:60], base) is None and winplat.dependency_files(struct.pack("<II", 2, 0), base) is None
    assert winplat.dependency_files(struct.pack("<II", 2, 1) + bytes(64), base) is None  # an entry without names
