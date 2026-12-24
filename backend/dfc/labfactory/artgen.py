"""Generators for artifact files placed in lab images (real formats, synthetic content)."""
import io
import os
import sqlite3
import struct
import tempfile
import zipfile
import zlib

CHROME_EPOCH = 11644473600  # seconds between 1601-01-01 and 1970-01-01


def chrome_history(op, rng):
    """Chrome 'History' SQLite with the real core tables (urls, visits, downloads, downloads_url_chains)."""
    fd, p = tempfile.mkstemp()
    os.close(fd)
    try:
        c = sqlite3.connect(p)
        c.executescript("""
CREATE TABLE meta(key LONGVARCHAR NOT NULL UNIQUE PRIMARY KEY, value LONGVARCHAR);
CREATE TABLE urls(id INTEGER PRIMARY KEY AUTOINCREMENT, url LONGVARCHAR, title LONGVARCHAR,
  visit_count INTEGER DEFAULT 0 NOT NULL, typed_count INTEGER DEFAULT 0 NOT NULL, last_visit_time INTEGER NOT NULL,
  hidden INTEGER DEFAULT 0 NOT NULL);
CREATE TABLE visits(id INTEGER PRIMARY KEY, url INTEGER NOT NULL, visit_time INTEGER NOT NULL, from_visit INTEGER,
  transition INTEGER DEFAULT 0 NOT NULL, segment_id INTEGER, visit_duration INTEGER DEFAULT 0 NOT NULL);
CREATE TABLE downloads(id INTEGER PRIMARY KEY, guid VARCHAR NOT NULL, current_path LONGVARCHAR NOT NULL,
  target_path LONGVARCHAR NOT NULL, start_time INTEGER NOT NULL, received_bytes INTEGER NOT NULL,
  total_bytes INTEGER NOT NULL, state INTEGER NOT NULL, danger_type INTEGER NOT NULL, interrupt_reason INTEGER NOT NULL,
  hash BLOB NOT NULL, end_time INTEGER NOT NULL, opened INTEGER NOT NULL, last_access_time INTEGER NOT NULL,
  transient INTEGER NOT NULL, referrer VARCHAR NOT NULL, site_url VARCHAR NOT NULL, tab_url VARCHAR NOT NULL,
  tab_referrer_url VARCHAR NOT NULL, http_method VARCHAR NOT NULL, by_ext_id VARCHAR NOT NULL,
  by_ext_name VARCHAR NOT NULL, etag VARCHAR NOT NULL, last_modified VARCHAR NOT NULL, mime_type VARCHAR(255) NOT NULL,
  original_mime_type VARCHAR(255) NOT NULL);
CREATE TABLE downloads_url_chains(id INTEGER NOT NULL, chain_index INTEGER NOT NULL, url LONGVARCHAR NOT NULL,
  PRIMARY KEY (id, chain_index));
INSERT INTO meta VALUES('version','58');""")
        ct = lambda ts: int((ts + CHROME_EPOCH) * 1_000_000)
        for i, (url, title, ts, typed) in enumerate(op.get("visits", []), 1):
            c.execute("INSERT INTO urls(url,title,visit_count,typed_count,last_visit_time) VALUES(?,?,1,?,?)",
                      (url, title, int(typed), ct(ts)))
            c.execute("INSERT INTO visits(url,visit_time,transition) VALUES(?,?,?)", (i, ct(ts), 1 if typed else 0))
        for i, (url, target, ts, size) in enumerate(op.get("downloads", []), 1):
            c.execute("INSERT INTO downloads VALUES(?,?,?,?,?,?,?,1,0,0,x'',?,0,0,0,'','','','','GET','','','','',"
                      "'application/octet-stream','application/octet-stream')",
                      (i, f"00000000-0000-4000-8000-{i:012d}", target, target, ct(ts), size, size, ct(ts) + 2_000_000))
            c.execute("INSERT INTO downloads_url_chains VALUES(?,0,?)", (i, url))
        c.commit()
        c.close()
        return open(p, "rb").read()
    finally:
        os.unlink(p)


def firefox_places(op, rng):
    fd, p = tempfile.mkstemp()
    os.close(fd)
    try:
        c = sqlite3.connect(p)
        c.executescript("""
CREATE TABLE moz_places(id INTEGER PRIMARY KEY, url LONGVARCHAR, title LONGVARCHAR, rev_host LONGVARCHAR,
  visit_count INTEGER DEFAULT 0, hidden INTEGER DEFAULT 0 NOT NULL, typed INTEGER DEFAULT 0 NOT NULL,
  frecency INTEGER DEFAULT -1 NOT NULL, last_visit_date INTEGER, guid TEXT, url_hash INTEGER DEFAULT 0 NOT NULL);
CREATE TABLE moz_historyvisits(id INTEGER PRIMARY KEY, from_visit INTEGER, place_id INTEGER, visit_date INTEGER,
  visit_type INTEGER, session INTEGER);""")
        for i, (url, title, ts, typed) in enumerate(op.get("visits", []), 1):
            c.execute("INSERT INTO moz_places(url,title,visit_count,typed,last_visit_date) VALUES(?,?,1,?,?)",
                      (url, title, int(typed), int(ts * 1_000_000)))
            c.execute("INSERT INTO moz_historyvisits(from_visit,place_id,visit_date,visit_type) VALUES(0,?,?,?)",
                      (i, int(ts * 1_000_000), 2 if typed else 1))
        c.commit()
        c.close()
        return open(p, "rb").read()
    finally:
        os.unlink(p)


