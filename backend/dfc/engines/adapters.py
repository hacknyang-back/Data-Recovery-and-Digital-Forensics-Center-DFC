"""Adapters for external engines (separate processes only). Each returns structured data plus the exact command."""
import hashlib
import json
import os
import re
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

from .. import imaging, safety
from . import detect, require, run, writes_only_in

_PHOTOREC_TYPES = {"jpg": "jpg", "png": "png", "gif": "gif", "pdf": "pdf", "zip": "zip", "doc": "doc", "mp4": "mov",
                   "mov": "mov", "txt": "txt", "exe": "exe", "sqlite": "sqlite"}


def photorec_carve(src, out_dir, types=None, timeout=3600):
    """PhotoRec batch mode over a whole image; results come from its DFXML report."""
    exe = require("photorec")["path"]
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    opts = "partition_none,fileopt,everything," + (
        "disable," + ",".join(f"{_PHOTOREC_TYPES[t]},enable" for t in types if t in _PHOTOREC_TYPES) + ","
        if types else "enable,") + "search"
    cmd = [exe, "/log", "/d", str(out_dir / "recup"), "/cmd", str(src), opts]
    r = run(cmd, timeout=timeout, cwd=out_dir)
    rep = next(out_dir.glob("recup*/report.xml"), None)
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
        p = rep.parent / name
        data = p.read_bytes() if p.exists() else b""
        from .. import disk
        files.append({"offset": runs[0][0] if runs else None, "sector": runs[0][0] // 512 if runs else None,
                      "fragments": len(runs), "type": Path(name).suffix.lstrip("."), "size": size,
                      "sha256": hashlib.sha256(data).hexdigest(), "out": str(p),
                      "valid": disk.validate_bytes(name, data)})
    if types:  # PhotoRec's batch fileopt is not always honoured: filter to what was asked for
        files = [f for f in files if f["type"] in types or (f["type"] == "mov" and "mp4" in types)]
    return files, cmd


_TD_LINE = re.compile(r"^\s*([*PLDE] )?\s*(\S.*?)\s+(\d+)\s+(\d+)\s+(\d+)\s+(\d+)\s+(\d+)\s+(\d+)\s+(\d+)(?:\s+\[(.*)\])?\s*$")


def testdisk_analyze(src, timeout=1800):
    """TestDisk partition search (read-only: analyze without write). Parses the log's search_part results."""
    exe = require("testdisk")["path"]
    cmd = [exe, "/log", "/cmd", str(Path(src).resolve()), "analyze"]  # provenance: the real path
    with tempfile.TemporaryDirectory() as td:
        # TestDisk fails on long image paths (fine at 78 characters, fails at 128): a short link to the folder
        # keeps the file name, so .E01 is still recognised and its .E02… segments sit beside it
        real = Path(src).resolve()
        (Path(td) / "d").symlink_to(real.parent)
        # TestDisk asks for write access even to analyse. The system refuses it, and TestDisk goes on read-only ("(RO)" in its log)
        run(writes_only_in(td, [exe, "/log", "/cmd", f"d/{real.name}", "analyze"]), timeout=timeout, cwd=td)
        log_file = Path(td) / "testdisk.log"
        log = log_file.read_text(errors="replace") if log_file.exists() else ""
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


