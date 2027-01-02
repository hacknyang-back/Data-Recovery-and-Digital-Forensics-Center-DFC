"""Memory forensics: Volatility 3 (separate process, JSON renderer) + DFC's own symbol-free IOC scan."""
import json
import os
import re
import shutil
import tempfile
from collections import Counter
from contextlib import contextmanager
from pathlib import Path

from .. import engines, safety, winplat

PLUGINS = {"windows": ["windows.info", "windows.pslist", "windows.psscan", "windows.cmdline", "windows.netscan",
                       "windows.malfind", "windows.dlllist"],
           "linux": ["linux.pslist", "linux.psaux", "linux.bash", "linux.sockstat"]}


def vol(dump, plugin, timeout=1800):
    """Run one plugin; returns (rows, command, error). Errors are data (e.g. unsupported OS), never crashes."""
    if not re.fullmatch(r"[a-zA-Z_]\w*(\.\w+)+", str(plugin)):  # it becomes an argument of the program
        raise ValueError(f"not the name of a Volatility plugin: {str(plugin)[:80]!r}")
    # caches and downloaded symbols go to DFC's data folder, not into the program folder or the profile
    cache = engines.config.DATA_DIR / "cache" / "volatility3"
    (cache / "symbols").mkdir(parents=True, exist_ok=True)
    symbols, env = str(cache / "symbols"), None
    if engines.IS_WINDOWS:  # a moved portable folder breaks vol.exe (it stores an absolute path): run the module
        env = {}
        exe = [winplat.python_worker(env), "-X", "utf8", "-c", f"import sys; sys.argv[0] = 'vol'; sys.path.append({engines._volatility_folder()!r}); "
               "from volatility3.cli import main; main()"]
    else:
        exe = [engines.which("vol") or str(engines.config.ROOT / ".venv/bin/vol")]
        # It makes its folder in the profile as soon as it starts, before it reads --cache-path, and may not write there
        profile = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "volatility3" / "symbols"
        env = {"XDG_CACHE_HOME": str(cache.parent)}
        if profile.is_dir():  # symbols that were downloaded before
            symbols += f";{profile}"
    cmd = [*exe, "--cache-path", str(cache), "-s", symbols, "-q", "-f", str(dump), "-r", "json", plugin]
    r = engines.run_on(dump, cmd, timeout=timeout, writes=cache, env=env)
    try:
        rows = json.loads(r.stdout) if r.stdout.strip() else []
    except json.JSONDecodeError:
        rows = []
    err = None
    if r.returncode != 0 or not r.stdout.strip():
        last = [l for l in r.stderr.strip().splitlines() if l.strip()]
        err = last[-1][:300] if last else f"exit {r.returncode}"
        if "symbol_table_name" in err:
            err += (" — 이 메모리에 맞는 심볼을 찾지 못했습니다. 처음 분석할 때는 Microsoft 심볼 서버에 접속해야 합니다 / no symbols for this "
                    "memory image; the first analysis needs access to Microsoft's symbol server")
    return _flatten(rows), cmd, err


@contextmanager
def one_file(files):
    """(path, commands) of a memory image for Volatility, which opens one file: of an image in several parts, a copy that lasts as long as it is used."""
    if len(files) == 1:
        yield files[0], []
        return
    size = sum(map(os.path.getsize, files))
    with tempfile.TemporaryDirectory(prefix="dfc-") as td:
        if shutil.disk_usage(td).free < size + (1 << 30):
            raise OSError(f"나뉜 메모리 이미지를 하나로 이으려면 자료 폴더의 디스크에 {(size >> 30) + 2:,} GB가 비어 있어야 합니다 / joining the parts of this memory image needs "
                          f"{(size >> 30) + 2:,} GB of free space on the disk of the data folder")
        whole = os.path.join(td, "memory.raw")
        with open(whole, "wb") as out:
            for p in files:
                with safety.evidence_file(p) as f:
                    shutil.copyfileobj(f, out, 4 << 20)
        yield whole, [f"join {' + '.join(map(os.path.basename, files))} -> {whole}"]


def _flatten(rows):
    out = []
    for r in rows:
        kids = r.pop("__children", [])
        out.append(r)
        out += _flatten(kids)
    return out


def analyze(dump, os_family="windows", plugins=None, progress=None):
    res, cmds, errors = {}, [], {}
    todo = plugins or PLUGINS[os_family]
    for i, p in enumerate(todo):
        if progress:
            progress(i / len(todo), p)
        rows, cmd, err = vol(dump, p)
        res[p] = rows
        cmds.append(" ".join(cmd))
        if err:
            errors[p] = err
    if os_family == "windows":
        # the comparison needs both lists: with one plugin failed it would call every process hidden (or none)
        both = all(p in res and not errors.get(p) for p in ("windows.pslist", "windows.psscan"))
        res["hidden"] = hidden_processes(res.get("windows.pslist", []), res.get("windows.psscan", [])) if both else None
        res["tree"] = process_tree(res.get("windows.pslist", []) or res.get("windows.psscan", []))
        cmdl = {r["PID"]: r.get("Args") for r in res.get("windows.cmdline", [])}
        for p in res.get("windows.pslist", []):
            p["Args"] = cmdl.get(p["PID"])
    return {"results": res, "errors": errors, "commands": cmds,
            "provenance": engines.provenance("volatility3", cmds)}


