"""Original-data protection (master prompt §2.1). Pure read-only by default; outputs never land on the source disk."""
import errno
import hashlib
import os
import re
import shutil
import stat
import tempfile
from contextlib import contextmanager
from pathlib import Path

from . import config, winplat

IS_WINDOWS = winplat.IS_WINDOWS
# Windows: imaging/analysis of real disks is off until it has been verified on isolated hardware.
REAL_DEVICES = not IS_WINDOWS
REAL_DEVICES_REASON = None if REAL_DEVICES else {
    "ko": "Windows판에서는 실제 디스크·볼륨 직접 분석을 막아 두었습니다. 원본 보호 검증이 실제 장치에서 끝나지 않았기 때문입니다. "
          "이미지 파일(.dd, .img, .E01)로 분석하세요.",
    "en": "The Windows edition does not open real disks or volumes: original-data protection has not been "
          "verified on real devices yet. Analyse an image file (.dd, .img, .E01) instead."}


class SafetyError(Exception):
    pass


# Files that no job may write to, whatever output path it was given: every registered evidence file and DFC's own database.
# services.py supplies the evidence paths; this module stays free of the database.
protected_files = lambda: []  # noqa: E731
# Real devices that are registered as evidence, as (path, size).
protected_devices = lambda: []  # noqa: E731


def refuse_protected(target):
    """The evidence of *another* case item is evidence too: compare by file identity, so links and spellings do not matter."""
    target = Path(target)
    if not target.exists():
        return
    for p in [*protected_files(), config.DB_PATH]:
        try:
            if not is_block_device(p) and target.samefile(p):
                raise SafetyError(f"등록된 증거나 DFC 데이터베이스에는 쓸 수 없습니다 / refusing to overwrite registered evidence or DFC's database: {target.name}")
        except OSError:  # evidence on an unplugged drive cannot be the file that exists here
            continue


def in_cases(path):
    """Inside DFC's own case folders, where DFC writes and nobody else does."""
    root = Path(winplat.strip_extended(str((config.DATA_DIR / "cases").resolve())))
    return root in Path(winplat.strip_extended(str(Path(path).resolve()))).parents


def write_result(path, data, source_path):
    """Write one recovered file. Outside DFC's own case folders an existing file with other content is never replaced."""
    target = check_output_file(path, source_path)
    if target.exists():
        if target.stat().st_size == len(data) and target.read_bytes() == data:
            return target  # a resumed job: already there
        refuse_protected(target)
        if not in_cases(target):
            raise SafetyError(f"이미 있는 파일은 덮어쓰지 않습니다. 빈 폴더를 고르세요 / will not replace an existing file, choose an empty folder: {target.name}")
    target.write_bytes(data)
    return target


def save_result(path, pieces, source_path, *, expected_size=None):
    """Publish a staged stream without replacement. A known short recovery gets a separate partial_ name.
    Returns (path, size, SHA-256, first and last 1,024 bytes)."""
    target = check_output_file(path, source_path)
    fd, part = tempfile.mkstemp(prefix=".dfc-", dir=target.parent)
    try:
        h, size, head, tail, room = hashlib.sha256(), 0, b"", b"", 0
        with os.fdopen(fd, "wb") as f:
            for b in pieces:
                if len(b) > room:  # a file system in the evidence can claim any size for a file
                    room = shutil.disk_usage(target.parent).free
                    if room < len(b):
                        raise OSError(errno.ENOSPC, os.strerror(errno.ENOSPC))
                if f.write(b) != len(b):
                    raise OSError(errno.EIO, "short write while saving recovery output")
                h.update(b)
                head += b[:1024 - len(head)]
                tail = (tail + b[-1024:])[-1024:]
                size += len(b)
                room -= len(b)
        if expected_size is not None and size != expected_size:
            if not size or size > expected_size:
                raise OSError(errno.EIO, "invalid recovery output length")
            target = check_output_file(safe_join(target.parent, "partial_" + target.name), source_path)
        if target.exists():
            with open(target, "rb") as f:
                same = target.stat().st_size == size and hashlib.file_digest(f, "sha256").digest() == h.digest()
            if same:  # a resumed job: already there
                return target, size, h.hexdigest(), head, tail
            refuse_protected(target)
            raise SafetyError(f"이미 있는 파일은 덮어쓰지 않습니다 / will not replace an existing file: {target.name}")
        try:
            # Publish only if still absent, including when two jobs race for the same name.
            if IS_WINDOWS:
                os.rename(part, target)
            else:
                os.link(part, target)
        except FileExistsError as x:
            raise SafetyError(f"이미 있는 파일은 덮어쓰지 않습니다 / will not replace an existing file: {target.name}") from x
        return target, size, h.hexdigest(), head, tail
    finally:
        Path(part).unlink(missing_ok=True)


