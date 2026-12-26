"""Linux artifacts read straight from an ext image through TSK (no mounting): accounts, auth logs, shell history,
cron/systemd persistence, package history, systemd journal (own parser of the documented file format)."""
import json
import re
import struct
import time

import pytsk3

from .. import disk


LOG_LIMIT = 64 << 20


def read_path(fs, path, limit=LOG_LIMIT):
    try:
        f = fs.open(path)
    except disk.UNREADABLE:
        return None
    size = min(f.info.meta.size, limit)
    return f.read_random(0, size) if size else b""


def list_dir(fs, path):
    try:
        d = fs.open_dir(path)
    except disk.UNREADABLE:
        return []
    return [x.info.name.name.decode(errors="replace") for x in d
            if x.info.name.name not in (b".", b"..") and x.info.meta
            and not x.info.name.flags & pytsk3.TSK_FS_NAME_FLAG_UNALLOC]


def accounts(fs):
    passwd = (read_path(fs, "/etc/passwd") or b"").decode(errors="replace")
    shadow = {l.split(":")[0]: l.split(":") for l in (read_path(fs, "/etc/shadow") or b"").decode(errors="replace").splitlines()
              if l.count(":") >= 2}
    group = (read_path(fs, "/etc/group") or b"").decode(errors="replace")
    sudoers = set()
    for l in group.splitlines():
        p = l.split(":")
        if len(p) >= 4 and p[0] in ("sudo", "wheel", "admin"):
            sudoers |= {u for u in p[3].split(",") if u}
    out = []
    for l in passwd.splitlines():
        p = l.split(":")
        if len(p) < 7:
            continue
        sh = shadow.get(p[0])
        flags = []
        if p[2] == "0" and p[0] != "root":
            flags.append({"ko": "UID 0 백도어 계정 의심", "en": "Possible UID 0 backdoor account"})
        if sh and sh[1] not in ("*", "!", "!!", "", "!*") and p[6].endswith(("nologin", "false")):
            flags.append({"ko": "로그인 불가 셸인데 암호가 설정됨", "en": "Password set on a no-login shell"})
        if p[0] in sudoers:
            flags.append({"ko": "sudo 권한", "en": "sudo rights"})
        out.append({"user": p[0], "uid": int(p[2]) if p[2].isdigit() else p[2], "gid": p[3], "home": p[5],
                    "shell": p[6], "has_password": bool(sh and sh[1] not in ("*", "!", "!!", "", "!*")),
                    "last_change_days": sh[2] if sh and len(sh) > 2 else None, "flags": flags})
    return out


