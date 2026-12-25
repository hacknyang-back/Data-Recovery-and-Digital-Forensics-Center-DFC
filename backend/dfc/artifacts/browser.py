"""Browser history (Chrome/Edge/Chromium 'History', Firefox places.sqlite) and file metadata (EXIF/GPS, OOXML, PDF).
SQLite databases are copied out of the evidence and opened read-only + immutable."""
import os
import re
import sqlite3
import tempfile
import time
import zipfile
from pathlib import Path

import pytsk3

from .. import disk
from ..engines import adapters

CHROME_EPOCH = 11644473600


QUERY_SECONDS = 120


def _temp_copy(data, suffix):
    fd, p = tempfile.mkstemp(suffix=suffix)
    try:
        with os.fdopen(fd, "wb") as f:  # all of it or an error: os.write() may store a part and say nothing
            f.write(data)
    except OSError:
        os.unlink(p)
        raise
    return p


def _open_copy(data):
    p = _temp_copy(data, ".sqlite")
    c = sqlite3.connect(Path(p).as_uri() + "?mode=ro&immutable=1", uri=True)
    c.execute("PRAGMA trusted_schema=OFF")
    end = time.monotonic() + QUERY_SECONDS  # a crafted database can hold a query that never ends
    c.set_progress_handler(lambda: time.monotonic() > end, 100_000)
    return p, c