def unchanged_link(path):
    """Evidence is registered by its resolved path. If a link stands there now, the file was swapped: do not follow it."""
    if not (IS_WINDOWS and is_block_device(path)) and os.path.islink(path):
        raise SafetyError("등록한 증거 자리에 링크가 있습니다. 파일이 바뀌었습니다 / the registered evidence file was replaced by a link")


def open_evidence(path):
    """File descriptor for reading evidence, which leaves no trace of the reading. A plain read makes Linux note the time of access, and
    that is a write to the disk that holds the file. Refused by the kernel for files of another account: then it is a plain read."""
    unchanged_link(path)
    flags = os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_CLOEXEC", 0)
    if hasattr(os, "O_NOATIME"):
        try:
            return os.open(path, flags | os.O_NOATIME)
        except PermissionError:
            pass
    return os.open(path, flags)


def evidence_file(path):
    """The same as a Python file object."""
    return os.fdopen(open_evidence(path), "rb")


@contextmanager
def copy_to_read(path):
    """A temporary copy for libraries that only take a file name and would open the evidence themselves, with a trace (Linux)."""
    if IS_WINDOWS:
        yield path
        return
    with evidence_file(path) as f, tempfile.NamedTemporaryFile(prefix="dfc-") as t:
        shutil.copyfileobj(f, t, 1 << 20)
        t.flush()
        yield t.name


def _both(d):
    return f"{d['ko']} / {d['en']}"


def is_block_device(path) -> bool:
    if IS_WINDOWS:  # decided from the text: a device is never opened to find out what it is
        return winplat.device_path(path)
    try:
        return stat.S_ISBLK(os.stat(path).st_mode)
    except OSError:
        return False


def require_device_access(path):
    """Gate in front of everything that could touch a real device."""
    if is_block_device(path) and not REAL_DEVICES:
        raise SafetyError(_both(REAL_DEVICES_REASON))


def source_path(path) -> Path:
    """Canonical path of evidence to register. Refuses devices (where disabled) and names that are not plain files."""
    if not IS_WINDOWS:
        return Path(path).resolve()
    text = str(path).strip().strip('"')  # Explorer's "Copy as path" adds quotes
    if not text:
        raise ValueError("경로가 비어 있습니다 / empty path")
    require_device_access(text)
    if winplat.stream_path(text):
        raise SafetyError("파일 이름에 ':'가 있는 대체 데이터 스트림은 증거로 등록할 수 없습니다 / "
                          "alternate data streams cannot be registered as evidence")
    p = Path(winplat.extended(os.path.abspath(text))).resolve()
    require_device_access(p)  # a link may lead to a device
    return Path(winplat.extended(winplat.strip_extended(str(p))))


SYSFS = Path("/sys")
MOUNTINFO = Path("/proc/self/mountinfo")
# File systems that live in memory or on another machine: writing there cannot touch a local disk.
_NOT_LOCAL = {"tmpfs", "ramfs", "nfs", "nfs4", "cifs", "smb3", "9p", "virtiofs", "ceph", "vboxsf", "fuse.sshfs",
              "fuse.vmhgfs-fuse"}
# FUSE programs that open the file system in an image file for writing and do not say in which file. (guestmount shows up as plain "fuse")
_FROM_IMAGES = {"fuse", "fuse.guestmount", "fuse.fuse2fs", "fuse.fuse-ext2", "fuseext2", "fuse.fusefat", "fuse.vmware-mount", "fuse.imagemounter"}
PROC = Path("/proc")


