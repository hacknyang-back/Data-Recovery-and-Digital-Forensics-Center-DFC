"""Run one command that may write only inside one folder:  python readonly.py <folder> <command> [arguments]

Linux counterpart of winplat.deny_writes(), which does the same on Windows. TestDisk asks for write access to the evidence even when it only analyses;
with this the kernel (Landlock, Linux 5.13+, no privileges needed) refuses, and TestDisk goes on read-only.
A separate process because the rules cannot be lifted again and DFC runs several threads. Standard library only.
"""
import ctypes
import os
import struct
import sys

_CREATE_RULESET, _ADD_RULE, _RESTRICT_SELF = 444, 445, 446  # the same numbers on x86-64 and arm64
_WRITE_FILE, _TRUNCATE = 1 << 1, 1 << 14
_CHANGE_FOLDERS = 0x1FF0  # create, remove: files, folders, links, devices ...


def possible():
    """Whether this kernel has Landlock."""
    return ctypes.CDLL(None, use_errno=True).syscall(_CREATE_RULESET, None, 0, 1) >= 1


def confine(folder):
    """From here on this process and its children cannot open anything outside `folder` for writing, or nothing when it is empty.
    Reading is untouched. False when the kernel has no Landlock: the command then runs with the rights DFC has."""
    libc = ctypes.CDLL(None, use_errno=True)
    abi = libc.syscall(_CREATE_RULESET, None, 0, 1)
    if abi < 1:
        return False
    per_file = _WRITE_FILE | (_TRUNCATE if abi >= 3 else 0)
    rules = libc.syscall(_CREATE_RULESET, struct.pack("Q", per_file | _CHANGE_FOLDERS), 8, 0)
    if rules < 0:
        return False
    for path, rights in ((folder, per_file | _CHANGE_FOLDERS), ("/dev/null", per_file)):
        if not path:
            continue
        fd = os.open(path, os.O_PATH | os.O_CLOEXEC)
        if libc.syscall(_ADD_RULE, rules, 1, struct.pack("=Qi", rights, fd), 0):
            raise OSError(ctypes.get_errno(), "landlock_add_rule", path)
        os.close(fd)
    if libc.prctl(38, 1, 0, 0, 0) or libc.syscall(_RESTRICT_SELF, rules, 0):  # 38 = PR_SET_NO_NEW_PRIVS
        raise OSError(ctypes.get_errno(), "landlock_restrict_self")
    os.close(rules)
    return True


if __name__ == "__main__":
    confine(sys.argv[1])
    os.execv(sys.argv[2], sys.argv[2:])
