"""Windows platform layer: device paths, volume -> physical disk lookup, reparse points, process ownership.

Imported on every OS (the lexical helpers are pure and unit-tested everywhere); Win32 calls happen only on Windows.
Rule for every function here: when a question about a device cannot be answered, say "unknown" (None) and let
safety.py refuse. Nothing in this module reads or writes disk contents: volumes are opened with zero access rights,
which is enough for the two metadata queries below and needs no administrator rights. What a folder is stored on is asked
of the folder itself and of the list of installed devices; no volume or disk is opened for that.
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


def dependency_files(buf: bytes, base: int) -> list:
    r"""Image files in a STORAGE_DEPENDENCY_INFO (version 2, x64) that Windows wrote at address `base`: the file behind a mounted
    VHD, VHDX or ISO, then the parents of a differencing disk, each as \\?\Volume{..}\folder\file. None when an entry is not usable."""
    version, n = struct.unpack_from("<II", buf, 0)
    if version != 2 or not n or len(buf) < 8 + 64 * n:
        return None

    def text(at):
        at -= base
        if not 0 <= at < len(buf) - 1:
            return ""
        end = next((i for i in range(at, len(buf) - 1, 2) if buf[i:i + 2] == b"\0\0"), at)
        return buf[at:end].decode("utf-16-le", "surrogatepass")
    out = []
    for i in range(n):  # flags, provider flags, storage type, level, then: device name, host volume, own volume, path on the host volume
        _, host, _, inside = struct.unpack_from("<4Q", buf, 8 + 64 * i + 32)
        host, inside = text(host), text(inside)
        if not host or not inside:
            return None
        out.append(host.rstrip("\\") + "\\" + inside.lstrip("\\"))
    return out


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
    k32.GetVolumeInformationW.argtypes = [w.LPCWSTR, w.LPWSTR, w.DWORD, w.LPVOID, w.LPVOID, ctypes.POINTER(w.DWORD), w.LPWSTR, w.DWORD]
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
    k32.GetFinalPathNameByHandleW.argtypes = [w.HANDLE, w.LPWSTR, w.DWORD, w.DWORD]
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


def read_only_volume(path):
    """Whether Windows has the volume of this path connected read-only. None when it does not say."""
    if not IS_WINDOWS:
        return None
    root, flags = ctypes.create_unicode_buffer(32768), w.DWORD()
    if not k32.GetVolumePathNameW(os.path.realpath(path), root, len(root)) or \
            not k32.GetVolumeInformationW(root, None, 0, None, None, ctypes.byref(flags), None, 0):
        return None
    return bool(flags.value & 0x00080000)  # FILE_READ_ONLY_VOLUME


def disks_of_device(path):
    r"""Physical disks behind a raw device path: \\.\PhysicalDriveN, \\.\X:, \\?\Volume{guid}. Else None."""
    p = str(path).replace("/", "\\").rstrip("\\")
    m = re.fullmatch(r"\\\\[.?]\\PhysicalDrive(\d+)", p, re.I)
    if m:
        return frozenset({int(m.group(1))})
    if IS_WINDOWS and re.fullmatch(r"\\\\[.?]\\([A-Za-z]:|Volume\{[0-9a-fA-F-]+\})", p):
        return _volume_disks(p)
    return None


# Network file systems (winnetwk.h) whose files are on another computer: SMB, NFS, WebDAV, and the shared folders that VirtualBox,
# VMware and Remote Desktop give to a guest.
_REMOTE = {0x00020000, 0x00420000, 0x002E0000, 0x00250000, 0x003F0000, 0x00360000}


def _remote(h):
    """Whether an open file is on another computer. None: not a network file. False: a network path that leads back to this computer,
    or a kind nobody knows."""
    info = ctypes.create_string_buffer(116)  # FILE_REMOTE_PROTOCOL_INFO
    if not k32.GetFileInformationByHandleEx(h, 13, info, len(info)):
        return None
    protocol, flags = struct.unpack_from("<I", info, 4)[0], struct.unpack_from("<I", info, 16)[0]
    return protocol in _REMOTE and not flags & 1  # REMOTE_PROTOCOL_FLAG_LOOPBACK


def _mounted_from(h):
    """Image files below an open folder of a disk that Windows itself mounted (VHD, VHDX, ISO). []: not such a disk. None: no answer."""
    ask = ctypes.WinDLL("virtdisk").GetStorageDependencyInformation
    ask.argtypes, ask.restype = [w.HANDLE, w.DWORD, w.DWORD, w.LPVOID, ctypes.POINTER(w.DWORD)], w.DWORD
    size = 4096
    for _ in range(4):
        buf, used = ctypes.create_string_buffer(size), w.DWORD()
        struct.pack_into("<I", buf, 0, 2)  # version 2: with the names of the files
        r = ask(h, 1, size, buf, ctypes.byref(used))  # GET_STORAGE_DEPENDENCY_FLAG_HOST_VOLUMES
        if r == 0xC03A0015:  # ERROR_VIRTDISK_NOT_VIRTUAL_DISK
            return []
        if r == 0:
            return dependency_files(buf.raw, ctypes.addressof(buf))
        if r != 122:  # ERROR_INSUFFICIENT_BUFFER
            return None
        size = max(used.value, size * 4)
    return None


class _DevPropKey(ctypes.Structure):
    _fields_ = [("fmtid", ctypes.c_ubyte * 16), ("pid", ctypes.c_uint32)]


# {a45c254e-df1c-4efd-8020-67d146a850e0} 16: DEVPKEY_Device_PDOName, 6: DEVPKEY_Device_Service
_DEVICE = bytes.fromhex("4e255ca41cdffd4e802067d146a850e0")
_DISK_CLASS = "{4d36e967-e325-11ce-bfc1-08002be10318}"


class _Devices:
    """The list of installed devices (Device Manager's data). Reading it opens no device."""

    def __init__(self):
        self.api = ctypes.WinDLL("cfgmgr32")

    def ids(self, which, flags):
        """Device ids of a class (0x300: only what is connected) or the volumes on a disk (0x8: removal relations)."""
        n = ctypes.c_ulong()
        if self.api.CM_Get_Device_ID_List_SizeW(ctypes.byref(n), ctypes.c_wchar_p(which), flags):
            return []
        buf = ctypes.create_unicode_buffer(n.value + 1)
        if self.api.CM_Get_Device_ID_ListW(ctypes.c_wchar_p(which), buf, n, flags):
            return []
        return [x for x in buf[:n.value].split("\0") if x]

    def node(self, device_id):
        n = ctypes.c_uint32()
        return None if self.api.CM_Locate_DevNodeW(ctypes.byref(n), ctypes.c_wchar_p(device_id), 0) else n.value

    def text(self, node, pid):
        key, kind, size = _DevPropKey((ctypes.c_ubyte * 16)(*_DEVICE), pid), ctypes.c_uint32(), ctypes.c_uint32(2048)
        buf = ctypes.create_string_buffer(size.value)
        if node is None or self.api.CM_Get_DevNode_PropertyW(node, ctypes.byref(key), ctypes.byref(kind), buf, ctypes.byref(size), 0):
            return ""
        return buf.raw[:size.value].decode("utf-16-le", "replace").rstrip("\0")

    def above(self, node):
        """(id, driver) of everything a device is connected to, up to the root."""
        out, up, name = [], ctypes.c_uint32(), ctypes.create_unicode_buffer(512)
        while node is not None and not self.api.CM_Get_Parent(ctypes.byref(up), node, 0):
            node = up.value
            if self.api.CM_Get_Device_IDW(node, name, len(name), 0):
                break
            out.append((name.value, self.text(node, 6)))
        return out

    def disks_of(self, volume):
        r"""Ids of the disks that hold a volume, given as \Device\HarddiskVolume3."""
        return [d for d in self.ids(_DISK_CLASS, 0x300)
                if any(self.text(self.node(v), 16).lower() == volume.lower() for v in self.ids(d, 0x8))]


def _hardware(above) -> bool:
    """A disk on a real controller hangs below the ACPI firmware tables (PCI, USB, SD, and the virtual hardware of a virtual machine).
    A disk that a program makes up hangs below the root alone. Storage Spaces does so too, but is known to lie on real disks."""
    return any(i.upper().startswith("ACPI\\") for i, _ in above) or any(s.lower() == "spaceport" for _, s in above)


def backing_files(path):
    r"""(image files, sure) below an existing folder or file: every image file that changes when something is written there. `sure` is
    False when the folder is on a virtual disk (or anything else) and nobody can tell what is behind it. No volume is opened."""
    files, sure, todo, seen = [], True, [str(path)], set()
    while todo:
        h = k32.CreateFileW(extended(todo.pop()), 0x80, 7, None, 3, 0x02000000, None)  # FILE_READ_ATTRIBUTES, share all, folders too
        if h == _INVALID:
            sure = False
            continue
        try:
            remote = _remote(h)
            if remote is not None:
                sure = sure and remote
                continue
            name = ctypes.create_unicode_buffer(32768)
            if not 0 < k32.GetFinalPathNameByHandleW(h, name, len(name), 2) < len(name):  # VOLUME_NAME_NT
                sure = False
                continue
            volume = re.match(r"\\Device\\HarddiskVolume\d+(?=\\|$)", name.value, re.I)
            where = volume[0].lower() if volume else name.value.lower()
            if where in seen:
                continue
            seen.add(where)
            mounted = _mounted_from(h)
        finally:
            k32.CloseHandle(h)
        if mounted:
            files += mounted
            todo += [f.rpartition("\\")[0] + "\\" for f in mounted]  # the image may itself lie on a mounted image
        elif mounted is None or not volume:
            sure = False
        else:
            devices = _Devices()
            disks = devices.disks_of(volume[0])
            sure = sure and bool(disks) and all(_hardware(devices.above(devices.node(d))) for d in disks)
    return files, sure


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


def only_this_account(folder):
    """Takes the rights that a folder inherited from where it lies away from it and everything in it: afterwards this account, the system and the
    administrators of the PC can open it, nobody else. A folder whose rights somebody has set already is left alone. False when that is not possible
    (FAT and exFAT know no rights)."""
    adv = ctypes.WinDLL("advapi32", use_last_error=True)
    ptr = ctypes.POINTER(ctypes.c_void_p)
    adv.GetNamedSecurityInfoW.argtypes = [w.LPCWSTR, ctypes.c_int, w.DWORD, w.LPVOID, w.LPVOID, w.LPVOID, w.LPVOID, ptr]
    adv.SetNamedSecurityInfoW.argtypes = [w.LPCWSTR, ctypes.c_int, w.DWORD, w.LPVOID, w.LPVOID, w.LPVOID, w.LPVOID]
    adv.GetSecurityDescriptorControl.argtypes = [w.LPVOID, ctypes.POINTER(w.WORD), ctypes.POINTER(w.DWORD)]
    adv.GetSecurityDescriptorDacl.argtypes = [w.LPVOID, ctypes.POINTER(w.BOOL), ptr, ctypes.POINTER(w.BOOL)]
    adv.ConvertStringSecurityDescriptorToSecurityDescriptorW.argtypes = [w.LPCWSTR, w.DWORD, ptr, w.LPVOID]
    adv.OpenProcessToken.argtypes = [w.HANDLE, w.DWORD, ctypes.POINTER(w.HANDLE)]
    adv.GetTokenInformation.argtypes = [w.HANDLE, ctypes.c_int, w.LPVOID, w.DWORD, ctypes.POINTER(w.DWORD)]
    adv.ConvertSidToStringSidW.argtypes = [w.LPVOID, ctypes.POINTER(w.LPWSTR)]
    k32.LocalFree.argtypes, k32.LocalFree.restype = [w.LPVOID], w.LPVOID
    path, sd = strip_extended(str(folder)), ctypes.c_void_p()
    if adv.GetNamedSecurityInfoW(path, 1, 4, None, None, None, None, ctypes.byref(sd)):  # SE_FILE_OBJECT, DACL_SECURITY_INFORMATION
        return False
    control, revision = w.WORD(), w.DWORD()
    known = adv.GetSecurityDescriptorControl(sd, ctypes.byref(control), ctypes.byref(revision))
    k32.LocalFree(sd)
    if not known:
        return False
    if control.value & 0x1000:  # SE_DACL_PROTECTED: inherits nothing
        return True
    token, need = w.HANDLE(), w.DWORD()
    if not adv.OpenProcessToken(k32.GetCurrentProcess(), 8, ctypes.byref(token)):  # TOKEN_QUERY
        return False
    try:
        user, name = ctypes.create_string_buffer(256), w.LPWSTR()
        if not adv.GetTokenInformation(token, 1, user, len(user), ctypes.byref(need)) or \
                not adv.ConvertSidToStringSidW(ctypes.c_void_p.from_buffer(user), ctypes.byref(name)):  # TokenUser: begins with the address of the SID
            return False
    finally:
        k32.CloseHandle(token)
    rules = "D:P" + "".join(f"(A;OICI;FA;;;{who})" for who in ("SY", "BA", name.value))  # full control, for files and folders in it too
    k32.LocalFree(name)
    if not adv.ConvertStringSecurityDescriptorToSecurityDescriptorW(rules, 1, ctypes.byref(sd), None):
        return False
    try:
        there, default, dacl = w.BOOL(), w.BOOL(), ctypes.c_void_p()
        return bool(adv.GetSecurityDescriptorDacl(sd, ctypes.byref(there), ctypes.byref(dacl), ctypes.byref(default))) and \
            not adv.SetNamedSecurityInfoW(path, 1, 0x80000004, None, None, dacl, None)  # PROTECTED_DACL | DACL
    finally:
        k32.LocalFree(sd)


def junction(link, target):
    """Folder alias that any account may create (symlinks need a privilege). Remove it with os.rmdir(link)."""
    import _winapi
    _winapi.CreateJunction(strip_extended(str(target)), str(link))


_job = None


def limit_memory(size):
    """From here on this process cannot have more memory than that: what goes beyond is a MemoryError. For a process of its own only."""
    if IS_WINDOWS:
        return _in_job(0x100, size)  # PROCESS_MEMORY
    import resource
    resource.setrlimit(resource.RLIMIT_AS, (size, size))
    return True


def python_worker(env):
    """Return the interpreter whose PID must be waited for or killed. Pass a private child environment."""
    if IS_WINDOWS and sys.prefix != sys.base_prefix:
        # The CPython venv redirector spawns a second process. Killing just the redirector leaves the parser
        # holding the temporary files. Use its interpreter directly, keeping the same environment and packages.
        env["__PYVENV_LAUNCHER__"] = sys.executable
        return sys._base_executable
    return sys.executable


def end_with_parent():
    """For a process that DFC starts to work for it: it ends when DFC does. (Windows: own_process_tree() of DFC sees to that.)"""
    if not IS_WINDOWS:
        ctypes.CDLL(None).prctl(1, 9, 0, 0, 0)  # PR_SET_PDEATHSIG, SIGKILL


def own_process_tree():
    """Put this process in a kill-on-close job object: engines started by DFC cannot outlive it, even after a crash."""
    return _in_job(0x2000) if IS_WINDOWS and not _job else bool(_job)  # KILL_ON_JOB_CLOSE


def _in_job(flags, memory=0):
    global _job
    h = k32.CreateJobObjectW(None, None)
    if not h:
        return False
    info = ctypes.create_string_buffer(144)  # JOBOBJECT_EXTENDED_LIMIT_INFORMATION (x64)
    struct.pack_into("<I", info, 16, flags)  # BasicLimitInformation.LimitFlags
    struct.pack_into("<Q", info, 112, memory)  # ProcessMemoryLimit
    if not k32.SetInformationJobObject(h, 9, info, len(info)) or \
            not k32.AssignProcessToJobObject(h, k32.GetCurrentProcess()):
        k32.CloseHandle(h)
        return False
    _job = h  # never closed: Windows closes it with the process, which ends the children
    return True
