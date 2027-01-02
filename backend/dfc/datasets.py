"""Public sample datasets fetched on demand (never committed). Each entry pins SHA-256 and records source + license."""
import hashlib
import lzma
import os
import tempfile
import urllib.request
from pathlib import Path

from . import config

_RG = "https://raw.githubusercontent.com/mkorman90/regipy/master/regipy_tests/data/"
_EV = "https://raw.githubusercontent.com/williballenthin/python-evtx/master/tests/data/"
REGIPY = ("regipy test data", "MIT", "https://github.com/mkorman90/regipy")
_PL = "https://raw.githubusercontent.com/log2timeline/plaso/56af18ef87288c8b1dba9b904cdb58a05b1c3e74/test_data/"
PLASO = ("Plaso test data (pinned commit 56af18e)", "Apache-2.0", "https://github.com/log2timeline/plaso")
PYEVTX = ("python-evtx test data", "Apache-2.0", "https://github.com/williballenthin/python-evtx")

DATASETS = {
    # id: (url, sha256 of download, (source, license, home), unpack xz?)
    "NTUSER.DAT": (_RG + "NTUSER.DAT.xz", "4de0403ce4e1361db9a3f489262d8f48614223440cabe65b64f508e05c8e1aeb", REGIPY, True),
    "NTUSER_BAGMRU.DAT": (_RG + "NTUSER_BAGMRU.DAT.xz",
                          "53ee3905ba84da92034f2c430cb353fd7574a89e8c40e67f62211895b0559637", REGIPY, True),
    "SYSTEM": (_RG + "SYSTEM.xz", "e19c910ff457a4ef81a3b4d7f6206ec8a7e8fa82b6e40a6c93e40699b02a52bb", REGIPY, True),
    "SOFTWARE": (_RG + "SOFTWARE.xz", "e0db74a30c97c86c025255d5c12f3f1865c1df82cfb28484617c89c7c2793018", REGIPY, True),
    "SAM": (_RG + "SAM.xz", "b58974c3162992e5c435fec426fc503ca506e954679399e6d0d539bb35669448", REGIPY, True),
    "UsrClass.dat": (_RG + "UsrClass.dat.xz", "e8963dc88aa7dfca034d00c7c94adbaaca10739b0f767717cd82cf1196a46abe",
                     REGIPY, True),
    "Amcache.hve": (_RG + "amcache.hve.xz", "68b2df6983e48e9143c4154a16c3804515033e77eb88ec006afd49a12b3382ae",
                    REGIPY, True),
    "security.evtx": (_EV + "security.evtx", "5f29a03cf8c1b4bfbd82c4074ccc81ecfe85d7ee15375afc352ed5025c9a4d8d",
                      PYEVTX, False),
    "system.evtx": (_EV + "system.evtx", "ccb83cfefc9038017224cd97b800b66e248fe14529649ddf47907e5a2021449e",
                    PYEVTX, False),
    "NeroInfoTool.lnk": (_PL + "NeroInfoTool.lnk",
                         "186fd33109985cccb41a5fcc4fdc9d53b71d8d286e1b65b74dd9ad065a863fbb", PLASO, False),
    "example.lnk": (_PL + "example.lnk", "dd6dcad341a17c639522c36afba7f9fbca708997b7e678f83d9e72323d771c19",
                    PLASO, False),
    "CMD.EXE-087B4001.pf": (_PL + "winprefetch/CMD.EXE-087B4001.pf",
                            "93ec53e941b285d1d2a11e1224ab2d5c7a1b8ac493ab8dec407f518c5655ae75", PLASO, False),
    "PING.EXE-B29F6629.pf": (_PL + "winprefetch/PING.EXE-B29F6629.pf",
                             "cdb6e2de2b02808755aa2591708ebe155ee3483947e230f5fdd6870390fafd26", PLASO, False),
    "WUAUCLT.EXE-830BCC14.pf": (_PL + "winprefetch/WUAUCLT.EXE-830BCC14.pf",
                                "fc20953fefb17df1e14eb7fdf4b3ea0ea597bd292cbc75712e71c6cc8af2f3ed", PLASO, False),
    "NOTEPAD.EXE-D8414F97.pf": (_PL + "winprefetch/NOTEPAD.EXE-D8414F97.pf",
                                "2eb257a375eda819c65e6b4e60dfb7b9c6691280e8cb40cec30d3e46ac96a50f", PLASO, False),
    "plaso-image.E01": (_PL + "image.E01", "00f41c8cfa87f2aedfe81f9de3a28d1c6eb0d43e0d47ec4592f80cca3ada7868",
                        PLASO, False),
    # Digital Corpora M57-Patents scenario RAM (Windows XP), published for research and education.
    "m57-pat-2009-12-05.mem": ("https://digitalcorpora.s3.amazonaws.com/corpora/scenarios/2009-m57-patents/ram/"
                               "pat-2009-12-05.winddramimage.zip",
                               "797d24a4025b52465aa1d332019355e5bcb7c7fda55f6b30c4085d6b36f10e78",
                               ("Digital Corpora 2009-M57-Patents", "Digital Corpora terms (research/education use)",
                                "https://digitalcorpora.org/corpora/scenarios/m57-patents-scenario/"), "zip"),
}


