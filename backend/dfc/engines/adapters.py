"""Adapters for external engines (separate processes only). Each returns structured data plus the exact command."""
import contextlib
import hashlib
import itertools
import json
import os
import re
import tempfile
import xml.etree.ElementTree as ET
from contextlib import contextmanager
from pathlib import Path

from .. import imaging, safety, winplat
from . import IS_WINDOWS, _nobody_writes, detect, readonly, require, run, run_on, short_path, writes_only_in

_PHOTOREC_TYPES = {"jpg": "jpg", "png": "png", "gif": "gif", "pdf": "pdf", "zip": "zip", "doc": "doc", "mp4": "mov",
                   "mov": "mov", "txt": "txt", "exe": "exe", "sqlite": "sqlite"}


def photorec_carve(src, out_dir, types=None, timeout=3600):
    """PhotoRec batch mode over a whole image; results come from its DFXML report."""
    exe = require("photorec")["path"]
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    with _new_folder(out_dir) as work:
        return _photorec(exe, src, out_dir, work, types, timeout)


@contextmanager
def _new_folder(place):
    """An empty folder that a tool works in, so that it needs no right to change what else is there: evidence can lie beside its results.
    Windows: `place` itself, where the evidence is held open against writing instead."""
    if IS_WINDOWS:
        yield Path(place)
        return
    with tempfile.TemporaryDirectory(prefix=".dfc-", dir=place) as td:
        yield Path(td)


def _move_new(p, to):
    try:
        os.link(p, to)  # unlike a rename, it never replaces a file
    except FileExistsError:
        raise
    except OSError:  # FAT and exFAT have no links
        if os.path.lexists(to):
            raise FileExistsError(17, os.strerror(17), str(to)) from None
        os.rename(p, to)


def _recup_folders(place):
    return dict(sorted((int(p.name[6:]), p) for p in place.glob("recup.*") if p.name[6:].isdigit()))


def _photorec(exe, src, out_dir, work, types, timeout):
    opts = "partition_none,fileopt,everything," + (
        "disable," + ",".join(f"{_PHOTOREC_TYPES[t]},enable" for t in types if t in _PHOTOREC_TYPES) + ","
        if types else "enable,") + "search"
    cmd = [exe, "/log", "/d", str(out_dir / "recup"), "/cmd", str(src), opts]
    before = _recup_folders(out_dir)
    try:
        r = run_on(src, [str(work / "recup") if a == str(out_dir / "recup") else a for a in cmd], timeout=timeout, cwd=work, writes=work)
    finally:  # also what it had found until it was stopped
        # recup.1, recup.2 ... with 500 files each. A resumed job runs PhotoRec again, and only the new ones hold the complete result
        new = {f"recup.{n}": p for n, p in _recup_folders(work).items() if work != out_dir or n not in before}
        if work != out_dir:
            first = max(before, default=0) + 1
            for i, (name, p) in enumerate(list(new.items())):
                new[name] = out_dir / f"recup.{first + i}"
                os.rename(p, new[name])
            if (log := work / "photorec.log").exists():
                names = itertools.chain([log.name], (f"photorec.{n}.log" for n in itertools.count(first)))
                with contextlib.suppress(OSError):  # the results count, not its log
                    _move_new(log, out_dir / next(n for n in names if not os.path.lexists(out_dir / n)))
    rep = next((p / "report.xml" for p in new.values() if (p / "report.xml").exists()), None)
    if not rep:
        raise RuntimeError(f"PhotoRec produced no report: {r.stderr[-300:]}")
    if rep.stat().st_size > 256 << 20:  # report is PhotoRec's own output, but bound it anyway
        raise RuntimeError("PhotoRec report too large")
    ns = {"d": "http://www.forensicswiki.org/wiki/Category:Digital_Forensics_XML"}
    files = []
    for fo in ET.parse(rep).getroot().iter():
        if not fo.tag.endswith("fileobject"):
            continue
        name = fo.find("d:filename", ns).text if fo.find("d:filename", ns) is not None else fo.findtext("filename")
        size = int(fo.findtext("d:filesize", namespaces=ns) or fo.findtext("filesize") or 0)
        runs = [(int(b.get("img_offset")), int(b.get("len"))) for b in fo.iter() if b.tag.endswith("byte_run")]
        name = Path(name)  # alone, or with the folder when it is not the first one. Names can come from inside the evidence
        folder = new.get(name.parent.name) if len(name.parts) > 1 else rep.parent
        if not folder or name.name in ("", "..") or (p := folder / name.name).is_symlink():
            continue
        data = p.read_bytes() if p.exists() else b""
        from .. import disk
        files.append({"offset": runs[0][0] if runs else None, "sector": runs[0][0] // 512 if runs else None,
                      "fragments": len(runs), "type": name.suffix.lstrip("."), "size": size,
                      "sha256": hashlib.sha256(data).hexdigest(), "out": str(p),
                      "valid": disk.validate_bytes(name.name, data)})
    if types:  # PhotoRec's batch fileopt is not always honoured: filter to what was asked for
        files = [f for f in files if f["type"] in types or (f["type"] == "mov" and "mp4" in types)]
    return files, cmd