def without_volatility():
    """The result while Volatility 3 is not there: no process lists, said so, and the scan for addresses still runs."""
    info = engines.detect("volatility3")
    return {"results": {"hidden": None, "tree": []}, "errors": {}, "commands": [], "missing": info["name"], "install": info["install"],
            "provenance": {"engine": "DFC IOC scan", "version": engines.config.VERSION, "command": "byte scan", "input_sha256": None}}


def hidden_processes(pslist, psscan):
    """Processes found by pool scanning but missing from the active list: unlinked (DKOM) or exited."""
    live = {(p["PID"], p.get("CreateTime")) for p in pslist}
    out = []
    for p in psscan:
        if (p["PID"], p.get("CreateTime")) not in live:
            out.append({**p, "reason": "exited (ExitTime set)" if p.get("ExitTime") else
                        "not in active process list — possibly unlinked (DKOM)"})
    return out


def process_tree(procs):
    by_pid = {p["PID"]: p for p in procs}
    kids = {}
    for p in procs:
        kids.setdefault(p["PPID"] if p["PPID"] in by_pid and p["PPID"] != p["PID"] else None, []).append(p)

    def node(p, depth=0):
        if depth > 64:
            return {"pid": p["PID"], "name": p["ImageFileName"], "children": []}
        return {"pid": p["PID"], "ppid": p["PPID"], "name": p["ImageFileName"], "create": p.get("CreateTime"),
                "children": [node(c, depth + 1) for c in sorted(kids.get(p["PID"], []), key=lambda x: x["PID"])]}
    return [node(p) for p in sorted(kids.get(None, []), key=lambda x: x["PID"])]


# ---------------- symbol-free IOC scan ----------------
_PAT = {
    "url": re.compile(rb"https?://[A-Za-z0-9.\-]{3,253}(?::\d{1,5})?(?:/[\x21-\x7e]{0,200})?"),
    "ipv4": re.compile(rb"(?<![\d.])(?:(?:25[0-5]|2[0-4]\d|1?\d?\d)\.){3}(?:25[0-5]|2[0-4]\d|1?\d?\d)(?![\d.])"),
    "email": re.compile(rb"[A-Za-z0-9._%+\-]{1,64}@[A-Za-z0-9.\-]{1,253}\.[A-Za-z]{2,24}"),
    "pe_header": re.compile(rb"MZ.{58}(?:.{0,512})?This program cannot be run in DOS mode", re.S),
}


def ip_confidence(ip):
    """Dotted quads in memory are often not addresses. Nothing is dropped: low-confidence hits stay visible with why."""
    if ip.startswith(("2.5.", "1.3.6.", "1.2.840.")):
        return {"confidence": "low", "why": {"ko": "X.509/ASN.1 OID 형태", "en": "X.509/ASN.1 OID pattern"}}
    a, b, c, d = map(int, ip.split("."))
    if c == 0 and d == 0 and a < 10:
        return {"confidence": "low", "why": {"ko": "버전 문자열 형태(x.y.0.0)", "en": "version-string pattern (x.y.0.0)"}}
    kind = ("private" if a == 10 or (a == 192 and b == 168) or (a == 172 and 16 <= b < 32)
            else "loopback" if a == 127 else "public")
    return {"confidence": "high", "why": {"ko": {"private": "사설", "loopback": "루프백", "public": "공인"}[kind], "en": kind}}


def _pieces(files, chunk):
    for p in files:
        with safety.evidence_file(p) as f:
            while b := f.read(chunk):
                yield b
    yield b""


def ioc_scan(*files, chunk=16 << 20, top=200, progress=None):
    """Stream the dump (bounded memory; of an image in several files, all of them) and count URL/IP/e-mail strings and embedded PE headers."""
    size = sum(map(os.path.getsize, files))
    counts = {k: Counter() for k in _PAT}
    pe_offsets = []
    tail = 1024  # > longest possible match, so a match starting before the cut is never truncated
    off, overlap = 0, b""
    for buf in _pieces(files, chunk):
        data = overlap + buf
        base = off - len(overlap)
        cut = len(data) if not buf else max(0, len(data) - tail)  # matches starting at/after cut wait for next window
        for k, rx in _PAT.items():
            for m in rx.finditer(data):
                if m.start() >= cut:
                    break
                if k == "pe_header":
                    if len(pe_offsets) < 1000:
                        pe_offsets.append(base + m.start())
                    counts[k]["PE"] += 1
                else:
                    v = m.group().decode("latin-1")
                    if k == "ipv4" and v.startswith(("0.", "255.")):
                        continue  # not a host address
                    counts[k][v] += 1
        if not buf:
            break
        overlap = data[cut:]
        off += len(buf)
        if progress:
            progress(off / size)
    ips = [{"ip": ip, "n": n, **ip_confidence(ip)} for ip, n in counts["ipv4"].most_common()]
    high, low = ([x for x in ips if x["confidence"] == c] for c in ("high", "low"))
    return {"urls": counts["url"].most_common(top), "ipv4": high[:top], "ipv4_low": low[:top],
            # distinct values found: the lists above keep the most frequent `top` of each and the screen says so
            "totals": {"urls": len(counts["url"]), "ipv4": len(high), "ipv4_low": len(low), "emails": len(counts["email"])},
            "emails": counts["email"].most_common(top), "pe_headers": counts["pe_header"]["PE"],
            "pe_offsets": pe_offsets[:100], "scanned": size}