def jpeg_gps(op, rng):
    """JPEG with EXIF camera model, DateTimeOriginal and GPS (deg/min/sec rationals), as cameras write it."""
    from PIL import Image
    w = h = 64
    img = Image.frombytes("RGB", (w, h), bytes(rng.randrange(256) for _ in range(w * h * 3)))
    ex = Image.Exif()
    ex[0x010F], ex[0x0110] = op.get("make", "DFCCam"), op.get("model", "Lab-1")
    ex[0x0132] = op.get("datetime", "2025:01:02 10:30:00")
    ex.get_ifd(0x8769)[0x9003] = op.get("datetime", "2025:01:02 10:30:00")

    def dms(v):
        v = abs(v)
        d = int(v)
        m = int((v - d) * 60)
        s = round(((v - d) * 60 - m) * 60, 2)
        return (float(d), float(m), float(s))
    lat, lon = op["lat"], op["lon"]
    ex.get_ifd(0x8825).update({1: "N" if lat >= 0 else "S", 2: dms(lat), 3: "E" if lon >= 0 else "W", 4: dms(lon)})
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=85, exif=ex.tobytes())
    return buf.getvalue()


def docx(op, rng):
    """Minimal valid OOXML document with docProps/core.xml (author, last modified by, dates)."""
    core = f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties"
 xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:dcterms="http://purl.org/dc/terms/"
 xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"><dc:title>{op.get('title', '')}</dc:title>
<dc:creator>{op.get('author', '')}</dc:creator><cp:lastModifiedBy>{op.get('last_modified_by', '')}</cp:lastModifiedBy>
<dcterms:created xsi:type="dcterms:W3CDTF">{op.get('created', '2025-01-01T09:00:00Z')}</dcterms:created>
<dcterms:modified xsi:type="dcterms:W3CDTF">{op.get('modified', '2025-01-02T02:50:00Z')}</dcterms:modified>
</cp:coreProperties>"""
    parts = {
        "[Content_Types].xml": '<?xml version="1.0"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/><Override PartName="/word/document.xml" '
        'ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
        '<Override PartName="/docProps/core.xml" ContentType="application/vnd.openxmlformats-package.core-properties+xml"/></Types>',
        "_rels/.rels": '<?xml version="1.0"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>'
        '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/package/2006/relationships/metadata/core-properties" Target="docProps/core.xml"/></Relationships>',
        "word/document.xml": '<?xml version="1.0"?><w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        f'<w:body><w:p><w:r><w:t>{op.get("text", "Confidential")}</w:t></w:r></w:p></w:body></w:document>',
        "docProps/core.xml": core,
    }
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for n, d in parts.items():
            zi = zipfile.ZipInfo(n, date_time=(2025, 1, 1, 0, 0, 0))  # fixed time keeps the image deterministic
            zi.compress_type = zipfile.ZIP_DEFLATED
            z.writestr(zi, d)
    return buf.getvalue()


def recycle_i(op, rng):
    from ..artifacts.windows import make_recycle_i
    return make_recycle_i(op["original_path"], op.get("original_size", 0), op.get("deleted_ts", 1735779600),
                          op.get("version", 2))


def named(op, rng):
    """Exactly `size` bytes that really are what the 8.3 name says, so an exported simulation is graded like the real thing."""
    size, ext = op["size"], op["path"].rsplit(".", 1)[-1].upper()
    if ext in ("JPG", "JPEG"):
        from PIL import Image
        side = int((size / 1.2) ** 0.5)
        while True:  # noise compresses unpredictably: shrink until it fits, then pad with comment segments
            mode, side = ("RGB", side) if side >= 24 else ("L", 8)
            buf = io.BytesIO()
            Image.frombytes(mode, (side, side), rng.randbytes(side * side * len(mode))).save(buf, "JPEG", quality=85)
            jpeg, room = buf.getvalue(), size - len(buf.getvalue())
            if room == 0 or room >= 4 or side == 8:
                break
            side = side * 4 // 5
        if room == 0 or room >= 4:  # anything smaller than the smallest JPEG gets plain bytes below
            pad = b""
            while room:
                n = room if room <= 65537 else min(65537, room - 4)
                pad += b"\xff\xfe" + struct.pack(">H", n - 2) + bytes(n - 4)
                room -= n
            return jpeg[:2] + pad + jpeg[2:]
    if ext == "PNG" and size >= 100:
        def chunk(t, d):
            return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d))
        head = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", 1, 1, 8, 0, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(b"\0\x80"))
        return head + chunk(b"tEXt", b"Comment\0" + b"." * (size - len(head) - 32)) + chunk(b"IEND", b"")
    if ext == "TXT":
        return (b"DFC Visual Lab " * (size // 15 + 1))[:size]
    head = {"PDF": b"%PDF-1.4\n%", "GIF": b"GIF89a", "BMP": b"BM", "ZIP": b"PK\x03\x04"}.get(ext, b"")
    tail = b"\n%%EOF\n" if ext == "PDF" else b""
    if size < len(head) + len(tail):
        return rng.randbytes(size)
    return head + rng.randbytes(size - len(head) - len(tail)) + tail


ARTIFACT_GENS = {"chrome_history": chrome_history, "firefox_places": firefox_places, "jpeg_gps": jpeg_gps,
                 "docx": docx, "recycle_i": recycle_i, "named": named}


def make_data(op, rng, gens):
    if "content" in op:
        return op["content"].encode()
    g = op.get("gen", "bin")
    return ARTIFACT_GENS[g](op, rng) if g in ARTIFACT_GENS else gens[g](rng, op.get("size", 4096))