_TD_LINE = re.compile(r"^\s*([*PLDE] )?\s*(\S.*?)\s+(\d+)\s+(\d+)\s+(\d+)\s+(\d+)\s+(\d+)\s+(\d+)\s+(\d+)(?:\s+\[(.*)\])?\s*$")


def link_folder(link, target):
    """Short alias for a folder. Windows: a junction, because symlinks need a privilege normal users lack."""
    if IS_WINDOWS:
        winplat.junction(link, target)
    else:
        Path(link).symlink_to(target)


def unlink_folder(link):
    if IS_WINDOWS:
        if Path(link).is_junction():
            os.rmdir(link)  # removes the junction itself, not what it points to
    else:
        Path(link).unlink(missing_ok=True)


def testdisk_analyze(src, timeout=1800):
    """TestDisk partition search (read-only: analyze without write). Parses the log's search_part results."""
    exe = require("testdisk")["path"]
    if not IS_WINDOWS and not readonly.possible() and os.access(src, os.W_OK):
        raise RuntimeError("TestDisk는 분석만 할 때도 쓰기 권한으로 여는데, 이 커널에는 그것을 막는 기능(Landlock, Linux 5.13부터)이 없습니다. 증거 파일을 읽기 "
                           "전용으로 바꾸면(chmod a-w) 교차 확인을 합니다 / TestDisk opens the evidence for writing even to analyse it, and this kernel "
                           "cannot prevent that (Landlock, Linux 5.13 or newer). It is run once the evidence file is read-only (chmod a-w)")
    cmd = [exe, "/log", "/cmd", str(Path(src).resolve()), "analyze"]  # provenance: the real path
    with tempfile.TemporaryDirectory() as td:
        # TestDisk fails on long image paths (fine at 78 characters, fails at 128): a short link to the folder
        # keeps the file name, so .E01 is still recognised and its .E02… segments sit beside it
        real = Path(src).resolve()
        short = f"d/{real.name}"
        with short_path(real) as reachable:
            try:
                link_folder(Path(td) / "d", Path(reachable).parent)
            except OSError:  # Windows: a junction cannot point to a network share; use the path as it is
                if not IS_WINDOWS:
                    raise
                short = reachable
            try:
                # TestDisk asks for write access even to analyse. The system refuses it (Windows: for as long as this lasts,
                # Linux: for this process), and TestDisk goes on read-only ("(RO)" in its log).
                with winplat.deny_writes(reachable):
                    run(writes_only_in(td, [exe, "/log", "/cmd", short, "analyze"], real), timeout=timeout, cwd=td)
            finally:
                unlink_folder(Path(td) / "d")  # before the temp folder goes: never walk into the evidence folder
        log_file = Path(td) / "testdisk.log"
        log = log_file.read_text(encoding="utf-8", errors="replace") if log_file.exists() else ""
    geo = re.search(r"CHS (\d+) (\d+) (\d+)(?: \(RO\))?, sector size=(\d+)", log)
    if not geo:  # TestDisk did not open the image: say so instead of failing on the parse
        raise RuntimeError("TestDisk could not read the image (no disk geometry in its log): " + log[-300:].strip())
    heads, spt = int(geo.group(2)), int(geo.group(3))
    found, in_search = [], False
    for ln in log.splitlines():
        if ln.startswith("search_part()"):
            in_search = True
            continue
        if ln.startswith("interface_write()"):
            break
        m = _TD_LINE.match(ln) if in_search else None
        if m:
            c, h, s = int(m.group(3)), int(m.group(4)), int(m.group(5))
            found.append({"fs": m.group(2).strip(), "start_lba": (c * heads + h) * spt + (s - 1),
                          "sectors": int(m.group(9)), "label": m.group(10), "engine": "TestDisk"})
    return found, cmd, log


