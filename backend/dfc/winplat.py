"""Windows platform layer: device paths, volume -> physical disk lookup, reparse points, process ownership.

Imported on every OS (the lexical helpers are pure and unit-tested everywhere); Win32 calls happen only on Windows.
Rule for every function here: when a question about a device cannot be answered, say "unknown" (None) and let
safety.py refuse. Nothing in this module reads or writes disk contents: volumes are opened with zero access rights,
which is enough for the two metadata queries below and needs no administrator rights.
"""
import ctypes
import mmap
import os
import re
import struct
import sys
from contextlib import contextmanager

IS_WINDOWS = sys.platform == "win32"

# DOS device names are devices in every folder, with any extension, in any letter case ("nul.txt", "Com1 .log").
_RESERVED = {"CON", "PRN", "AUX", "NUL", "CONIN$", "CONOUT$",
             *(f"{p}{n}" for p in ("COM", "LPT") for n in "123456789\u00b9\u00b2\u00b3")}
ILLEGAL = '<>:"/\\|?*'
MAX_PLAIN = 247  # beyond this, Win32 needs the \\?\ form unless a machine-wide policy is switched on


def is_reserved_name(name: str) -> bool:
    return name.split(".")[0].split(":")[0].rstrip(" ").upper() in _RESERVED


def strip_extended(path: str) -> str:
    r"""\\?\C:\x -> C:\x and \\?\UNC\srv\share -> \\srv\share; anything else is returned unchanged."""
    p = str(path)
    if p[:8].upper() == "\\\\?\\UNC\\":
        return "\\\\" + p[8:]
    if re.match(r"^\\\\\?\\[A-Za-z]:\\", p):
        return p[4:]
    return p


def extended(path) -> str:
    r"""The \\?\ form for paths too long for plain Win32 calls; short paths are left alone."""
    p = str(path)
    if len(p) <= MAX_PLAIN or p.startswith("\\\\?\\"):
        return p
    return "\\\\?\\UNC\\" + p[2:] if p.startswith("\\\\") else "\\\\?\\" + p


def device_path(path) -> bool:
    r"""True when `path` names a device or a raw volume instead of a file: \\.\PhysicalDrive0, \\.\C:, //./D:,
    \\?\Volume{..}, \\?\GLOBALROOT\.., \??\.., \Device\.., NUL, COM1.txt ... Decided from the text alone, so a device is never
    opened just to find out what it is."""
    p = str(path).replace("/", "\\")
    if p.startswith("\\\\.\\") or p.startswith("\\??\\") or p.lower().startswith("\\device\\"):
        return True
    if p.startswith("\\\\?\\"):
        q = strip_extended(p)
        if q == p:  # neither \\?\X:\... nor \\?\UNC\...
            return True
        p = q
    return any(is_reserved_name(c) for c in p.split("\\") if c)


def stream_path(path) -> bool:
    r"""True for an NTFS alternate data stream (C:\x\ev.img:name): it belongs to the file before the colon."""
    p = strip_extended(str(path).replace("/", "\\"))
    return ":" in (p[2:] if re.match(r"^[A-Za-z]:", p) else p)


def volume_extents(buf: bytes) -> list:
    """Disk numbers in a VOLUME_DISK_EXTENTS structure (a spanned volume lists several disks)."""
    n = struct.unpack_from("<I", buf, 0)[0]
    if not n or len(buf) < 8 + 24 * n:
        return []
    return sorted({struct.unpack_from("<I", buf, 8 + 24 * i)[0] for i in range(n)})