class _Below:
    """What lies below a device or a path: names of whole disks, and (device, inode) of each image file behind a loop device.
    `sure` turns False when a part cannot be told. `holders`: go on to the disk that holds an image file, because what is written
    to a loop device ends up there; for a source only the image itself counts, not everything else on the disk that holds it."""

    def __init__(self, holders):
        self.disks, self.images, self.sure, self.holders, self._seen = set(), set(), True, holders, set()
        self.through = set()  # every /sys folder on the way down: partitions, LVM volumes, disks
        self.virtual = set()  # disks that a program makes out of a file, when nobody can tell out of which

    def device(self, dev):
        p = SYSFS / "dev" / "block" / f"{os.major(dev)}:{os.minor(dev)}"
        if p.exists():
            self._folder(p.resolve())
        else:
            self.sure = False
        return self

    def _folder(self, real):
        """One /sys/devices/.../block/... folder: a partition's disk, the disks below LVM, LUKS and RAID, a loop device's image."""
        self.through.add(real)
        if (real / "partition").exists():
            real = real.parent
            self.through.add(real)
        if real in self._seen:
            return
        self._seen.add(real)
        below = list((real / "slaves").glob("*"))
        for p in below:
            self._folder(p.resolve())
        if not below:
            self.disks.add(real.name)
            backing = real / "loop" / "backing_file"
            if backing.exists():
                self._image(backing.read_text(errors="surrogateescape").rstrip("\n"))
            elif re.match(r"(nbd|ublkb)\d", real.name):
                self._served(real)

    def _served(self, real):
        """A network block device, mostly qemu-nbd over an image file: the files that its program has open are what it writes to."""
        try:
            fds = PROC / (real / "pid").read_text().strip() / "fd"
            found = {(st.st_dev, st.st_ino) for st in map(os.stat, fds.iterdir()) if stat.S_ISREG(st.st_mode)}
        except OSError:  # mostly a program of root: its files are not for us to see
            found = set()
        self.images |= found
        if not found:
            self.virtual.add(real.name)

    def _image(self, path):
        try:
            st = os.stat(path)
        except OSError:  # deleted, or not visible from here: two loop devices over it still name it alike
            self.images.add(path)
            self.sure = False
            return
        if stat.S_ISBLK(st.st_mode):
            self.device(st.st_rdev)
        else:
            self.images.add((st.st_dev, st.st_ino))
            if self.holders:
                self.path(path)

    def path(self, path):
        try:
            dev = os.stat(path).st_dev
            if (SYSFS / "dev" / "block" / f"{os.major(dev)}:{os.minor(dev)}").exists():
                return self.device(dev)
            # btrfs, overlay, network ... use device numbers of their own: ask the mount table instead
            kind, source, options = _mount_of(path)
            if kind in _NOT_LOCAL:
                return self
            if kind == "overlay" and (upper := re.search(r"(?:^|,)upperdir=([^,]+)", options)) and os.path.exists(upper[1]):
                return self.path(upper[1])
            if source and is_block_device(source):
                return self._btrfs(source) if kind == "btrfs" else self.device(os.stat(source).st_rdev)
            if source and os.path.isfile(source):  # a FUSE file system over an image file
                self._image(source)
            elif kind in _FROM_IMAGES:
                self.virtual.add(kind)
        except OSError:
            pass
        self.sure = False
        return self

    def _btrfs(self, source):
        """btrfs may spread over several disks and the mount table names only one of them."""
        dev = os.stat(source).st_rdev
        own = (SYSFS / "dev" / "block" / f"{os.major(dev)}:{os.minor(dev)}").resolve()
        pools = [[p.resolve() for p in pool.iterdir()] for pool in (SYSFS / "fs" / "btrfs").glob("*/devices")]
        members = next((pool for pool in pools if own in pool), None)
        if members is None:
            self.sure = False
        for real in members or [own]:
            self._folder(real)
        return self


