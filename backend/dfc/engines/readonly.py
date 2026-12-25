"""Run one command that may write only to certain places:  python readonly.py '{"writes": [...], "evidence": [...]}' <command> [arguments]

Linux counterpart of winplat.deny_writes(), which does the same on Windows. TestDisk asks for write access to the evidence even when it only analyses;
with this the kernel (Landlock, Linux 5.13+, no privileges needed) refuses, and TestDisk goes on read-only.
Where the system lets an ordinary account have its own view of the mounts, the files of the evidence are mounted read-only in it as well. That
holds inside a folder the command may write to, and the kernel then does not even note the time of access.
A separate process because the rules cannot be lifted again and DFC runs several threads. Standard library only.
"""
import ctypes
import json
import os
import stat
import struct
import sys

_CREATE_RULESET, _ADD_RULE, _RESTRICT_SELF = 444, 445, 446  # the same numbers on x86-64 and arm64
_WRITE_FILE, _TRUNCATE = 1 << 1, 1 << 14
_CHANGE_FOLDERS = 0x1FF0  # create, remove: files, folders, links, devices ...
_NEWNS, _NEWUSER = 0x20000, 0x10000000
_RDONLY, _REMOUNT, _BIND, _REC, _SLAVE = 1, 32, 4096, 16384, 1 << 19


def possible():
    """Whether this kernel has Landlock."""
    return ctypes.CDLL(None, use_errno=True).syscall(_CREATE_RULESET, None, 0, 1) >= 1


def _own_view(files):
    libc = ctypes.CDLL(None, use_errno=True)
    libc.mount.argtypes = [ctypes.c_char_p, ctypes.c_char_p, ctypes.c_char_p, ctypes.c_ulong, ctypes.c_void_p]
    uid, gid = os.geteuid(), os.getegid()

    def ok(r):
        if r:
            raise OSError(ctypes.get_errno(), "own view of the mounts")
    ok(libc.unshare(_NEWNS | (_NEWUSER if uid else 0)))
    if uid:
        for name, text in (("setgroups", "deny"), ("uid_map", f"{uid} {uid} 1"), ("gid_map", f"{gid} {gid} 1")):
            with open(f"/proc/self/{name}", "w") as f:
                f.write(text)
    # First of all: nothing that follows is seen outside. The other way round it is: a disk that the user unmounts must really be released
    ok(libc.mount(None, b"/", None, _REC | _SLAVE, None))
    for p in map(os.fsencode, files):
        ok(libc.mount(p, p, None, _BIND, None))
        keep = os.statvfs(p).f_flag & (os.ST_NOSUID | os.ST_NODEV | os.ST_NOEXEC)  # the same numbers as those of mount(); not ours to drop
        ok(libc.mount(None, p, None, _REMOUNT | _BIND | _RDONLY | keep, None))


def protect(files):
    """Mount these files read-only for this process and its children. False, and nothing changed, where the system does not allow it: tried
    in a child first, because half of it would leave a process that cannot create files."""
    files = [p for p in files if stat.S_ISREG(os.stat(p).st_mode)]
    if not files:
        return False
    child = os.fork()
    if not child:
        try:
            _own_view(files)
            os._exit(0)
        except BaseException:
            os._exit(1)
    if os.waitpid(child, 0)[1]:
        return False
    _own_view(files)
    return True


def confine(places):
    """From here on this process and its children cannot open anything but `places` (folders and files) for writing.
    Reading is untouched. False when the kernel has no Landlock: the command then runs with the rights DFC has."""
    libc = ctypes.CDLL(None, use_errno=True)
    abi = libc.syscall(_CREATE_RULESET, None, 0, 1)
    if abi < 1:
        return False
    per_file = _WRITE_FILE | (_TRUNCATE if abi >= 3 else 0)
    rules = libc.syscall(_CREATE_RULESET, struct.pack("Q", per_file | _CHANGE_FOLDERS), 8, 0)
    if rules < 0:
        return False
    for path in (*places, "/dev/null"):
        fd = os.open(path, os.O_PATH | os.O_CLOEXEC)
        rights = per_file | (_CHANGE_FOLDERS if stat.S_ISDIR(os.fstat(fd).st_mode) else 0)
        if libc.syscall(_ADD_RULE, rules, 1, struct.pack("=Qi", rights, fd), 0):
            raise OSError(ctypes.get_errno(), "landlock_add_rule", path)
        os.close(fd)
    if libc.prctl(38, 1, 0, 0, 0) or libc.syscall(_RESTRICT_SELF, rules, 0):  # 38 = PR_SET_NO_NEW_PRIVS
        raise OSError(ctypes.get_errno(), "landlock_restrict_self")
    os.close(rules)
    return True


if __name__ == "__main__":
    limits = json.loads(sys.argv[1])
    try:
        protect(limits["evidence"])
    except OSError:  # gone in this moment: the command will say so
        pass
    confine(limits["writes"])
    os.execv(sys.argv[2], sys.argv[2:])