if IS_WINDOWS:
    import msvcrt
    from ctypes import wintypes as w
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)

    class _Overlapped(ctypes.Structure):
        _fields_ = [("Internal", ctypes.c_size_t), ("InternalHigh", ctypes.c_size_t), ("Offset", w.DWORD), ("OffsetHigh", w.DWORD), ("hEvent", w.HANDLE)]

    k32.CreateFileW.restype = w.HANDLE
    k32.CreateFileW.argtypes = [w.LPCWSTR, w.DWORD, w.DWORD, w.LPVOID, w.DWORD, w.DWORD, w.HANDLE]
    k32.DeviceIoControl.argtypes = [w.HANDLE, w.DWORD, w.LPVOID, w.DWORD, w.LPVOID, w.DWORD,
                                    ctypes.POINTER(w.DWORD), w.LPVOID]
    k32.CloseHandle.argtypes = [w.HANDLE]
    k32.GetVolumePathNameW.argtypes = [w.LPCWSTR, w.LPWSTR, w.DWORD]
    k32.GetVolumeNameForVolumeMountPointW.argtypes = [w.LPCWSTR, w.LPWSTR, w.DWORD]
    k32.GetFileInformationByHandleEx.argtypes = [w.HANDLE, ctypes.c_int, w.LPVOID, w.DWORD]
    k32.GetCurrentProcess.restype = w.HANDLE
    k32.CreateJobObjectW.restype = w.HANDLE
    k32.CreateJobObjectW.argtypes = [w.LPVOID, w.LPCWSTR]
    k32.SetInformationJobObject.argtypes = [w.HANDLE, ctypes.c_int, w.LPVOID, w.DWORD]
    k32.AssignProcessToJobObject.argtypes = [w.HANDLE, w.HANDLE]
    k32.LockFileEx.argtypes = [w.HANDLE, w.DWORD, w.DWORD, w.DWORD, w.DWORD, w.LPVOID]
    k32.UnlockFileEx.argtypes = [w.HANDLE, w.DWORD, w.DWORD, w.DWORD, w.LPVOID]
    k32.ReOpenFile.argtypes, k32.ReOpenFile.restype = [w.HANDLE, w.DWORD, w.DWORD, w.DWORD], w.HANDLE
    k32.SetFilePointerEx.argtypes = [w.HANDLE, ctypes.c_longlong, w.LPVOID, w.DWORD]
    k32.ReadFile.argtypes = [w.HANDLE, w.LPVOID, w.DWORD, ctypes.POINTER(w.DWORD), w.LPVOID]
    _INVALID = w.HANDLE(-1).value
    _CANNOT = (1, 50, 87)  # ERROR_INVALID_FUNCTION, ERROR_NOT_SUPPORTED, ERROR_INVALID_PARAMETER


def _ioctl(device: str, code: int, size: int):
    """Metadata query on a volume/disk opened with zero access rights. None on any failure."""
    h = k32.CreateFileW(device, 0, 7, None, 3, 0, None)  # access 0, share all, OPEN_EXISTING
    if h == _INVALID:
        return None
    try:
        buf, got = ctypes.create_string_buffer(size), w.DWORD()
        ok = k32.DeviceIoControl(h, code, None, 0, buf, size, ctypes.byref(got), None)
        return buf.raw[:got.value] if ok else None
    finally:
        k32.CloseHandle(h)


def _volume_disks(volume: str):
    r"""\\?\Volume{guid} or \\.\X: -> frozenset of physical disk numbers, None when Windows will not say."""
    raw = _ioctl(volume, 0x00560000, 8 + 24 * 64)  # IOCTL_VOLUME_GET_VOLUME_DISK_EXTENTS
    disks = volume_extents(raw) if raw and len(raw) >= 8 else []
    return frozenset(disks) or None


def disks_of_path(path):
    """Physical disks under an existing file or folder. Follows junctions, symlinks, mount points and SUBST drives.
    None for network shares, RAM disks, unplugged drives and everything else Windows cannot map to a disk."""
    if not IS_WINDOWS:
        return None
    try:
        real = os.path.realpath(path, strict=True)
    except OSError:
        return None
    root, name = ctypes.create_unicode_buffer(32768), ctypes.create_unicode_buffer(64)
    if not k32.GetVolumePathNameW(real, root, len(root)):
        return None
    if not k32.GetVolumeNameForVolumeMountPointW(root, name, len(name)):
        return None
    return _volume_disks(name.value.rstrip("\\"))


def disks_of_device(path):
    r"""Physical disks behind a raw device path: \\.\PhysicalDriveN, \\.\X:, \\?\Volume{guid}. Else None."""
    p = str(path).replace("/", "\\").rstrip("\\")
    m = re.fullmatch(r"\\\\[.?]\\PhysicalDrive(\d+)", p, re.I)
    if m:
        return frozenset({int(m.group(1))})
    if IS_WINDOWS and re.fullmatch(r"\\\\[.?]\\([A-Za-z]:|Volume\{[0-9a-fA-F-]+\})", p):
        return _volume_disks(p)
    return None


@contextmanager
def deny_writes(path):
    """Hold `path` open so that nobody can write to it, not even the engine that is about to read it: Windows itself
    refuses every open for writing while this handle exists. Raises OSError when some program already has it open for writing."""
    if not IS_WINDOWS:
        yield
        return
    h = k32.CreateFileW(extended(os.path.abspath(path)), 0x80000000, 1, None, 3, 0, None)  # GENERIC_READ, share read only
    if h == _INVALID:
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        yield
    finally:
        k32.CloseHandle(h)


