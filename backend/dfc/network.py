"""Network forensics via TShark (subprocess, GPL-isolated) + a deterministic PCAP generator for labs."""
import struct
from collections import Counter, defaultdict

from . import engines, jobs


def _tshark(path, *args, timeout=300, writes=None):
    exe = engines.require("tshark")["path"]
    cmd = [exe, "-n", "-r", str(path), *args]
    out = engines.run_on(path, cmd, timeout=timeout, writes=writes)  # DFC tool environment: user-level TShark needs its libraries
    if out.returncode != 0:
        raise RuntimeError(out.stderr.strip()[:500])
    return cmd, out.stdout


ROWS = 200_000  # of each list; what a real capture of an incident needs is far below
ROOM = 64 << 20  # characters of each list
FIELD = 2_000  # characters of one value


def _fields(path, flt, fields, cmds):
    """One {field: value} for each packet that `flt` lets through, as TShark finds them: nothing is collected here."""
    args = ["-T", "fields", "-E", "separator=\t", "-E", "occurrence=f"]
    if flt:
        args += ["-Y", flt]
    for f in fields:
        args += ["-e", f]
    cmd = [engines.require("tshark")["path"], "-n", "-r", str(path), *args]
    cmds.append(cmd)
    for line in engines.lines_on(path, cmd, timeout=300):
        jobs.stop_here()
        if line.strip():
            values = line.split("\t")
            values += [""] * (len(fields) - len(values))  # the end of a very long line is not there
            yield dict(zip(fields, (v if len(v) <= FIELD else v[:FIELD] + "…" for v in values)))


def _first(rows, what, limits):
    """The rows as a list, as many as there is room for."""
    out, room = [], ROOM
    for r in rows:
        room -= sum(map(len, r.values()))
        if len(out) >= ROWS or room < 0:
            limits.append(f"{what}: 처음 {len(out):,}개까지만 읽었습니다 / only the first {len(out):,} were read")
            break
        out.append(r)
    return out


def analyze(path):
    cmds, limits = [], []
    conv = defaultdict(lambda: {"packets": 0, "bytes": 0, "first": None, "last": None})
    protos, packets, left_out = Counter(), 0, 0
    for r in _fields(path, None, ["frame.time_epoch", "ip.src", "ip.dst", "tcp.srcport", "tcp.dstport",
                                  "udp.srcport", "udp.dstport", "frame.protocols", "frame.len"], cmds):
        packets += 1
        protos[(r["frame.protocols"] or "?").split(":")[-1]] += 1
        if not r["ip.src"]:
            continue
        sp, dp = r["tcp.srcport"] or r["udp.srcport"], r["tcp.dstport"] or r["udp.dstport"]
        a, b = sorted([(r["ip.src"], sp), (r["ip.dst"], dp)])
        k = (a, b, "tcp" if r["tcp.srcport"] else "udp")
        if len(conv) >= ROWS and k not in conv:
            left_out += 1
            continue
        c = conv[k]
        c["packets"] += 1
        c["bytes"] += int(r["frame.len"] or 0)
        t = float(r["frame.time_epoch"])
        c["first"] = min(c["first"] or t, t)
        c["last"] = max(c["last"] or t, t)
    if left_out:
        limits.append(f"대화: 처음 나온 {ROWS:,}개까지만 셌습니다. 패킷 {left_out:,}개가 빠졌습니다 / conversations: only the first {ROWS:,} were counted, {left_out:,} packets "
                      "belong to others")
    conversations = [{"a": f"{a[0]}:{a[1]}", "b": f"{b[0]}:{b[1]}", "proto": p, **v}
                     for (a, b, p), v in sorted(conv.items(), key=lambda kv: -kv[1]["bytes"])]
    dns = _first(_fields(path, "dns.flags.response == 0", ["frame.time_epoch", "ip.src", "dns.qry.name"], cmds), "DNS", limits)
    http = _first(_fields(path, "http.request", ["frame.time_epoch", "ip.src", "ip.dst", "http.request.method",
                                                 "http.host", "http.request.uri", "http.user_agent"], cmds), "HTTP", limits)
    tls = _first(_fields(path, "tls.handshake.extensions_server_name", ["frame.time_epoch", "ip.src", "ip.dst",
                                                                        "tls.handshake.extensions_server_name"], cmds), "TLS SNI", limits)
    return {"packets": packets, "protocols": protos.most_common(), "conversations": conversations,
            "dns": dns, "http": http, "tls": tls, "limits": limits,
            "graph": {"nodes": sorted({x for c in conversations for x in (c["a"].rsplit(":", 1)[0],
                                                                            c["b"].rsplit(":", 1)[0])}),
                      "edges": [{"from": c["a"].rsplit(":", 1)[0], "to": c["b"].rsplit(":", 1)[0],
                                 "bytes": c["bytes"]} for c in conversations]},
            "provenance": engines.provenance("tshark", [" ".join(c) for c in cmds])}