def parse_history(data, source):
    if not data.startswith(b"SQLite format 3\0"):
        return None
    p, c = _open_copy(data)
    try:
        tables = {r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        visits, downloads = [], []
        if {"urls", "visits"} <= tables:
            browser = "Chromium"
            for url, title, t, tr in c.execute(
                    "SELECT u.url, u.title, v.visit_time, v.transition FROM visits v JOIN urls u ON u.id=v.url "
                    "ORDER BY v.visit_time"):
                visits.append({"ts": t / 1e6 - CHROME_EPOCH if t else None, "url": url, "title": title,
                               "typed": (tr & 0xFF) == 1, "source": source, "browser": browser})
            if "downloads" in tables:
                q = ("SELECT d.target_path, d.start_time, d.total_bytes, d.state, c.url FROM downloads d "
                     "LEFT JOIN downloads_url_chains c ON c.id=d.id AND c.chain_index=0") if "downloads_url_chains" in tables else \
                    "SELECT target_path, start_time, total_bytes, state, NULL FROM downloads"
                for target, t, size, state, url in c.execute(q):
                    downloads.append({"ts": t / 1e6 - CHROME_EPOCH if t else None, "target": target, "size": size,
                                      "url": url, "complete": state == 1, "source": source, "browser": browser})
        elif {"moz_places", "moz_historyvisits"} <= tables:
            browser = "Firefox"
            for url, title, t, vt in c.execute(
                    "SELECT p.url, p.title, v.visit_date, v.visit_type FROM moz_historyvisits v "
                    "JOIN moz_places p ON p.id=v.place_id ORDER BY v.visit_date"):
                visits.append({"ts": t / 1e6 if t else None, "url": url, "title": title, "typed": vt == 2,
                               "source": source, "browser": browser})
        else:
            return None
        return {"browser": browser, "visits": visits, "downloads": downloads}
    finally:
        c.close()
        os.unlink(p)


def find_browser_dbs(img, offset, errors=None, limits=None):
    fs = pytsk3.FS_Info(img, offset=offset)
    out = []
    for path, f in disk.walk(fs, limits=limits):
        if f.info.meta and f.info.meta.type == pytsk3.TSK_FS_META_TYPE_REG and \
                f.info.name.name in (b"History", b"places.sqlite") and f.info.meta.size < (512 << 20):
            try:
                r = parse_history(f.read_random(0, f.info.meta.size), path)
            except Exception as x:  # damaged, deleted or crafted database: say which one, read the others
                if errors is None:
                    raise
                errors.append(f"{path}: {str(x) or type(x).__name__}")
                continue
            if r:
                r["path"] = path
                r["deleted"] = bool(f.info.name.flags & pytsk3.TSK_FS_NAME_FLAG_UNALLOC)
                out.append(r)
    return out


# ---------------- file metadata ----------------
def exif_pillow(data):
    import io

    from PIL import Image
    try:
        im = Image.open(io.BytesIO(data))
        ex = im.getexif()
    except Exception:
        return None
    out = {"make": ex.get(0x010F), "model": ex.get(0x0110), "datetime": ex.get_ifd(0x8769).get(0x9003) or ex.get(0x0132),
           "width": im.width, "height": im.height}
    g = ex.get_ifd(0x8825)
    if g.get(2) and g.get(4):
        conv = lambda v: float(v[0]) + float(v[1]) / 60 + float(v[2]) / 3600
        lat, lon = conv(g[2]), conv(g[4])
        out["gps"] = {"lat": round(-lat if g.get(1) == "S" else lat, 6), "lon": round(-lon if g.get(3) == "W" else lon, 6)}
    return out


def ooxml(data, max_unzipped=20 << 20):
    from defusedxml import ElementTree as ET
    import io
    try:
        z = zipfile.ZipFile(io.BytesIO(data))
        info = z.getinfo("docProps/core.xml")
    except (zipfile.BadZipFile, KeyError):
        return None
    if info.file_size > max_unzipped:  # zip-bomb guard
        return {"error": "core.xml too large"}
    root = ET.fromstring(z.read(info))
    tag = lambda t: next((e.text for e in root.iter() if e.tag.endswith("}" + t)), None)
    return {"title": tag("title"), "author": tag("creator"), "last_modified_by": tag("lastModifiedBy"),
            "created": tag("created"), "modified": tag("modified")}


def pdf_info(data):
    head = data[-65536:] + data[:65536]
    get = lambda k: (m.group(1).decode("latin-1") if (m := re.search(rb"/" + k + rb"\s*\(([^)]{0,200})\)", head)) else None)
    out = {k.decode().lower(): get(k) for k in (b"Author", b"Creator", b"Producer", b"Title", b"CreationDate", b"ModDate")}
    return out if any(out.values()) else None


def file_metadata(name, data, path_on_disk=None):
    """Best available metadata: ExifTool (if installed, on a temp copy) + built-in parsers, side by side."""
    low = name.lower()
    res = {"name": name, "size": len(data)}
    if low.endswith((".jpg", ".jpeg", ".tif", ".tiff", ".png", ".heic")):
        res["exif"] = exif_pillow(data)
    elif low.endswith((".docx", ".xlsx", ".pptx")):
        res["ooxml"] = ooxml(data)
    elif low.endswith(".pdf"):
        res["pdf"] = pdf_info(data)
    p = _temp_copy(data, os.path.splitext(low)[1] if low.endswith(METADATA_OF) else "")
    try:
        et, cmd = adapters.exiftool(p)
        if et:
            res["exiftool"] = {k: v for k, v in et.items() if not k.startswith(("System:", "SourceFile", "ExifTool:"))}
    finally:
        os.unlink(p)
    return res


METADATA_OF = (".jpg", ".jpeg", ".tif", ".tiff", ".png", ".heic", ".docx", ".xlsx", ".pptx", ".pdf")


def scan_metadata(img, offset, limit=2000, errors=None, limits=None):
    fs = pytsk3.FS_Info(img, offset=offset)
    out = []
    for path, f in disk.walk(fs):
        m = f.info.meta
        if not m or m.type != pytsk3.TSK_FS_META_TYPE_REG or not m.size or m.size > (50 << 20):
            continue
        if not path.lower().endswith((".jpg", ".jpeg", ".png", ".docx", ".xlsx", ".pptx", ".pdf")) or \
                path.rsplit("/", 1)[-1].startswith("$I"):  # Recycle Bin index record, decoded on the Windows page
            continue
        if len(out) >= limit:
            if limits is not None:
                limits.append(f"메타데이터는 처음 {limit:,}개 파일까지만 읽었습니다 / metadata was read from the first {limit:,} files only")
            break
        try:
            r = file_metadata(path.rsplit("/", 1)[-1], f.read_random(0, m.size))
        except Exception as x:  # one damaged document, picture or archive
            if errors is None:
                raise
            errors.append(f"{path}: {str(x) or type(x).__name__}")
            continue
        r.update(path=path, inode=m.addr, deleted=bool(f.info.name.flags & pytsk3.TSK_FS_NAME_FLAG_UNALLOC))
        out.append(r)
    return out
