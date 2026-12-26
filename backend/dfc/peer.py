"""Who is at the other end of a connection from this PC (Linux)? 127.0.0.1 is shared by every account, and DFC has no login: without this, any
other account of the PC could read the cases and, with the rights of the person who runs DFC, any file of theirs.

The kernel knows which account opened the other end. It is asked for exactly that one connection (NETLINK_SOCK_DIAG, what `ss` uses); where that
is missing, the list in /proc/net/tcp says the same. No password, no key in the address: whoever runs DFC notices nothing.
Windows does not say so: api.require_key() instead. The program opens its own window with an address that holds a key, and `dfc serve` prints it.
"""
import os
import socket
import struct

_DIAG = 4  # NETLINK_SOCK_DIAG
_BY_FAMILY = 20  # SOCK_DIAG_BY_FAMILY


def _pack(host):
    return socket.inet_pton(socket.AF_INET, host).ljust(16, b"\0")


def _ask_kernel(client, server):
    """(uid, inode) of the client's socket, None when there is no such connection. OSError where the kernel cannot be asked this way."""
    ids = struct.pack("!HH16s16sI", client[1], server[1], _pack(client[0]), _pack(server[0]), 0) + b"\xff" * 8
    ask = struct.pack("=BBBBI", socket.AF_INET, socket.IPPROTO_TCP, 0, 0, 0xFFFFFFFF) + ids
    with socket.socket(socket.AF_NETLINK, socket.SOCK_RAW | socket.SOCK_CLOEXEC, _DIAG) as s:
        s.settimeout(2)
        s.sendto(struct.pack("=IHHII", 16 + len(ask), _BY_FAMILY, 1, 1, 0) + ask, (0, 0))
        answer = s.recv(8192)
    kind = struct.unpack_from("=H", answer, 4)[0]
    if kind == 2:  # NLMSG_ERROR
        code = -struct.unpack_from("=i", answer, 16)[0]
        if code == 2 and _listed() is not None:  # ENOENT: no such connection, or no such part of the kernel. The list tells which
            return _in_list(client, server)
        raise OSError(code, os.strerror(code))
    return struct.unpack_from("=II", answer, 16 + 4 + 48 + 12)


def _listed():
    rows = []
    for name in ("tcp", "tcp6"):  # a program that speaks both sees 127.0.0.1 as ::ffff:127.0.0.1
        try:
            with open(f"/proc/net/{name}", encoding="ascii") as f:
                rows += f.readlines()[1:]
        except OSError:
            pass
    return rows or None


def _in_list(client, server):
    def text(end):
        return f"{struct.unpack('=I', socket.inet_aton(end[0]))[0]:08X}:{end[1]:04X}"
    want = text(client), text(server)
    for row in _listed() or ():
        c = row.split()
        if (c[1][-13:], c[2][-13:]) == want:
            return int(c[7]), int(c[9])
    return None


def may_use(client, server, own=None):
    """False for a connection by an account that is neither the one that runs DFC nor root. Also when the other end has already been closed:
    then nobody can tell whose it was. Every address is asked about, not only 127.x: a program of this PC can reach 127.0.0.1 from the address
    the PC has in the network. DFC asks only while it has no key, and then nobody but this PC can connect."""
    if not hasattr(socket, "AF_NETLINK") or client and client[0] == "testclient":  # Starlette's TestClient calls without a connection
        return True
    if not client or not server:
        return False
    try:
        found = _ask_kernel(client, server)
    except (OSError, struct.error):
        if _listed() is None:
            return True  # a system that says nothing about its connections
        try:
            found = _in_list(client, server)
        except OSError:  # no IPv4 address
            return False
    if not found:
        return False
    uid, inode = found
    return bool(inode) and uid in (0, os.geteuid() if own is None else own)