def change_time(path):
    """When the file last changed in any way, in 100 ns units: what st_ctime_ns is on Linux. On Windows Python gives the creation
    time there, and a new file under the name of one deleted moments ago even inherits that. None when the file system keeps no
    such time (FAT, some network shares)."""
    h = k32.CreateFileW(extended(os.path.abspath(path)), 0x80, 7, None, 3, 0x02000000, None)  # FILE_READ_ATTRIBUTES, share all
    if h == _INVALID:
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        info = (ctypes.c_longlong * 5)()  # FILE_BASIC_INFO: creation, access, write, change, attributes
        ok = k32.GetFileInformationByHandleEx(h, 0, info, ctypes.sizeof(info))
        return info[3] or None if ok else None
    finally:
        k32.CloseHandle(h)


def _unbuffered(path):
    h = k32.CreateFileW(extended(os.path.abspath(path)), 0x80000000, 7, None, 3, 0x20000000, None)  # read, share all, NO_BUFFERING
    if h == _INVALID:
        raise ctypes.WinError(ctypes.get_last_error())
    return h


def forget(path):
    """Counterpart of posix_fadvise(DONTNEED): the next reads of this file come from the disk. Opening a file without buffering
    makes Windows empty its memory of it, but only while no other handle to it is open: close yours first."""
    try:
        k32.CloseHandle(_unbuffered(path))
    except OSError:  # a file system without unbuffered access: reads stay as good as they were
        pass


def locked(fd, at, n):
    """Whether another program holds a lock on these bytes. Asks for a shared lock and gives it back at once; nothing is read."""
    h, where = msvcrt.get_osfhandle(fd), _Overlapped(Offset=at & 0xFFFFFFFF, OffsetHigh=at >> 32)
    if k32.LockFileEx(h, 1, 0, n, 0, ctypes.byref(where)):  # 1: do not wait
        k32.UnlockFileEx(h, 0, n, 0, ctypes.byref(where))
        return False
    return ctypes.get_last_error() == 33  # ERROR_LOCK_VIOLATION


def read_from_disk(fd, at, n):
    """`n` bytes at `at` of an open file as the disk gives them now, whatever Windows still has in memory. OSError when the disk does
    not answer, None when this file system cannot be asked that way. Asked of the open file and not of its path: behind the path
    there may be a disk that was connected anew, while the file that is being read is gone."""
    page = mmap.PAGESIZE  # such reads must start and end on a sector, in memory too; a page fits every sector size
    start = at // page * page
    size = -(-(at + n - start) // page) * page
    h = k32.ReOpenFile(msvcrt.get_osfhandle(fd), 0x80000000, 7, 0x20000000)
    if h == _INVALID:
        x = ctypes.WinError(ctypes.get_last_error())
        if x.winerror in _CANNOT:
            return None
        raise x
    memory = mmap.mmap(-1, size)
    into = ctypes.c_char.from_buffer(memory)
    try:
        got = w.DWORD()
        if not k32.SetFilePointerEx(h, start, None, 0) or not k32.ReadFile(h, ctypes.addressof(into), size, ctypes.byref(got), None):
            x = ctypes.WinError(ctypes.get_last_error())
            if x.winerror in _CANNOT:
                return None
            raise x
        return memory[at - start:max(at - start, min(got.value, at - start + n))]
    finally:
        k32.CloseHandle(h)
        del into
        memory.close()


def is_reparse(path) -> bool:
    """Symlink, junction, mount point, cloud placeholder ... (lstat, so the link itself is examined)."""
    try:
        return bool(getattr(os.lstat(path), "st_file_attributes", 0) & 0x400)
    except OSError:
        return False


def junction(link, target):
    """Folder alias that any account may create (symlinks need a privilege). Remove it with os.rmdir(link)."""
    import _winapi
    _winapi.CreateJunction(strip_extended(str(target)), str(link))


_job = None


def own_process_tree():
    """Put this process in a kill-on-close job object: engines started by DFC cannot outlive it, even after a crash."""
    global _job
    if not IS_WINDOWS or _job:
        return bool(_job)
    h = k32.CreateJobObjectW(None, None)
    if not h:
        return False
    info = ctypes.create_string_buffer(144)  # JOBOBJECT_EXTENDED_LIMIT_INFORMATION (x64)
    struct.pack_into("<I", info, 16, 0x2000)  # BasicLimitInformation.LimitFlags = KILL_ON_JOB_CLOSE
    if not k32.SetInformationJobObject(h, 9, info, len(info)) or \
            not k32.AssignProcessToJobObject(h, k32.GetCurrentProcess()):
        k32.CloseHandle(h)
        return False
    _job = h  # never closed: Windows closes it with the process, which ends the children
    return True