def root():
    # shared read-only reference data, independent of the (per-instance) DFC_DATA_DIR
    if env := os.environ.get("DFC_DATASETS_DIR"):
        return Path(env)
    shared = config.ROOT / "data" / "datasets"
    if config.WINDOWS and not shared.exists():  # packaged build: downloads belong in the data folder, not the program's
        return config.DATA_DIR / "datasets"
    return shared


def path(name):
    base = root()
    sample = base / name
    if (not name or Path(name).name != name or name == ".." or sample.is_symlink()
            or getattr(sample, "is_junction", lambda: False)()):
        raise ValueError("expected a direct dataset file")
    return sample


def available(name):
    return path(name).exists()


def fetch(name):
    """Download, verify the pinned hash, unpack. Refuses anything whose hash differs."""
    url, sha, (src, lic, home), xz = DATASETS[name]
    dst = path(name)
    if dst.exists():
        return dst
    root().mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".fetch-", dir=root()) as td:  # under its own name only when it is complete
        ready = _fetch(name, url, sha, xz, Path(td))
        (root() / f"{name}.SOURCE.txt").write_text(f"{src}\n{home}\nlicense: {lic}\nurl: {url}\nsha256: {sha}\n",
                                                    encoding="utf-8")
        os.replace(ready, dst)
    return dst


def _fetch(name, url, sha, xz, folder):
    tmp, dst = folder / "download", folder / "ready"
    h = hashlib.sha256()
    with urllib.request.urlopen(url, timeout=120) as r, open(tmp, "wb") as out:  # noqa: S310 - fixed URL above
        while b := r.read(4 << 20):  # streamed: memory samples are hundreds of MB
            h.update(b)
            out.write(b)
    if h.hexdigest() != sha:
        raise ValueError(f"{name}: hash mismatch {h.hexdigest()} (expected {sha}) — refusing")
    if xz == "zip":
        import zipfile
        with zipfile.ZipFile(tmp) as z:
            member = max(z.infolist(), key=lambda i: i.file_size)  # the single RAM image inside
            if member.file_size > 8 << 30:
                raise ValueError("archive member too large")
            with z.open(member) as src, open(dst, "wb") as out:
                while b := src.read(4 << 20):
                    out.write(b)
    elif xz:
        dst.write_bytes(lzma.decompress(tmp.read_bytes()))
    else:
        return tmp
    return dst


def listing():
    return [{"name": n, "source": s[2][0], "license": s[2][1], "home": s[2][2], "available": available(n)}
            for n, s in DATASETS.items()]
