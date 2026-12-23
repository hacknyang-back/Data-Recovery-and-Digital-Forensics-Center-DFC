"""Original-data protection (master prompt §2.1). Pure read-only by default; outputs never land on the source disk."""
import os
import re
import stat
from pathlib import Path

from . import config


class SafetyError(Exception):
    pass


# Files that no job may write to, whatever output path it was given: every registered evidence file and DFC's own database.
# services.py supplies the evidence paths; this module stays free of the database.
protected_files = lambda: []  # noqa: E731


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
    return (config.DATA_DIR / "cases").resolve() in Path(path).resolve().parents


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


def unchanged_link(path):
    """Evidence is registered by its resolved path. If a link stands there now, the file was swapped: do not follow it."""
    if os.path.islink(path):
        raise SafetyError("등록한 증거 자리에 링크가 있습니다. 파일이 바뀌었습니다 / the registered evidence file was replaced by a link")


def is_block_device(path) -> bool:
    try:
        return stat.S_ISBLK(os.stat(path).st_mode)
    except OSError:
        return False


SYSFS = Path("/sys")
MOUNTINFO = Path("/proc/self/mountinfo")
# File systems that live in memory or on another machine: writing there cannot touch a local disk.
_NOT_LOCAL = {"tmpfs", "ramfs", "nfs", "nfs4", "cifs", "smb3", "9p", "virtiofs", "ceph", "vboxsf", "fuse.sshfs",
              "fuse.vmhgfs-fuse"}


class _Below:
    """What lies below a device or a path: names of whole disks, and (device, inode) of each image file behind a loop device.
    `sure` turns False when a part cannot be told. `holders`: go on to the disk that holds an image file, because what is written
    to a loop device ends up there; for a source only the image itself counts, not everything else on the disk that holds it."""

    def __init__(self, holders):
        self.disks, self.images, self.sure, self.holders, self._seen = set(), set(), True, holders, set()

    def device(self, dev):
        p = SYSFS / "dev" / "block" / f"{os.major(dev)}:{os.minor(dev)}"
        if p.exists():
            self._folder(p.resolve())
        else:
            self.sure = False
        return self

    def _folder(self, real):
        """One /sys/devices/.../block/... folder: a partition's disk, the disks below LVM, LUKS and RAID, a loop device's image."""
        if (real / "partition").exists():
            real = real.parent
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
    disks = _Below(holders=False).device(os.stat(path).st_rdev).disks if is_block_device(path) else _disks_of_file(path)
    return "+".join(sorted(disks)) if disks else None


def _file_id(path):
    try:
        st = os.stat(path)
        return st.st_dev, st.st_ino
    except OSError:  # on an unplugged drive: cannot be what is mounted here
        return None


def check_output_dir(out_dir, source_path):
    """Refuse recovery output on the same physical disk as a block-device source, or inside evidence: the source itself, or a
    registered image file that is mounted (what is written there changes that file)."""
    out = Path(out_dir).resolve()
    src = Path(source_path).resolve()
    if out == src or src in out.parents:
        raise SafetyError("출력 경로가 원본 증거 경로와 겹칩니다 / output overlaps the evidence path")
    probe = out if out.exists() else next(p for p in out.parents if p.exists())
    to, images = _Below(holders=True).path(probe), set()
    if is_block_device(src):
        origin = _Below(holders=False).device(os.stat(src).st_rdev)
        if not origin.disks or not to.sure and not origin.images & to.images:
            raise SafetyError("원본 또는 저장 위치가 어느 물리 디스크인지 확인할 수 없어 저장을 막았습니다 / "
                              "cannot tell which physical disk the source or the output is on: refusing to write")
        if origin.disks & to.disks:
            raise SafetyError(f"원본 디바이스({'+'.join(sorted(origin.disks & to.disks))})에 복구 결과를 저장할 수 없습니다 / "
                              "refusing to write results onto the source device")
        images = origin.images
    if to.images and to.images & (images | {_file_id(p) for p in (src, *protected_files())}):
        raise SafetyError("저장 위치가 마운트한 증거 이미지 안에 있습니다. 저장하면 증거가 바뀌므로 다른 폴더를 고르세요 / "
                          "the output folder is inside a mounted evidence image, writing there would change the evidence")
    return out


def check_output_file(path, source_path):
    """Check the actual write target, including links and special files."""
    target = Path(path).absolute()
    check_output_dir(target.parent, source_path)
    if target.is_symlink():
        raise SafetyError("refusing to write through an output symlink")
    if target.exists():
        st = target.stat()
        if not stat.S_ISREG(st.st_mode) or st.st_nlink > 1 or target.samefile(source_path):
            raise SafetyError("refusing to write to evidence, a shared inode, or a special file")
    return target


def safe_join(base, name: str) -> Path:
    """Join an untrusted (evidence-derived) filename under base, defeating ../ and absolute paths."""
    clean = "".join(c if c.isprintable() and c not in "/\\\0" else "_" for c in name).strip(". ") or "_unnamed"
    p = Path(base) / clean[:200]
    resolved = p.resolve()
    if p.is_symlink() or Path(base).resolve() not in resolved.parents:
        raise SafetyError("path traversal blocked")
    return resolved
