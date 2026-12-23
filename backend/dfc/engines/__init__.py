"""Engine adapter registry: detect presence/version/license; missing engines show install guidance, never vanish."""
import importlib
import os
import shutil
import subprocess
import sys
from functools import lru_cache
from pathlib import Path

from .. import config

# User-level engines unpacked by scripts/fetch-tools.sh (no sudo). Searched before the system PATH.
TOOLS = config.ROOT / "tools" / "root"
_LIB = TOOLS / "usr/lib/x86_64-linux-gnu"


def tool_env():
    env = dict(os.environ)
    if TOOLS.exists():
        env["PATH"] = f"{TOOLS}/usr/bin:{TOOLS}/usr/sbin:" + env.get("PATH", "")
        env["LD_LIBRARY_PATH"] = f"{_LIB}:" + env.get("LD_LIBRARY_PATH", "")
        env["PERL5LIB"] = f"{TOOLS}/usr/share/perl5"
    return env


def which(name):
    return shutil.which(name, path=tool_env()["PATH"])


def writes_only_in(folder, args):
    """Command line that runs `args` without write access to anything outside `folder` (see readonly.py)."""
    return [sys.executable, "-I", "-S", str(Path(__file__).with_name("readonly.py")), str(folder), *args]


def run(args, timeout=600, **kw):
    """Run an external engine with the DFC tool environment; never via a shell."""
    return subprocess.run(args, capture_output=True, text=kw.pop("text", True), timeout=timeout, env=tool_env(), **kw)

# id: (display, kind, probe, license, install hint, features)
ENGINES = {
    "sleuthkit": ("The Sleuth Kit (pytsk3)", "py", "pytsk3", "IPL/CPL/Apache (TSK), Apache-2.0 (pytsk3)",
                  "pip install pytsk3", ["disk", "deleted", "hex"]),
    "libewf": ("libewf (pyewf)", "py", "pyewf", "LGPL-3.0+", "pip install libewf-python", ["e01"]),
    "pylnk": ("liblnk (pylnk)", "py", "pylnk", "LGPL-3.0+", "pip install liblnk-python", ["windows"]),
    "pyscca": ("libscca (pyscca)", "py", "pyscca", "LGPL-3.0+", "pip install libscca-python", ["windows"]),
    "volatility3": ("Volatility 3", "py", "volatility3", "Volatility Software License (VSL)",
                    "pip install volatility3", ["memory"]),
    "evtx": ("python-evtx", "py", "Evtx", "Apache-2.0", "pip install python-evtx", ["windows"]),
    "regipy": ("regipy", "py", "regipy", "MIT", "pip install regipy", ["windows"]),
    "yara": ("YARA (yara-python)", "py", "yara", "BSD-3-Clause", "pip install yara-python", ["hashscan"]),
    "pillow": ("Pillow", "py", "PIL", "MIT-CMU (HPND)", "pip install pillow", ["media"]),
    "tshark": ("TShark (Wireshark)", "bin", "tshark", "GPL-2.0+ (subprocess only)", "scripts/fetch-tools.sh",
               ["network"]),
    "photorec": ("PhotoRec", "bin", "photorec", "GPL-2.0+ (subprocess only)", "scripts/fetch-tools.sh", ["carving"]),
    "testdisk": ("TestDisk", "bin", "testdisk", "GPL-2.0+ (subprocess only)", "scripts/fetch-tools.sh", ["partition"]),
    "ddrescue": ("GNU ddrescue", "bin", "ddrescue", "GPL-3.0+ (subprocess only)", "scripts/fetch-tools.sh",
                 ["imaging"]),
    "smartctl": ("smartmontools", "bin", "smartctl", "GPL-2.0+ (subprocess only)",
                 "scripts/fetch-tools.sh", ["smart"]),
    "exiftool": ("ExifTool", "bin", "exiftool", "Artistic/GPL (subprocess only)",
                 "scripts/fetch-tools.sh", ["metadata"]),
    "tsk_cli": ("The Sleuth Kit CLI (mmls/fls)", "bin", "fls", "IPL/CPL (subprocess only)", "scripts/fetch-tools.sh",
                ["crosscheck"]),
    "ewf_tools": ("libewf tools (ewfacquire/ewfverify)", "bin", "ewfacquire", "LGPL-3.0+ (subprocess only)",
                  "scripts/fetch-tools.sh", ["imaging"]),
    "foremost": ("foremost", "bin", "foremost", "Public domain", "scripts/fetch-tools.sh", ["carving"]),
    "mtools": ("GNU mtools", "bin", "mcopy", "GPL-3.0+ (subprocess only)", "scripts/fetch-tools.sh", ["labfactory"]),
    "ntfsprogs": ("ntfs-3g ntfsprogs", "bin", "ntfscp", "GPL-2.0+ (subprocess only)", "sudo apt install ntfs-3g",
                  ["labfactory"]),
    "debugfs": ("e2fsprogs debugfs", "bin", "debugfs", "GPL-2.0 (subprocess only)", "sudo apt install e2fsprogs",
                ["labfactory"]),
    "plaso": ("Plaso (log2timeline)", "bin", "log2timeline.py", "Apache-2.0", "sudo apt install plaso-tools",
              ["timeline"]),
    "bulk_extractor": ("bulk_extractor", "bin", "bulk_extractor", "MIT/Public domain",
                       "build from https://github.com/simsong/bulk_extractor", ["search"]),
}


def _py_version(mod):
    m = importlib.import_module(mod)
    for attr in ("TSK_VERSION_STR", "__version__", "VERSION"):
        if hasattr(m, attr):
            return str(getattr(m, attr))
    if hasattr(m, "get_version"):
        return str(m.get_version())
    try:
        from importlib.metadata import version
        return version({"PIL": "pillow", "Evtx": "python-evtx", "yara": "yara-python"}.get(mod, mod))
    except Exception:
        return "unknown"


@lru_cache(maxsize=None)
def detect(engine_id):
    name, kind, probe, lic, hint, feats = ENGINES[engine_id]
    info = {"id": engine_id, "name": name, "license": lic, "install": hint, "features": feats,
            "available": False, "version": None, "path": None}
    if kind == "py":
        try:
            info["version"] = _py_version(probe)
            info["available"] = True
        except Exception:
            pass
    else:
        path = which(probe)
        if path:
            info["available"], info["path"] = True, path
            info["local"] = str(path).startswith(str(TOOLS))
            flag = {"debugfs": "-V", "photorec": "/version", "testdisk": "/version", "fls": "-V", "foremost": "-V",
                    "exiftool": "-ver", "ntfscp": "-V", "ewfacquire": "-V"}.get(probe, "--version")
            try:
                out = run([path, flag], timeout=10)
                info["version"] = ((out.stdout or out.stderr).strip().splitlines() or ["?"])[0][:120]
            except Exception:
                info["version"] = "unknown"
    return info


def all_engines():
    return [detect(e) for e in ENGINES]


def require(engine_id):
    info = detect(engine_id)
    if not info["available"]:
        raise RuntimeError(f"엔진 없음: {info['name']} — 설치: {info['install']}")
    return info


def provenance(engine_id, command, input_sha256=None, **extra):
    """Provenance record attached to every result (master prompt §4.1)."""
    import time
    info = detect(engine_id)
    return {"engine": info["name"], "version": info["version"], "command": command,
            "input_sha256": input_sha256, "ts": time.time(), **extra}