def export_http_objects(path, out_dir):
    cmd, _ = _tshark(path, "-q", "--export-objects", f"http,{out_dir}", writes=out_dir)
    return cmd


# ---------- deterministic PCAP writer (lab data; no capture needed) ----------
def _csum(b):
    if len(b) % 2:
        b += b"\0"
    s = sum(struct.unpack(f"!{len(b) // 2}H", b))
    s = (s >> 16) + (s & 0xFFFF)
    s += s >> 16
    return ~s & 0xFFFF


def _ip(src, dst, proto, payload):
    a = bytes(map(int, src.split(".")))
    b = bytes(map(int, dst.split(".")))
    h = struct.pack("!BBHHHBBH4s4s", 0x45, 0, 20 + len(payload), 0, 0x4000, 64, proto, 0, a, b)
    return h[:10] + struct.pack("!H", _csum(h)) + h[12:] + payload


def _eth(ip):
    return b"\x00\x0c\x29\x11\x22\x33" + b"\x00\x50\x56\xaa\xbb\xcc" + b"\x08\x00" + ip


def _udp(src, dst, sp, dp, data):
    return _ip(src, dst, 17, struct.pack("!HHHH", sp, dp, 8 + len(data), 0) + data)


def _tcp(src, dst, sp, dp, seq, ack, flags, data=b""):
    return _ip(src, dst, 6, struct.pack("!HHIIBBHHH", sp, dp, seq, ack, 0x50, flags, 64240, 0, 0) + data)


def dns_query(name, qid):
    q = b"".join(bytes([len(p)]) + p.encode() for p in name.split(".")) + b"\0"
    return struct.pack("!HHHHHH", qid, 0x0100, 1, 0, 0, 0) + q + b"\x00\x01\x00\x01"


def write_pcap(path, packets):
    """packets: list of (ts, frame_bytes)."""
    with open(path, "wb") as f:
        f.write(struct.pack("<IHHiIII", 0xA1B2C3D4, 2, 4, 0, 0, 65535, 1))
        for ts, fr in packets:
            f.write(struct.pack("<IIII", int(ts), int((ts % 1) * 1e6), len(fr), len(fr)) + fr)


def http_session(t, cli, srv, sport, host, uri, body, ua="Mozilla/5.0"):
    """Full TCP handshake + one HTTP request/response, so tshark dissects it like real traffic."""
    req = f"GET {uri} HTTP/1.1\r\nHost: {host}\r\nUser-Agent: {ua}\r\n\r\n".encode()
    resp = (f"HTTP/1.1 200 OK\r\nContent-Type: application/octet-stream\r\nContent-Length: {len(body)}\r\n\r\n"
            .encode() + body)
    c, s = 1000, 5000
    seq = [
        (t, _tcp(cli, srv, sport, 80, c, 0, 0x02)), (t + .01, _tcp(srv, cli, 80, sport, s, c + 1, 0x12)),
        (t + .02, _tcp(cli, srv, sport, 80, c + 1, s + 1, 0x10)),
        (t + .03, _tcp(cli, srv, sport, 80, c + 1, s + 1, 0x18, req)),
        (t + .05, _tcp(srv, cli, 80, sport, s + 1, c + 1 + len(req), 0x18, resp)),
        (t + .06, _tcp(cli, srv, sport, 80, c + 1 + len(req), s + 1 + len(resp), 0x11)),
        (t + .07, _tcp(srv, cli, 80, sport, s + 1 + len(resp), c + 2 + len(req), 0x11)),
    ]
    return [(ts, _eth(p)) for ts, p in seq]