def ddrescue_image(src, dest, timeout=86400):
    """Two-pass GNU ddrescue: -n (no scraping) then -r1 retries, sharing one mapfile (resumable)."""
    exe = require("ddrescue")["path"]
    dest = safety.check_output_file(dest, src)
    mapf = safety.check_output_file(str(dest) + ".ddrescue.map", src)
    note = safety.check_output_file(str(dest) + ".source.json", src)
    imaging.refuse_foreign_output(dest, mapf)
    for p in (dest, mapf, note):
        safety.refuse_protected(p)
    reader = imaging.FileReader(src)
    try:
        rows = _read_ddrescue_map(mapf) if mapf.exists() and dest.exists() else None
        if rows is not None:
            imaging.check_same_source(_read_note(note), src, reader, dest, rows)
        else:
            mapf.unlink(missing_ok=True)  # a map without its image would skip everything it calls finished
        note.write_text(json.dumps(imaging.source_id(src, reader.size)))
    finally:
        reader.close()
    direct = ["-d"] if Path(src).is_block_device() else []  # O_DIRECT only makes sense on devices
    cmds = [[exe, *direct, "-n", "-b", "512", str(src), str(dest), str(mapf)],
            [exe, *direct, "-r1", "-b", "512", str(src), str(dest), str(mapf)]]
    for c in cmds:
        r = run(c, timeout=timeout, input="q\n")  # quit: when it cannot write its map it asks what to do, and nobody is there
        if r.returncode not in (0,):
            raise RuntimeError(r.stderr[-400:])
    if dest.stat().st_size < reader.size:  # it ends the file before unreadable sectors at the end of the disk
        os.truncate(dest, reader.size)
    return parse_ddrescue_map(mapf.read_text()), cmds, str(mapf)


def ewf_acquire(src, dest_base, case_number="", examiner="DFC", description="", timeout=86400):
    """Read-only acquisition of an image file or device into EnCase 6 E01 (deflate), with MD5+SHA-1 stored inside.
    Returns (e01_path, ewfacquire stdout, cmd)."""
    exe = require("ewf_tools")["path"]
    dest_base = Path(dest_base).absolute()
    first_segment = safety.check_output_file(str(dest_base) + ".E01", src)
    first_segment.parent.mkdir(parents=True, exist_ok=True)
    for sibling in first_segment.parent.iterdir():
        stem, sep, suffix = sibling.name.rpartition(".")
        if (sep and stem == dest_base.name
                and re.fullmatch(r"(?:e[0-9]{2}|[e-z][a-z]{2})", suffix, re.IGNORECASE)):
            raise safety.SafetyError("E01 output segment already exists")
    cmd = [exe, "-u", "-t", str(dest_base), "-f", "encase6", "-c", "deflate:fast", "-d", "sha1", "-S", "1.9GiB",
           "-C", case_number or "-", "-D", description or "-", "-e", examiner, "-E", "-", "-N", "-", "-m", "fixed",
           "-M", "logical", "-b", "64", "-g", "64", str(src)]
    r = run(cmd, timeout=timeout)
    if r.returncode != 0:
        raise RuntimeError((r.stderr or r.stdout)[-400:])
    return str(dest_base) + ".E01", r.stdout, cmd


def ewf_unread(out):
    """Sectors that ewfacquire could not read and left empty in the E01, as (first sector, number)."""
    return [(int(a), int(n)) for a, n in re.findall(r"at sector\(s\):\s*(\d+) - \d+ number: (\d+)", out)]


def ewf_verify(e01):
    """ewfverify recomputes the media hash and compares it to the hash stored at acquisition time."""
    exe = str(Path(require("ewf_tools")["path"]).with_name("ewfverify"))
    cmd = [exe, "-q", "-d", "sha1", str(e01)]
    r = run(cmd, timeout=86400)
    out = r.stdout + r.stderr
    md5 = re.search(r"MD5 hash (?:stored|calculated) in file:\s+([0-9a-f]{32})", out)
    calc = re.search(r"MD5 hash calculated over data:\s+([0-9a-f]{32})", out)
    return {"ok": r.returncode == 0 and "SUCCESS" in out, "md5_stored": md5 and md5.group(1),
            "md5_calculated": calc and calc.group(1), "output": out[-1500:]}, cmd


def _read_note(note):
    try:
        return json.loads(note.read_text())
    except (OSError, ValueError):  # not there (v0.3.1) or cut off: the copy is compared by content instead
        return None


def _read_ddrescue_map(mapf):
    try:
        rows = parse_ddrescue_map(mapf.read_text())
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
    exe = require("smartctl")["path"]
    cmd = [exe, "-a", "-j", str(device)]
    r = run(cmd, timeout=60)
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
    cmd = [detect("exiftool")["path"], "-j", "-n", "-G1", str(path)]
    r = run(cmd, timeout=60)
    try:
        return json.loads(r.stdout)[0], cmd
    except (json.JSONDecodeError, IndexError):
        return None, cmd