def _mount_of(path):
    """(file system type, source, options) of the mount that holds `path`."""
    path, inside = os.path.realpath(path), {}
    for line in MOUNTINFO.read_text(errors="surrogateescape").splitlines():
        left, _, right = line.partition(" - ")
        number, parent, _, _, at = left.split()[:5]
        at, *right = (re.sub(r"\\([0-7]{3})", lambda m: chr(int(m[1], 8)), x) for x in (at, *right.split(" ", 2)))
        if path == at or path.startswith(at.rstrip("/") + "/"):
            inside[number] = (parent, at, right)
    # Walk down from the top as the kernel does. The longest matching path would be wrong: a mount can be covered by a later one
    # on a folder above it.
    found, below = None, [n for n, (parent, _, _) in inside.items() if parent not in inside]
    while below:
        here = min(below, key=lambda n: len(inside[n][1]))
        found = inside.pop(here)[2]
        below = [n for n, (parent, _, _) in inside.items() if parent == here]
    return tuple(found) if found else (None, None, "")


def _disks_of_file(path) -> set | None:
    """Physical disks that writing to `path` can reach. Empty: none of this computer's. None: cannot be told."""
    below = _Below(holders=True).path(path)
    return below.disks if below.sure else None


def disk_of_source(path) -> str | None:
    """Physical disk that holds `path`: the device itself for block devices, else the disk the file lives on."""
    if IS_WINDOWS:
        disks = winplat.disks_of_device(path) if is_block_device(path) else winplat.disks_of_path(path)
        return "+".join(f"PhysicalDrive{n}" for n in sorted(disks)) if disks else None
    disks = _Below(holders=False).device(os.stat(path).st_rdev).disks if is_block_device(path) else _disks_of_file(path)
    return "+".join(sorted(disks)) if disks else None


def _file_id(path):
    try:
        st = os.stat(path)
        return st.st_dev, st.st_ino
    except OSError:  # on an unplugged drive: cannot be what is mounted here
        return None


INSIDE_EVIDENCE = ("저장 위치가 마운트한 증거 이미지 안에 있습니다. 저장하면 증거가 바뀌므로 다른 폴더를 고르세요 / "
                   "the output folder is inside a mounted evidence image, writing there would change the evidence")


def _refuse_same_windows_disk(src, probe):
    """Windows, device source: every disk under both sides must be known and different. Unknown means no."""
    src_disks, out_disks = winplat.disks_of_device(src), winplat.disks_of_path(probe)
    if not src_disks or not out_disks:
        raise SafetyError("원본 또는 저장 위치가 어느 물리 디스크인지 확인할 수 없어 저장을 막았습니다 / "
                          "cannot tell which physical disk the source or the output is on: refusing to write")
    if src_disks & out_disks:
        raise SafetyError(f"원본 디스크(PhysicalDrive{min(src_disks & out_disks)})에 복구 결과를 저장할 수 없습니다 / "
                          "refusing to write results onto the source disk")


def _refuse_inside_evidence(src, probe):
    """Windows: nothing is written to a folder on a mounted image when that image is evidence, or when nobody can tell which file is
    behind the folder."""
    files, sure = winplat.backing_files(probe)
    ids = {_file_id(f) for f in files}
    if ids - {None} & {_file_id(p) for p in (src, *protected_files()) if not is_block_device(p)}:
        raise SafetyError(INSIDE_EVIDENCE)
    if not sure or None in ids:
        raise SafetyError("저장 위치가 가상 디스크이거나 어떤 디스크인지 알 수 없어, 증거 이미지 안인지 확인하지 못했습니다. PC의 디스크나 "
                          "외장 디스크에 있는 다른 폴더를 고르세요 / the output folder is on a virtual or unknown disk, so DFC cannot tell "
                          "whether it is inside an evidence image. Choose a folder on a disk of this PC or on an external disk")


