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
# File systems that live in memory or on another machine: writing there cannot touch a local disk.
_NOT_LOCAL = {"tmpfs", "ramfs", "nfs", "nfs4", "cifs", "smb3", "9p", "virtiofs", "ceph", "vboxsf", "fuse.sshfs",
              "fuse.vmhgfs-fuse"}


def _physical(real: Path, loops: bool) -> set:
    """Whole disks under one /sys/devices/.../block/... folder: a partition's disk, and the disks below LVM, LUKS and RAID.
    `loops`: also the disk that holds the file behind a loop device (what is written to the loop device ends up there)."""
    if (real / "partition").exists():
        real = real.parent
    below = [p.resolve() for p in (real / "slaves").glob("*")]
    if below:
        return set().union(*(_physical(p, loops) for p in below))
    disks = {real.name}
    backing = real / "loop" / "backing_file"
    if loops and backing.exists():
        holds = _disks_of_file(backing.read_text().rstrip("\n"))
        if holds is None:
            raise OSError(f"cannot tell where the file behind {real.name} is")
        disks |= holds
    return disks


def _disks_of_devnum(dev: int, loops=False) -> set | None:
    """Physical disks behind a major:minor, None when the kernel lists no such block device."""
    p = SYSFS / "dev" / "block" / f"{os.major(dev)}:{os.minor(dev)}"
    return _physical(p.resolve(), loops) if p.exists() else None


def _mount_of(path):
    """(file system type, source, options) of the mount that holds `path`."""
    path, best = os.path.realpath(path), None
    for line in Path("/proc/self/mountinfo").read_text(errors="surrogateescape").splitlines():
        left, _, right = line.partition(" - ")
        at = re.sub(r"\\([0-7]{3})", lambda m: chr(int(m[1], 8)), left.split()[4])
        if (path == at or path.startswith(at.rstrip("/") + "/")) and (not best or len(at) >= len(best[0])):
            best = (at, *right.split(" ", 2))  # a later mount on the same folder covers the earlier one
    return best[1:] if best else (None, None, "")


def _disks_of_file(path) -> set | None:
    """Physical disks that writing to `path` can reach. Empty: none of this computer's. None: cannot be told."""
    try:
        return _local_disks(path)
    except OSError:
        return None


def _local_disks(path):
    disks = _disks_of_devnum(os.stat(path).st_dev, loops=True)
    if disks is not None:
        return disks
    # btrfs, overlay, network ... use device numbers of their own: ask the mount table instead
    kind, source, options = _mount_of(path)
    if kind in _NOT_LOCAL:
        return set()
    if kind == "overlay" and (upper := re.search(r"(?:^|,)upperdir=([^,]+)", options)) and os.path.exists(upper[1]):
        return _disks_of_file(upper[1])
    if source and is_block_device(source):
        disks = _disks_of_devnum(os.stat(source).st_rdev, loops=True)
        for pool in (SYSFS / "fs" / "btrfs").glob("*/devices"):  # btrfs may spread over several disks and mounts name only one
            members = [_physical(p.resolve(), True) for p in pool.iterdir()]
            if disks and any(disks & m for m in members):
                disks = disks.union(*members)
        return disks
    return None


def disk_of_source(path) -> str | None:
    """Physical disk that holds `path`: the device itself for block devices, else the disk the file lives on."""
    disks = _disks_of_devnum(os.stat(path).st_rdev) if is_block_device(path) else _disks_of_file(path)
    return "+".join(sorted(disks)) if disks else None


def check_output_dir(out_dir, source_path):
    """Refuse recovery output on the same physical disk as a block-device source, or inside the evidence itself."""
    out = Path(out_dir).resolve()
    src = Path(source_path).resolve()
    if out == src or src in out.parents:
        raise SafetyError("출력 경로가 원본 증거 경로와 겹칩니다 / output overlaps the evidence path")
    probe = out if out.exists() else next(p for p in out.parents if p.exists())
    if is_block_device(src):
        src_disks, out_disks = _disks_of_devnum(os.stat(src).st_rdev), _disks_of_file(probe)
        if not src_disks or out_disks is None:
            raise SafetyError("원본 또는 저장 위치가 어느 물리 디스크인지 확인할 수 없어 저장을 막았습니다 / "
                              "cannot tell which physical disk the source or the output is on: refusing to write")
        if src_disks & out_disks:
            raise SafetyError(f"원본 디바이스({'+'.join(sorted(src_disks & out_disks))})에 복구 결과를 저장할 수 없습니다 / "
                              "refusing to write results onto the source device")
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
