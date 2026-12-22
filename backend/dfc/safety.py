"""Original-data protection (master prompt §2.1). Pure read-only by default; outputs never land on the source disk."""
import os
import stat
from pathlib import Path

from . import config, winplat

IS_WINDOWS = winplat.IS_WINDOWS
# Windows development build: imaging/analysis of real disks is off until it has been verified on isolated hardware.
REAL_DEVICES = not IS_WINDOWS
REAL_DEVICES_REASON = None if REAL_DEVICES else {
    "ko": "Windows 개발판에서는 실제 디스크·볼륨 직접 분석을 막아 두었습니다. 원본 보호 검증이 실제 장치에서 끝나지 않았기 때문입니다. "
          "이미지 파일(.dd, .img, .E01)로 분석하세요.",
    "en": "The Windows development build does not open real disks or volumes: original-data protection has not been "
          "verified on real devices yet. Analyse an image file (.dd, .img, .E01) instead."}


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


def _in_cases(path):
    root = Path(winplat.strip_extended(str((config.DATA_DIR / "cases").resolve())))
    return root in Path(winplat.strip_extended(str(Path(path).resolve()))).parents


def write_result(path, data, source_path):
    """Write one recovered file. Outside DFC's own case folders an existing file with other content is never replaced."""
    target = check_output_file(path, source_path)
    if target.exists():
        if target.stat().st_size == len(data) and target.read_bytes() == data:
            return target  # a resumed job: already there
        refuse_protected(target)
        if not _in_cases(target):
            raise SafetyError(f"이미 있는 파일은 덮어쓰지 않습니다. 빈 폴더를 고르세요 / will not replace an existing file, choose an empty folder: {target.name}")
    target.write_bytes(data)
    return target


def unchanged_link(path):
    """Evidence is registered by its resolved path. If a link stands there now, the file was swapped: do not follow it."""
    if IS_WINDOWS and not is_block_device(path) and os.path.islink(path):
        raise SafetyError("등록한 증거 자리에 링크가 있습니다. 파일이 바뀌었습니다 / the registered evidence file was replaced by a link")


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


def _disk_of_devnum(dev: int) -> str | None:
    """Map a major:minor to its whole-disk name via sysfs (partition -> parent disk)."""
    p = Path(f"/sys/dev/block/{os.major(dev)}:{os.minor(dev)}")
    if not p.exists():
        return None
    real = p.resolve()
    return real.parent.name if (real / "partition").exists() else real.name


def disk_of_source(path) -> str | None:
    """Physical disk that holds `path`: the device itself for block devices, else the disk the file lives on."""
    if IS_WINDOWS:
        disks = winplat.disks_of_device(path) if is_block_device(path) else winplat.disks_of_path(path)
        return "+".join(f"PhysicalDrive{n}" for n in sorted(disks)) if disks else None
    st = os.stat(path)
    return _disk_of_devnum(st.st_rdev if stat.S_ISBLK(st.st_mode) else st.st_dev)


def _refuse_same_windows_disk(src, probe):
    """Windows, device source: every disk under both sides must be known and different. Unknown means no."""
    src_disks, out_disks = winplat.disks_of_device(src), winplat.disks_of_path(probe)
    if not src_disks or not out_disks:
        raise SafetyError("원본 또는 저장 위치가 어느 물리 디스크인지 확인할 수 없어 저장을 막았습니다 / "
                          "cannot tell which physical disk the source or the output is on: refusing to write")
    if src_disks & out_disks:
        raise SafetyError(f"원본 디스크(PhysicalDrive{min(src_disks & out_disks)})에 복구 결과를 저장할 수 없습니다 / "
                          "refusing to write results onto the source disk")


def _check_windows_output_name(path):
    """Win32 gives special meaning to some names; none of them may be a write target."""
    if winplat.device_path(path):
        raise SafetyError("장치 이름에는 저장할 수 없습니다 / refusing to write to a device name")
    if winplat.stream_path(path):  # C:\case\evidence.dd:x would write INTO evidence.dd
        raise SafetyError("':'가 있는 경로(대체 데이터 스트림)에는 저장할 수 없습니다 / "
                          "refusing to write to an alternate data stream")


def check_output_dir(out_dir, source_path):
    """Refuse recovery output on the same physical disk as a block-device source, or inside the evidence itself."""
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
    if device:
        if IS_WINDOWS:
            _refuse_same_windows_disk(source_path, probe)
            return out
        src_disk = disk_of_source(src)
        out_disk = _disk_of_devnum(os.stat(probe).st_dev)
        if src_disk and out_disk and src_disk == out_disk:
            raise SafetyError(f"원본 디바이스({src_disk})에 복구 결과를 저장할 수 없습니다 / "
                              "refusing to write results onto the source device")
    return out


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


def safe_join(base, name: str) -> Path:
    """Join an untrusted (evidence-derived) filename under base, defeating ../ and absolute paths."""
    clean = "".join(c if c.isprintable() and c not in "/\\\0" else "_" for c in name).strip(". ") or "_unnamed"
    if IS_WINDOWS:
        base = Path(base).resolve()
        clean = _windows_name(clean, base)
        base = Path(winplat.extended(base / clean)).parent
    p = Path(base) / clean[:200]
    resolved = p.resolve()
    if p.is_symlink() or Path(base).resolve() not in resolved.parents:
        raise SafetyError("path traversal blocked")
    return resolved