def _check_windows_output_name(path):
    """Win32 gives special meaning to some names; none of them may be a write target."""
    if winplat.device_path(path):
        raise SafetyError("장치 이름에는 저장할 수 없습니다 / refusing to write to a device name")
    if winplat.stream_path(path):  # C:\case\evidence.dd:x would write INTO evidence.dd
        raise SafetyError("':'가 있는 경로(대체 데이터 스트림)에는 저장할 수 없습니다 / "
                          "refusing to write to an alternate data stream")


def check_output_dir(out_dir, source_path):
    """Refuse recovery output on the same physical disk as a block-device source, or inside evidence: the source itself, or a
    registered image file that is mounted (what is written there changes that file)."""
    if IS_WINDOWS:
        _check_windows_output_name(out_dir)
        out_dir = winplat.extended(os.path.abspath(out_dir))
        _check_windows_output_name(out_dir)  # again: "C:CON" only shows its device name once it is a full path
        device = is_block_device(source_path)
        src = Path(source_path) if device else Path(source_path).resolve()
    else:
        src = Path(source_path).resolve()
        device = is_block_device(src)
    out = Path(out_dir).resolve()
    a, b = Path(winplat.strip_extended(str(out))), Path(winplat.strip_extended(str(src)))
    if a == b or b in a.parents:
        raise SafetyError("출력 경로가 원본 증거 경로와 겹칩니다 / output overlaps the evidence path")
    probe = out if out.exists() else next((p for p in out.parents if p.exists()), None)
    if probe is None:  # unplugged drive, unreachable share
        raise SafetyError("저장 위치를 확인할 수 없습니다 / the output location is not available")
    if IS_WINDOWS:
        if device:
            _refuse_same_windows_disk(source_path, probe)
        _refuse_inside_evidence(src, probe)
        return out
    to, images = _Below(holders=True).path(probe), set()
    if device:
        origin = _Below(holders=False).device(os.stat(src).st_rdev)
        if not origin.disks or not to.sure and not origin.images & to.images:
            raise SafetyError("원본 또는 저장 위치가 어느 물리 디스크인지 확인할 수 없어 저장을 막았습니다 / "
                              "cannot tell which physical disk the source or the output is on: refusing to write")
        if origin.disks & to.disks:
            raise SafetyError(f"원본 디바이스({'+'.join(sorted(origin.disks & to.disks))})에 복구 결과를 저장할 수 없습니다 / "
                              "refusing to write results onto the source device")
        images = origin.images
    if to.images and to.images & (images | {_file_id(p) for p in (src, *protected_files())}):
        raise SafetyError(INSIDE_EVIDENCE)
    if to.virtual:
        raise SafetyError(f"저장 위치가 가상 디스크({', '.join(sorted(to.virtual))})이고 어떤 이미지 파일인지 알 수 없어, 증거 이미지 안인지 확인하지 못했습니다. PC의 디스크나 "
                          "외장 디스크에 있는 다른 폴더를 고르세요 / the output folder is on a virtual disk, and nobody can tell which image file is behind "
                          "it: it may be evidence. Choose a folder on a disk of this PC or on an external disk")
    if to.disks and config.DATA_DIR not in (out, *out.parents):  # DFC writes to the disk of its own data folder all the time: said when it is evidence
        for p, size in protected_devices():
            if to.disks & registered_disks(p, size):
                raise SafetyError(f"저장 위치가 증거로 등록한 다른 디스크({p}) 안에 있습니다. 다른 디스크의 폴더를 고르세요 / the output folder is on another disk that "
                                  "is registered as evidence, choose a folder on a different disk")
    return out


def registered_disks(path, size):
    """The disks below a device that was registered as evidence. Empty when it is not connected: the same name with another size is
    another disk, plugged in later."""
    try:
        dev = os.stat(path).st_rdev
        if not is_block_device(path) or size and int((SYSFS / "dev" / "block" / f"{os.major(dev)}:{os.minor(dev)}" / "size").read_text()) * 512 != size:
            return set()
        return _Below(holders=False).device(dev).disks
    except (OSError, ValueError):
        return set()