def ddrescue_image(src, dest, timeout=86400, tick=lambda part: None):
    """Two-pass GNU ddrescue: -n (no scraping) then -r1 retries, sharing one mapfile (resumable)."""
    exe = require("ddrescue")["path"]
    safety.require_device_access(src)
    dest = safety.check_output_file(dest, src)
    mapf = safety.check_output_file(str(dest) + ".ddrescue.map", src)
    note = safety.check_output_file(str(dest) + ".source.json", src)
    imaging.refuse_foreign_output(dest, mapf)
    for p in (mapf, note):
        safety.refuse_protected(p)
    reader, saved = imaging.FileReader(src), _read_note(note)
    try:
        rows, partly = _read_ddrescue_map(mapf) if mapf.exists() and dest.exists() else None, False
        if rows is not None:
            partly = imaging.check_same_source(saved, src, reader, dest, rows, tick, short_reads=False)
            try:
                imaging.keep_evidence(dest)
            except imaging.NotContinued:
                if any(s not in "+B" for _, _, s in rows):
                    raise
                return rows, [], str(mapf)  # finished, and evidence by now: nothing writes to it any more
        else:
            safety.refuse_protected(dest)
            mapf.unlink(missing_ok=True)  # a map without its image would skip everything it calls finished
        partly = partly and any(s not in "+B" for _, _, s in rows) or bool(rows and saved and saved.get("partly_compared"))
        note.write_text(json.dumps({**imaging.source_id(src, reader.size), "partly_compared": partly}), encoding="utf-8")
    finally:
        reader.close()
    imaging.to_disk(note)
    direct = ["-d"] if safety.is_block_device(src) else []  # O_DIRECT only makes sense on devices
    cmds = [[exe, *direct, "-n", "-b", "512", str(src), str(dest), str(mapf)],
            [exe, *direct, "-r1", "-b", "512", str(src), str(dest), str(mapf)]]
    # Open before ddrescue writes. When the disk loses data that it had taken, the kernel tells every file that is open at that
    # moment, once. ddrescue is told, says nothing and ends well; a file opened afterwards would hear nothing.
    with open(dest, "ab") as image:
        if not mapf.exists():  # ddrescue may write to these two files and create no other. "Nothing tried yet", as it would write itself
            mapf.write_text(f"0x0  ?  1\n0x0  {reader.size:#x}  ?\n", encoding="utf-8")
        try:
            for c in cmds:
                r = run_on(src, c, timeout=timeout, writes=[dest, mapf], input="q\n")  # quit: when it cannot write its map it asks what to do, and nobody is there
                if r.returncode not in (0,):
                    raise RuntimeError(r.stderr[-400:])
        finally:
            try:
                imaging.sync(image)
            except OSError:  # nobody knows which parts are missing, and the map calls them copied
                imaging.discard(mapf)
                raise
        if dest.stat().st_size < reader.size:  # it ends the file before unreadable sectors at the end of the disk
            os.truncate(dest, reader.size)
            imaging.sync(image)
        imaging.forget(image)
    imaging.forget_closed(dest)
    imaging.to_disk(mapf)
    imaging.names_to_disk(dest.parent)
    return parse_ddrescue_map(mapf.read_text(encoding="utf-8")), cmds, str(mapf)


def _ewf_path(p):
    r"""libewf's tools for Windows are a Cygwin build and only understand POSIX paths: C:\x -> /cygdrive/c/x.
    There is no 260 character limit on that form."""
    if not IS_WINDOWS:
        return str(p)
    p = winplat.strip_extended(str(p)).replace("\\", "/")
    return f"/cygdrive/{p[0].lower()}{p[2:]}" if p[1:2] == ":" else p


def partly_compared(dest):
    return bool((_read_note(Path(str(dest) + ".source.json")) or {}).get("partly_compared"))


def ewf_acquire(src, dest_base, case_number="", examiner="DFC", description="", timeout=86400):
    """Read-only acquisition of an image file or device into EnCase 6 E01 (deflate), with MD5+SHA-1 stored inside.
    Returns (e01_path, ewfacquire stdout, cmd)."""
    exe = require("ewf_tools")["path"]
    safety.require_device_access(src)
    dest_base = Path(dest_base).absolute()
    first_segment = safety.check_output_file(str(dest_base) + ".E01", src)
    first_segment.parent.mkdir(parents=True, exist_ok=True)
    if _segments(dest_base):
        raise imaging.NameTaken("같은 이름의 E01 파일이 이미 있습니다. 새 파일로 처음부터 만들 수 있습니다 / "
                                f"E01 output segment already exists, start a new file: {first_segment.name}")
    cmd = [exe, "-u", "-t", _ewf_path(dest_base), "-f", "encase6", "-c", "deflate:fast", "-d", "sha1", "-S", "1.9GiB",
           "-C", case_number or "-", "-D", description or "-", "-e", examiner, "-E", "-", "-N", "-", "-m", "fixed",
           "-M", "logical", "-b", "64", "-g", "64", _ewf_path(src)]
    with _nobody_writes(src), _new_folder(dest_base.parent) as work:
        r = run(writes_only_in(work, [_ewf_path(work / dest_base.name) if a == _ewf_path(dest_base) else a for a in cmd], src), timeout=timeout)
        if r.returncode != 0:
            raise RuntimeError((r.stderr or r.stdout)[-400:])
        for p in _segments(work / dest_base.name) if work != dest_base.parent else ():
            _move_new(p, dest_base.parent / p.name)
    for p in _segments(dest_base):  # ewfverify must see what the disk holds
        imaging.to_disk(p)
    imaging.names_to_disk(dest_base.parent)
    return str(dest_base) + ".E01", r.stdout, cmd