_SYSLOG = re.compile(r"^(?P<mon>\w{3})\s+(?P<day>\d+) (?P<t>\d\d:\d\d:\d\d) (?P<host>\S+) (?P<prog>[^\[:]+)(?:\[(?P<pid>\d+)\])?: (?P<msg>.*)$")
_ISO = re.compile(r"^(?P<ts>\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d+)?(?:[+-]\d\d:\d\d|Z)?) (?P<host>\S+) (?P<prog>[^\[:]+)(?:\[(?P<pid>\d+)\])?: (?P<msg>.*)$")
_MONTHS = {m: i for i, m in enumerate("Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split(), 1)}


def _iso_ts(s):
    import datetime as dt
    return dt.datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp()


def syslog_years(stamps, anchor_ts=None, year=None):
    """Assign years to year-less syslog stamps [(month, day, h, m, s)].
    Anchor = the log file's mtime (its last write): the last line belongs to that year, and walking backwards
    every time the month *increases* (Dec seen before Jan) we crossed a New Year. Without an anchor the given
    year is used for the last line. Returns (years, method)."""
    import calendar
    if not stamps:
        return [], None
    if anchor_ts:
        a = time.gmtime(anchor_ts)
        y = a.tm_year
        last = stamps[-1]
        if (last[0], last[1]) > (a.tm_mon, a.tm_mday):  # a line "after" the mtime date must be from last year
            y -= 1
        d = time.strftime('%Y-%m-%d', a)
        method = {"ko": f"파일 mtime({d}) 기준 역방향 연도 추정", "en": f"year inferred backwards from file mtime ({d})"}
    else:
        y = year or time.gmtime().tm_year
        method = {"ko": f"mtime 없음: 마지막 줄을 {y}년으로 가정", "en": f"no mtime: last line assumed to be in {y}"}
    years = [0] * len(stamps)
    for k in range(len(stamps) - 1, -1, -1):
        if k < len(stamps) - 1 and stamps[k][0] > stamps[k + 1][0]:
            y -= 1  # month went up when reading backwards -> previous year
        years[k] = y
    return years, method


def auth_events(text, year=None, anchor_ts=None):
    """Returns (events, assumption). ISO-8601 lines (rsyslog high-precision) carry their own year and zone."""
    import calendar
    parsed = []
    for line in text.splitlines():
        m = _ISO.match(line) or _SYSLOG.match(line)
        if m:
            parsed.append((line, m))
    classic = [(i, m) for i, (_, m) in enumerate(parsed) if not m.groupdict().get("ts")]
    stamps = [(_MONTHS[m.group("mon")], int(m.group("day")), *map(int, m.group("t").split(":"))) for _, m in classic]
    years, method = syslog_years(stamps, anchor_ts, year)
    ts = {}
    for (i, _), st, y in zip(classic, stamps, years):
        ts[i] = calendar.timegm((y, *st))  # zone unknown in classic syslog: treated as UTC (stated)
    ev = []
    for i, (line, m) in enumerate(parsed):
        msg, prog = m.group("msg"), m.group("prog").strip()
        kind = None
        if r := re.search(r"Accepted (\w+) for (\S+) from (\S+) port (\d+)", msg):
            kind = {"type": "ssh.login", "method": r.group(1), "user": r.group(2), "ip": r.group(3)}
        elif r := re.search(r"Failed (\w+) for (invalid user )?(\S+) from (\S+) port", msg):
            kind = {"type": "ssh.fail", "method": r.group(1), "user": r.group(3), "ip": r.group(4),
                    "invalid_user": bool(r.group(2))}
        elif prog == "sudo" and (r := re.search(r"^\s*(\S+) : .*?COMMAND=(.*)$", msg)):
            kind = {"type": "sudo", "user": r.group(1), "command": r.group(2)}
        elif r := re.search(r"new user: name=([^,]+), UID=(\d+)", msg):
            kind = {"type": "user.add", "user": r.group(1), "uid": int(r.group(2))}
        elif r := re.search(r"session opened for user (\S+)", msg):
            kind = {"type": "session.open", "user": r.group(1).split("(")[0]}
        if kind:
            t = ts[i] if i in ts else _iso_ts(m.group("ts"))
            ev.append({"ts": t, "prog": prog, "raw": line, "year_inferred": i in ts, **kind})
    return ev, (method if classic else None)


def brute_force(events, threshold=5):
    """IPs with >= threshold failures; flags success after failures from the same IP (likely compromise)."""
    from collections import defaultdict
    fails, out = defaultdict(list), []
    for e in events:
        if e["type"] == "ssh.fail":
            fails[e["ip"]].append(e)
    for ip, lst in fails.items():
        if len(lst) >= threshold:
            ok = [e for e in events if e["type"] == "ssh.login" and e["ip"] == ip and e["ts"] >= lst[0]["ts"]]
            out.append({"ip": ip, "failures": len(lst), "users_tried": sorted({e["user"] for e in lst}),
                        "first": lst[0]["ts"], "last": lst[-1]["ts"], "then_success": [e["user"] for e in ok]})
    return out


def persistence(fs):
    items = []
    for p in ["/etc/crontab"] + [f"/etc/cron.d/{n}" for n in list_dir(fs, "/etc/cron.d")] + \
             [f"/var/spool/cron/crontabs/{n}" for n in list_dir(fs, "/var/spool/cron/crontabs")]:
        txt = (read_path(fs, p) or b"").decode(errors="replace")
        for l in txt.splitlines():
            if l.strip() and not l.lstrip().startswith("#") and not re.match(r"^\s*\w+=", l):
                items.append({"kind": "cron", "file": p, "entry": l.strip(), "suspicious": _sus(l)})
    for d in ("/etc/systemd/system", "/lib/systemd/system", "/usr/lib/systemd/system"):
        for n in list_dir(fs, d):
            if not n.endswith((".service", ".timer")):
                continue
            txt = (read_path(fs, f"{d}/{n}") or b"").decode(errors="replace")
            ex = re.findall(r"^ExecStart=(.*)$", txt, re.M)
            if ex:
                items.append({"kind": "systemd", "file": f"{d}/{n}", "entry": ex[0], "suspicious": _sus(ex[0])})
    for p in ("/etc/rc.local", "/etc/profile", "/root/.bashrc"):
        txt = (read_path(fs, p) or b"").decode(errors="replace")
        for l in txt.splitlines():
            if _sus(l):
                items.append({"kind": "startup", "file": p, "entry": l.strip(), "suspicious": True})
    return items


_SUS = re.compile(r"(/tmp/|/dev/shm/|/var/tmp/|base64 -d|nc -e|bash -i|"
                  r"/dev/tcp/|\.(x|hidden)/|xmrig|miner|history -c|unset HISTFILE|useradd .*-u 0\b|-o -u 0\b|chattr \+i)", re.I)


_FETCH, _TO_SHELL = re.compile(r"(curl|wget) ", re.I), re.compile(r"\|\s*(ba)?sh", re.I)


def _sus(s):
    # "curl ... | sh" in two steps: as one pattern the time grows with the square of the line, and a line can be 64 MB long
    fetch = _FETCH.search(s)
    return bool(_SUS.search(s) or fetch and _TO_SHELL.search(s, fetch.end()))


def shell_history(fs):
    homes = ["/root"] + [f"/home/{u}" for u in list_dir(fs, "/home")]
    out = []
    for h in homes:
        for name in (".bash_history", ".zsh_history", ".ash_history"):
            txt = read_path(fs, f"{h}/{name}")
            if txt is None:
                continue
            for i, l in enumerate(txt.decode(errors="replace").splitlines()):
                l = l.split(";", 1)[1] if l.startswith(": ") and ";" in l else l  # zsh extended format
                if l.strip():
                    out.append({"file": f"{h}/{name}", "n": i + 1, "command": l, "suspicious": _sus(l)})
    return out


def dpkg_log(fs):
    out = []
    for name in ("dpkg.log", "dpkg.log.1"):
        for l in (read_path(fs, f"/var/log/{name}") or b"").decode(errors="replace").splitlines():
            m = re.match(r"^(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d) (install|upgrade|remove|purge) (\S+) (\S+) (\S+)", l)
            if m:
                out.append({"ts": _utc(m.group(1)), "action": m.group(2), "package": m.group(3),
                            "version": m.group(5)})
    return out


def _utc(s):
    import calendar
    return calendar.timegm(time.strptime(s, "%Y-%m-%d %H:%M:%S"))


def analyze(img, offset, year=None, errors=None, limits=None, room=None):
    errors, limits, room = [] if errors is None else errors, [] if limits is None else limits, room or SHOWN_LIMIT
    fs = pytsk3.FS_Info(img, offset=offset)
    auth, assumptions = [], []
    for name in ("auth.log.1", "auth.log", "secure"):
        t = read_path(fs, f"/var/log/{name}")
        if t:
            if len(t) == LOG_LIMIT:
                limits.append(f"/var/log/{name}: 처음 64 MB까지만 읽었습니다 / only the first 64 MB were read")
            mtime = fs.open(f"/var/log/{name}").info.meta.mtime
            ev, how = auth_events(t.decode(errors="replace"), year, anchor_ts=None if year else mtime)
            auth += ev
            if how:
                assumptions.append({"ko": f"/var/log/{name}: {how['ko']}; 시간대 정보 없음 → UTC로 표시",
                                    "en": f"/var/log/{name}: {how['en']}; no time zone → shown as UTC"})
    auth.sort(key=lambda e: e["ts"])
    journals = Shown(room)
    for d in list_dir(fs, "/var/log/journal"):
        for n in list_dir(fs, f"/var/log/journal/{d}"):
            if n.endswith(".journal"):
                p, short = f"/var/log/journal/{d}/{n}", []
                try:
                    data = read_path(fs, p, limit=256 << 20) or b""
                    got = journal_entries(data, limit=20000, limits=short)
                except Exception as x:  # damaged journal: named, the others are still read
                    errors.append(f"{p}: {str(x) or type(x).__name__}")
                    continue
                journals.add(got)
                limits += [f"{p}: {x}" for x in short]
                if len(got) == 20000 or len(data) == 256 << 20:
                    limits.append(f"{p}: 저널은 파일마다 처음 20,000개(256 MB)까지만 읽습니다 / journal files are read up to 20,000 entries (256 MB)")
    packages = dpkg_log(fs)
    if packages:
        assumptions.append({"ko": "/var/log/dpkg.log: 시간대 정보 없음 → UTC로 표시", "en": "/var/log/dpkg.log: no time zone → shown as UTC"})
    zone = (read_path(fs, "/etc/timezone") or b"").decode(errors="replace").strip()
    if assumptions and re.fullmatch(r"[A-Za-z0-9_+\-/]{1,64}", zone) and zone not in ("Etc/UTC", "UTC"):
        assumptions.append({"ko": f"이 시스템의 시간대 설정은 {zone}입니다. 위 시각은 실제로는 이 시간대의 현지 시각일 수 있습니다",
                            "en": f"this system was set to {zone}: the times above may really be local time in that zone"})
    host = (read_path(fs, "/etc/hostname", limit=400) or b"").decode(errors="replace").strip()
    return {"hostname": host, "os_release": (read_path(fs, "/etc/os-release") or b"").decode(errors="replace")[:400],
            "accounts": fitting(accounts(fs), "/etc/passwd", limits, room // 4), "auth": fitting(auth, "auth.log", limits, room),
            "brute_force": fitting(brute_force(auth), "brute force", limits, room // 4), "persistence": fitting(persistence(fs), "cron, systemd", limits, room // 4),
            "history": fitting(shell_history(fs), "shell history", limits, room // 4), "packages": fitting(packages, "dpkg.log", limits, room // 4),
            "journal": journals.rows(limits), "assumptions": assumptions}


# ---------------- systemd journal (format: systemd/docs JOURNAL_FILE_FORMAT.md) ----------------
OBJ_DATA, OBJ_ENTRY = 1, 3
INCOMPAT_COMPRESSED_XZ, INCOMPAT_COMPRESSED_LZ4, INCOMPAT_KEYED_HASH, INCOMPAT_COMPRESSED_ZSTD, INCOMPAT_COMPACT = \
    1, 2, 4, 8, 16


FIELD_LIMIT = 1 << 20  # one value; what is longer is cut
JOURNAL_LIMIT = 256 << 20  # all values of a file together
NAMED_LIMIT = 4_000_000  # how often the entries of a file name a value: 200 for each of 20,000 entries, real ones have about 25
SHOWN_VALUE = 2_000
SHOWN_LIMIT = 256 << 20  # bytes that the tables of one analysis take in the database, with every value counted as often as it is named


def journal_entries(data: bytes, limit=100_000, limits=None):
    """Parse entries -> [{ts, fields}] walking ENTRY objects; compressed DATA payloads are decoded when the codec
    is available (xz via stdlib, zstd/lz4 if their modules exist) else marked. A few bytes in the file can stand for
    gigabytes, compressed or named again and again, so both one value and all of them have a limit; `limits` says when one was met."""
    if data[:8] != b"LPKSHHRH":
        raise ValueError("not a journal file")
    incompat = struct.unpack_from("<I", data, 12)[0]
    compact = bool(incompat & INCOMPAT_COMPACT)
    header_size = struct.unpack_from("<Q", data, 88)[0]
    arena = struct.unpack_from("<Q", data, 96)[0]
    end = min(len(data), header_size + arena)
    out, off, values, total, cut, named = [], header_size, {}, 0, 0, 0
    while off + 16 <= end and len(out) < limit:
        typ, flags = data[off], data[off + 1]
        size = struct.unpack_from("<Q", data, off + 8)[0]
        if size < 16 or off + size > len(data):
            break
        if typ == OBJ_ENTRY:
            realtime = struct.unpack_from("<Q", data, off + 24)[0]
            items_off = off + 64
            step = 4 if compact else 16
            named += (size - 64) // step
            if named > NAMED_LIMIT:
                if limits is not None:
                    limits.append(f"저널의 항목이 값을 {NAMED_LIMIT:,}번 넘게 가리켜 처음 {len(out):,}개까지만 읽었습니다 / the entries name more than {NAMED_LIMIT:,} values: only "
                                  f"the first {len(out):,} were read")
                break
            fields = {}
            for p in range(items_off, off + size, step):
                ref = struct.unpack_from("<I" if compact else "<Q", data, p)[0]
                if not ref:
                    continue
                if ref not in values:
                    kv = _journal_data(data, ref, compact)
                    cut += bool(kv) and len(kv) >= FIELD_LIMIT
                    total += len(kv or b"")
                    values[ref] = tuple(x.decode(errors="replace") for x in kv.split(b"=", 1)) if kv and b"=" in kv else None
                if values[ref]:
                    k, v = values[ref]
                    fields[k] = v
            if total > JOURNAL_LIMIT:
                if limits is not None:
                    limits.append(f"저널의 내용이 {JOURNAL_LIMIT >> 20} MB를 넘어 처음 {len(out):,}개까지만 읽었습니다(압축 폭탄일 수 있음) / the entries hold "
                                  f"more than {JOURNAL_LIMIT >> 20} MB: only the first {len(out):,} were read (possibly a decompression bomb)")
                break
            out.append({"ts": realtime / 1e6, "ts_us": realtime, "fields": fields})
        off += (size + 7) & ~7
    if cut and limits is not None:
        limits.append(f"저널의 긴 값 {cut:,}개는 처음 {FIELD_LIMIT >> 20} MB까지만 읽었습니다 / {cut:,} long values were read up to {FIELD_LIMIT >> 20} MB")
    return out


class Shown:
    """The first entries, in the order of time, that fit in `room` bytes as they are stored: as JSON, where a Hangul syllable takes 6 bytes and an emoji
    12, and where one long value that every entry names is there every time. When they do not all fit, long values are cut first. What cannot be
    shown is let go when the next journal is added, so that many of them do not fill the memory."""

    def __init__(self, room=SHOWN_LIMIT):
        self.room, self.kept, self.count, self.cutting = room, [], 0, False  # kept: (entry, size)
        self.until = float("inf")  # the time of the first entry that did not fit: no later one is shown, or the table would have a hole there

    def add(self, entries):
        self.count += len(entries)
        entries = [e for e in entries if e["ts"] < self.until]
        rows = self.kept + self._measured(entries)
        if not self.cutting and sum(n for _, n in rows) > self.room:
            self.cutting = True
            rows = self._measured([e for e, _ in self.kept]) + self._measured(entries)
        rows.sort(key=lambda r: r[0]["ts"])
        room = self.room
        for i, (e, n) in enumerate(rows):
            room -= n
            if room < 0:
                self.until = e["ts"]
                del rows[i:]
                break
        self.kept = rows

    def _measured(self, entries):
        """[(entry, size)], with short values once some have to be cut: only as many entries as there is room for."""
        lengths, short, rows, room = {}, {}, [], self.room  # a value that many entries name is measured, and cut, once

        def stored(text):
            n = lengths.get(text)
            if n is None:
                n = lengths[text] = len(json.dumps(text))
            return n

        def cut(text):
            if len(text) <= SHOWN_VALUE:
                return text
            if text not in short:
                short[text] = text[:SHOWN_VALUE] + "…"
            return short[text]
        for e in sorted(entries, key=lambda e: e["ts"]) if self.cutting else entries:
            if self.cutting:
                e = {**e, "fields": {cut(k): cut(v) for k, v in e["fields"].items()}}
            n = 80 + sum(stored(k) + stored(v) + 4 for k, v in e["fields"].items())  # 80: the time and what stands around it
            rows.append((e, n))
            room -= n
            if self.cutting and room < 0:
                break
        return rows

    def rows(self, limits):
        mb = self.room >> 20
        if self.cutting:
            limits.append(f"저널의 내용이 {mb} MB를 넘어 긴 값은 처음 {SHOWN_VALUE:,}자만 표시 / the journal holds more than {mb} MB: "
                          f"long values are shown up to {SHOWN_VALUE:,} characters")
        if len(self.kept) < self.count:
            limits.append(f"저널 {self.count:,}개 중 처음 {len(self.kept):,}개만 표에 표시(내용이 {mb} MB를 넘음) / table shows the first {len(self.kept):,} of "
                          f"{self.count:,} journal entries: they hold more than {mb} MB")
        return [e for e, _ in self.kept]


def shown(entries, limits, room=SHOWN_LIMIT):
    table = Shown(room)
    table.add(entries)
    return table.rows(limits)


def fitting(rows, what, limits, room):
    """The first rows of another table that fit in `room` bytes as they are stored."""
    for i, r in enumerate(rows):
        room -= len(json.dumps(r)) + 2
        if room < 0:
            limits.append(f"{what}: {len(rows):,}개 중 처음 {i:,}개만 표에 표시 / table shows the first {i:,} of {len(rows):,}")
            return rows[:i]
    return rows


def _journal_data(data, off, compact):
    if data[off] != OBJ_DATA:
        return None
    flags = data[off + 1]
    size = struct.unpack_from("<Q", data, off + 8)[0]
    payload_off = off + 64 + (8 if compact else 0)
    raw = data[payload_off:off + size]
    if flags & 1:  # xz
        import lzma
        return lzma.LZMADecompressor(memlimit=128 << 20).decompress(raw, max_length=FIELD_LIMIT)
    if flags & 4:  # zstd
        try:
            import zstandard
            return zstandard.ZstdDecompressor(max_window_size=128 << 20).stream_reader(raw).read(FIELD_LIMIT)
        except ImportError:
            return b"_COMPRESSED=zstd"
    if flags & 2:  # lz4: 8-byte size prefix + block
        try:
            import lz4.block
            n = struct.unpack_from("<Q", raw, 0)[0]
            if n > FIELD_LIMIT:
                return b"_COMPRESSED=lz4"
            return lz4.block.decompress(raw[8:], uncompressed_size=n)
        except ImportError:
            return b"_COMPRESSED=lz4"
    return bytes(raw[:FIELD_LIMIT])