def _holds(device, below):
    """Whether something that lies on `below` is written to this very device. Another partition of the same disk is not touched by it."""
    for _ in range(20):  # a loop device made on a device is that device
        dev = os.stat(device).st_rdev
        real = (SYSFS / "dev" / "block" / f"{os.major(dev)}:{os.minor(dev)}").resolve()
        if real in below.through:
            return True
        whole = real.parent if (real / "partition").exists() else real
        backing = whole / "loop" / "backing_file"
        if whole in below.through or not backing.exists():
            return False
        device = backing.read_text(errors="surrogateescape").rstrip("\n")
        if not is_block_device(device):
            return bool(({_file_id(device)} - {None} | {device}) & below.images)
    return False


def refuse_own_data(path, device):
    """DFC writes to its data folder all the time: case records, temporary copies, results. Evidence that holds this folder would change with
    every step, so it is not accepted. When nobody can tell what is behind that folder, this is said: the answer is a list of texts for the user."""
    if IS_WINDOWS:
        files, sure = winplat.backing_files(config.DATA_DIR)
        inside = _file_id(path) in {_file_id(f) for f in files} - {None}
    else:
        own = _Below(holders=True).path(config.DATA_DIR)
        sure = not own.virtual and (own.sure or not device)
        if device:
            inside = _holds(path, own)
        else:
            inside = _file_id(path) in own.images - {None}
    if inside:
        raise SafetyError("DFC의 자료 폴더가 이 증거 안에 있습니다. 사건 기록과 임시 파일이 증거에 쓰이므로 받지 않습니다. DFC를 끄고 DFC_DATA_DIR를 다른 디스크의 폴더로 "
                          "정한 뒤 다시 시작하세요 / DFC's data folder is inside this evidence, where case records and temporary files would keep being "
                          "written. Stop DFC, set DFC_DATA_DIR to a folder on another disk and start again")
    return [] if sure else [{
        "ko": "DFC의 자료 폴더가 어느 디스크에 있는지 확인하지 못했습니다(가상 디스크이거나 알 수 없는 저장 방식). 그 폴더가 이 증거 안에 있으면 사건 기록이 증거에 쓰입니다. 자료 폴더를 이 PC의 다른 디스크에 두고 쓰세요",
        "en": "DFC could not tell which disk its data folder is on (a virtual disk or an unknown kind of storage). If that folder is inside this evidence, case "
              "records are written into the evidence: keep the data folder on another disk of this PC"}]


def mounts():
    """(mounted at, device number, read-only, kind, source) of every mount."""
    for line in MOUNTINFO.read_text(errors="surrogateescape").splitlines():
        left, _, right = line.partition(" - ")
        _, _, number, _, at, options = left.split()[:6]
        kind, source, whole = right.split(" ", 2)
        at, source = (re.sub(r"\\([0-7]{3})", lambda m: chr(int(m[1], 8)), x) for x in (at, source))
        yield at, number, "ro" in options.split(",") or "ro" in whole.split(","), kind, source


def surroundings(path, device):
    """What around this evidence can change it without DFC writing to it, as texts for the user. Nothing is read from a disk."""
    try:
        return _windows_surroundings(path) if IS_WINDOWS else _linux_surroundings(path, device)
    except (OSError, ValueError):  # advice, never a reason to refuse evidence
        return []


_WRITABLE = {"ko": "이 증거 파일은 쓰기 가능하게 연결된 다른 디스크에 있습니다. DFC는 증거에 쓰지 않지만, 파일을 읽으면 운영체제가 접근 시각을 적을 수 있습니다. 디스크를 읽기 "
                   "전용으로 연결하거나 복사본으로 분석하세요",
             "en": "This evidence file is on another disk that is connected for writing. DFC does not write to evidence, but the operating system may "
                   "note the time of access when it is read: connect the disk read-only, or analyse a copy"}