def _segments(dest_base):
    """Files of an E01 with this name: .E01 to .E99, then .EAA and on."""
    found = []
    for p in dest_base.parent.iterdir():
        stem, sep, suffix = p.name.rpartition(".")
        if sep and stem == dest_base.name and re.fullmatch(r"(?:e[0-9]{2}|[e-z][a-z]{2})", suffix, re.IGNORECASE):
            found.append(p)
    return found


def ewf_unread(out):
    """Sectors that ewfacquire could not read and left empty in the E01, as (first sector, number)."""
    return [(int(a), int(n)) for a, n in re.findall(r"at sector\(s\):\s*(\d+) - \d+ number: (\d+)", out)]


def ewf_verify(e01):
    """ewfverify recomputes the media hash and compares it to the hash stored at acquisition time."""
    exe = str(Path(require("ewf_tools")["path"]).with_name("ewfverify" + Path(require("ewf_tools")["path"]).suffix))
    # Ubuntu's ewfverify (2014) always checks MD5 and -d adds SHA-1. In the 2026 release used on Windows -d replaces the
    # list, and without it every digest stored in the file is checked.
    cmd = [exe, "-q", *([] if IS_WINDOWS else ["-d", "sha1"]), _ewf_path(e01)]
    r = run(writes_only_in(None, cmd, e01), timeout=86400)
    out = r.stdout + r.stderr
    md5 = re.search(r"MD5 hash (?:stored|calculated) in file:\s+([0-9a-f]{32})", out)
    calc = re.search(r"MD5 hash calculated over data:\s+([0-9a-f]{32})", out)
    return {"ok": r.returncode == 0 and "SUCCESS" in out, "md5_stored": md5 and md5.group(1),
            "md5_calculated": calc and calc.group(1), "output": out[-1500:]}, cmd


def _read_note(note):
    try:
        return json.loads(note.read_text(encoding="utf-8"))
    except (OSError, ValueError):  # not there (v0.3.1) or cut off: the copy is compared by content instead
        return None


def _read_ddrescue_map(mapf):
    try:
        rows = parse_ddrescue_map(mapf.read_text(encoding="utf-8"))
        if rows:
            return rows
    except ValueError:
        pass
    return imaging.damaged_map(mapf)


def parse_ddrescue_map(text):
    """ddrescue mapfile -> [[start, end, status]] with DFC status letters (+ ok, B bad, ? untried, - failed)."""
    rows = []
    lines = [l for l in text.splitlines() if l.strip() and not l.startswith("#")]
    for l in lines[1:]:  # first data line is the current position/status
        pos, size, st = l.split()[:3]
        a, n = int(pos, 0), int(size, 0)
        rows.append([a, a + n, {"+": "+", "-": "B", "?": "?", "*": "-", "/": "-"}.get(st, "?")])
    return rows


def smart(device):
    """SMART health for a real device (read-only query). Images have no SMART."""
    safety.require_device_access(device)
    exe = require("smartctl")["path"]
    cmd = [exe, "-a", "-j", str(device)]
    # It asks the drive through its device, which some drives only answer when that is opened for writing. Nothing else is open to it
    r = run(writes_only_in(device, cmd), timeout=60)
    try:
        j = json.loads(r.stdout)
    except json.JSONDecodeError:
        return {"error": r.stderr or r.stdout}, cmd
    attrs = {a["name"]: a["raw"]["value"] for a in j.get("ata_smart_attributes", {}).get("table", [])}
    return {"passed": j.get("smart_status", {}).get("passed"), "model": j.get("model_name"),
            "reallocated": attrs.get("Reallocated_Sector_Ct"), "pending": attrs.get("Current_Pending_Sector"),
            "uncorrectable": attrs.get("Offline_Uncorrectable"), "power_on_hours": j.get("power_on_time", {}).get("hours"),
            "messages": [m.get("string") for m in j.get("smartctl", {}).get("messages", [])]}, cmd


def exiftool(path):
    if not detect("exiftool")["available"]:
        return None, None
    exe = detect("exiftool")["path"]
    cmd = [exe, "-j", "-n", "-G1", str(path)]
    if IS_WINDOWS:  # Perl reads its command line in the ANSI code page; file names go through stdin as UTF-8
        r = run([exe, "-charset", "filename=UTF8", "-@", "-"], timeout=60, input="\n".join(cmd[1:]) + "\n")
    else:
        r = run(writes_only_in(None, cmd, path), timeout=60)
    try:
        return json.loads(r.stdout)[0], cmd
    except (json.JSONDecodeError, IndexError):
        return None, cmd