def _linux_surroundings(path, device):
    if not device:
        own = _Below(holders=True).path(config.DATA_DIR).disks
        there = _Below(holders=True).path(path)
        _, number, ro = _where(path)
        return [_WRITABLE] * bool(there.disks and not there.disks & own and not ro)
    disks, notes = _Below(holders=False).device(os.stat(path).st_rdev).disks, []
    at = []
    for where, number, ro, kind, source in mounts():
        if not ro and is_block_device(source) and _Below(holders=False).device(os.stat(source).st_rdev).disks & disks:
            at.append(where)
    if at:
        shown = ", ".join(dict.fromkeys(at[:3]))
        notes.append({"ko": f"이 디스크가 쓰기 가능하게 마운트되어 있습니다({shown}). DFC가 쓰지 않아도 운영체제가 내용을 바꿀 수 있습니다. 마운트를 해제하거나 읽기 전용으로 바꾸고 "
                            "쓰기 방지 장치를 쓰세요",
                      "en": f"This disk is mounted for writing ({shown}). The operating system can change it even when DFC does not: unmount it or "
                            "mount it read-only, and use a write blocker"})
    return notes


def _where(path):
    """(mounted at, device number, read-only) of the mount that holds `path`."""
    path, best = os.path.realpath(path), ("", "", False)
    for at, number, ro, *_ in mounts():  # a later mount at the same place covers the earlier one
        if (path == at or path.startswith(at.rstrip("/") + "/")) and len(at) >= len(best[0]):
            best = at, number, ro
    return best


def _windows_surroundings(path):
    there, own = winplat.disks_of_path(path), winplat.disks_of_path(config.DATA_DIR)
    return [_WRITABLE] * bool(there and own and not there & own and winplat.read_only_volume(path) is False)


def check_output_file(path, source_path):
    """Check the actual write target, including links and special files."""
    if IS_WINDOWS:
        _check_windows_output_name(path)
        path = winplat.extended(os.path.abspath(path))
        _check_windows_output_name(path)
    target = Path(path).absolute()
    check_output_dir(target.parent, source_path)
    if target.is_symlink() or winplat.is_reparse(target):
        raise SafetyError("refusing to write through an output symlink")
    if target.exists():
        st = target.stat()
        same = False if IS_WINDOWS and is_block_device(source_path) else target.samefile(source_path)
        if not stat.S_ISREG(st.st_mode) or st.st_nlink > 1 or same:
            raise SafetyError("refusing to write to evidence, a shared inode, or a special file")
    return target


def _windows_name(clean, base):
    """Evidence names may be legal on ext4/NTFS-POSIX yet special to Win32; keep them readable but harmless."""
    clean = "".join("_" if c in winplat.ILLEGAL else c for c in clean).rstrip(". ") or "_unnamed"
    if winplat.is_reserved_name(clean):
        clean = "_" + clean
    room = max(32, winplat.MAX_PLAIN - len(winplat.strip_extended(str(base))) - 1)
    if len(clean) > min(200, room):  # shorten the stem, keep the extension so the file still opens
        stem, dot, ext = clean.rpartition(".")
        ext = dot + ext if stem and len(ext) <= 10 else ""
        clean = clean[:min(200, room) - len(ext)].rstrip(". ") + ext
    return clean


def _fit(clean, chars=200, size=240):
    """Linux limits a name to 255 bytes and a Hangul syllable takes three: shorten the stem, keep the extension."""
    def fits(name):
        return len(name) <= chars and len(name.encode("utf-8", "replace")) <= size
    stem, dot, ext = clean.rpartition(".")
    if not stem or len(ext) > 10:
        stem, dot, ext = clean, "", ""
    while not fits(stem + dot + ext):
        stem = stem[:-1]
    return stem.rstrip(". ") + dot + ext if len(stem + dot + ext) < len(clean) else clean


def safe_join(base, name: str) -> Path:
    """Join an untrusted (evidence-derived) filename under base, defeating ../ and absolute paths."""
    clean = "".join(c if c.isprintable() and c not in "/\\\0" else "_" for c in name).strip(". ") or "_unnamed"
    if IS_WINDOWS:
        base = Path(base).resolve()
        clean = _windows_name(clean, base)
        base = Path(winplat.extended(base / clean)).parent
    p = Path(base) / (clean[:200] if IS_WINDOWS else _fit(clean))
    resolved = p.resolve()
    if p.is_symlink() or Path(base).resolve() not in resolved.parents:
        raise SafetyError("path traversal blocked")
    return resolved
