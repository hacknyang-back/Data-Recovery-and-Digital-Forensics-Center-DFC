"""Build the portable Windows package: dist-windows/<name>/, <name>.zip, SHA256SUMS.txt.
Run through scripts/windows/build.ps1 (it prepares Python, the UI, the engines and WebView2 first).

  package.py            the program
  package.py --sources  an archive with the source code of the copyleft engines, to publish next to the program
  package.py --check-sources  only look whether --sources can find the source of every Cygwin package"""
import argparse
import bz2
import gzip
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.request
import zipfile
from datetime import datetime, timezone
from pathlib import Path

import pefiles

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
TOOLS, DEV, DL, WIN = (ROOT / "tools" / p for p in ("", "dev", "dl", "win"))
OUT = ROOT / "dist-windows"
sys.path.insert(0, str(ROOT / "backend"))
from dfc import config  # noqa: E402  (constants only; creates nothing)

NAME = f"HackNyang-DFC-{config.VERSION}-windows-x64"
CYGWIN_MIRROR = "https://mirrors.kernel.org/sourceware/cygwin/"
NOWIN = subprocess.CREATE_NO_WINDOW

# name, version, licence, project page, how it got here, folder in the package
ENGINES = [
    ("TestDisk / PhotoRec", "7.2", "GPL-2.0-or-later", "https://www.cgsecurity.org/", "official Windows build", "testdisk"),
    ("ExifTool", "13.70", "Artistic-1.0-Perl OR GPL-1.0-or-later", "https://exiftool.org/", "official Windows build (with its Perl)", "exiftool"),
    ("The Sleuth Kit", "4.15.0", "CPL-1.0, IPL-1.0, GPL-2.0-or-later (parts)", "https://www.sleuthkit.org/", "official Windows build", "sleuthkit"),
    ("Wireshark (tshark only)", "5.0.1", "GPL-2.0-or-later", "https://www.wireshark.org/", "official Windows build, tshark.exe and the files it needs", "wireshark"),
    ("ntfsprogs (NTFS-3G)", "2026.12.17", "GPL-2.0-or-later", "https://github.com/tuxera/ntfs-3g", "built from source with patches/ntfs-3g-source-date-epoch.patch", "dfc-tools"),
    ("GNU mtools", "4.0.50", "GPL-3.0-or-later", "https://www.gnu.org/software/mtools/", "built from source", "dfc-tools"),
    ("e2fsprogs", "1.47.4", "GPL-2.0, LGPL-2.0, BSD-3-Clause, MIT (parts)", "https://e2fsprogs.sourceforge.net/", "built from source", "dfc-tools"),
    ("libewf ewftools", "20260924", "LGPL-3.0-or-later", "https://github.com/libyal/libewf", "built from source", "dfc-tools"),
    ("GNU ddrescue", "", "GPL-2.0-or-later", "https://www.gnu.org/software/ddrescue/", "Cygwin package", "dfc-tools"),
    ("smartmontools", "", "GPL-2.0-or-later", "https://www.smartmontools.org/", "Cygwin package", "dfc-tools"),
    ("Cygwin runtime and libraries", "", "LGPL-3.0-or-later with linking exception (cygwin1.dll); others see licenses/engines", "https://cygwin.com/", "Cygwin packages, listed in app/tools/win/dfc-tools/cygwin-packages.txt", "dfc-tools"),
]
# source archives of the engines above that are not built here (the built ones are in tools/dl/src)
MORE_SOURCES = [
    ("https://www.cgsecurity.org/testdisk-7.2.tar.bz2", "f8343be20cb4001c5d91a2e3bcd918398f00ae6d8310894a5a9f2feb813c283f"),
    ("https://2.na.dl.wireshark.org/src/wireshark-5.0.1.tar.xz", "5be0b0432a0d9db9a178d71ac3f58b7fc6b53471bfcbdd18be93d4caf79aa251"),
    ("https://github.com/sleuthkit/sleuthkit/releases/download/sleuthkit-4.15.0/sleuthkit-4.15.0.tar.gz", "3a8c1e7d18a9b81f3e5e8aa78313974aceaafc6e051d636bc92cd7168286eca9"),
]


def sha256(p):
    with open(p, "rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def tree(src, dst, *ignore):
    shutil.copytree(src, dst, ignore=shutil.ignore_patterns("__pycache__", "*.pyc", *ignore))


VC_RUNTIME = ("msvcp140.dll", "vcruntime140.dll", "vcruntime140_1.dll")


def vc_runtime():
    """Microsoft's C++ runtime, out of its own signed installer. Many PCs have it, a freshly installed Windows does not."""
    out = DEV / "vcredist"
    if all((out / n).exists() for n in VC_RUNTIME):
        return out
    data = (DL / "VC_redist.x64.exe").read_bytes()
    with tempfile.TemporaryDirectory() as td:
        def unpack(cab, *names):
            subprocess.run([str(Path(os.environ["SystemRoot"]) / "System32" / "tar.exe"), "-xf", str(cab), "-C", td, *names], check=True)
        at = 0
        while (at := data.find(b"MSCF\0\0\0\0", at)) >= 0:  # the installer is a program with cabinets appended
            size = int.from_bytes(data[at + 8:at + 12], "little")
            if 0 < size <= len(data) - at:
                (Path(td) / f"{at}.cab").write_bytes(data[at:at + size])
                unpack(Path(td) / f"{at}.cab")
                at += size
            else:
                at += 4
        inner = next(p for p in Path(td).iterdir() if p.suffix != ".cab" and (b := p.read_bytes())[:4] == b"MSCF" and b"msvcp140.dll_amd64" in b[:4096])
        unpack(inner, *(f"{n}_amd64" for n in VC_RUNTIME))
        out.mkdir(exist_ok=True)
        for n in VC_RUNTIME:
            shutil.copy2(Path(td) / f"{n}_amd64", out / n)
    return out


def check_runtime(dst):
    """No shipped program may count on a C++ runtime that only happens to be installed on the PC that builds the package."""
    bad = []
    for p in dst.rglob("*"):
        if p.suffix.lower() not in (".exe", ".dll", ".pyd"):
            continue
        beside = {p.parent, dst / "app" / "python"} if "python" in p.relative_to(dst).parts else {p.parent}
        bad += [f"{p.relative_to(dst)} needs {n}" for n in pefiles.imports(p)
                if re.match(r"(msvcp|vcruntime|concrt|vcomp|mfc)\d", n) and not any((d / n).exists() for d in beside)]
    if bad:
        sys.exit("C++ runtime missing in the package:\n" + "\n".join(bad))


def python_runtime(dst):
    base = Path(sys.base_prefix)
    tree(base / "Lib", dst / "Lib", "test", "idlelib", "tkinter", "turtledemo", "ensurepip", "lib2to3", "site-packages", "venv")
    tree(base / "DLLs", dst / "DLLs", "_tkinter*", "tcl*", "tk*", "_test*", "_ctypes_test*", "*.pdb")
    for n in ("python.exe", "python3.dll", "python312.dll", "vcruntime140.dll", "vcruntime140_1.dll", "LICENSE.txt"):
        shutil.copy2(base / n, dst)
    shutil.copy2(vc_runtime() / "msvcp140.dll", dst)  # pytsk3 needs it
    # This file makes Python ignore PYTHON* variables, the registry and per-user packages: only DFC's own code is loaded.
    (dst / "python312._pth").write_text("Lib\nDLLs\nLib\\site-packages\n..\\backend\n", encoding="ascii")
    site = dst / "Lib" / "site-packages"
    env = {**os.environ, "UV_CACHE_DIR": str(DEV / "uv-cache")}
    subprocess.run([str(DEV / "uv" / "uv.exe"), "pip", "install", "--quiet", "--python", sys.executable, "--target", str(site),
                    "--require-hashes", "--no-deps", "--link-mode", "copy", "-r", str(HERE / "requirements.lock")], check=True, env=env)
    if (site / "volatility3").exists():  # its licence is for each user to accept: dfc.cmd volatility
        sys.exit("Volatility 3 must not be in the package")
    for junk in ("bin", "Scripts", ".lock", ".gitignore"):
        p = site / junk
        shutil.rmtree(p, ignore_errors=True) if p.is_dir() else p.unlink(missing_ok=True)


def engines(dst):
    td = dst / "testdisk"
    pefiles.copy(WIN / "testdisk", td, "testdisk_win.exe", "photorec_win.exe")
    shutil.copytree(WIN / "testdisk" / "63", td / "63")
    for n in ("AUTHORS.txt", "COPYING.txt", "NEWS.txt", "THANKS.txt", "VERSION.txt", "readme.txt"):
        shutil.copy2(WIN / "testdisk" / n, td)
    for n in ("exiftool", "wireshark"):
        tree(WIN / n, dst / n)
    for n in VC_RUNTIME:
        shutil.copy2(vc_runtime() / n, dst / "wireshark")
    tree(WIN / "sleuthkit", dst / "sleuthkit", "tsk_loaddb.exe", "libtsk_jni.dll", "is_image_supported_lib.dll")
    tree(WIN / "dfc-tools", dst / "dfc-tools", "licenses")


def shell(dst, app):
    csc = Path(os.environ["SystemRoot"]) / "Microsoft.NET" / "Framework64" / "v4.0.30319" / "csc.exe"
    wv = DEV / "webview2"
    lib = wv / "lib" / "net462"
    s = HERE / "shell"
    exe = dst / "HackNyang DFC.exe"
    subprocess.run([str(csc), "/nologo", "/target:winexe", "/platform:x64", "/optimize+", "/utf8output", "/codepage:65001",
                    f"/out:{exe}", f"/win32icon:{s / 'dfc.ico'}", f"/win32manifest:{s / 'app.manifest'}",
                    f"/r:{lib / 'Microsoft.Web.WebView2.Core.dll'}", f"/r:{lib / 'Microsoft.Web.WebView2.WinForms.dll'}",
                    "/r:System.Web.Extensions.dll", str(s / "Program.cs")], check=True)
    shutil.copy2(s / "app.config", dst / "HackNyang DFC.exe.config")
    (app / "shell").mkdir()
    for p in (lib / "Microsoft.Web.WebView2.Core.dll", lib / "Microsoft.Web.WebView2.WinForms.dll",
              wv / "runtimes" / "win-x64" / "native" / "WebView2Loader.dll"):
        shutil.copy2(p, app / "shell")


def python_packages(site):
    from importlib.metadata import distributions
    for d in sorted(distributions(path=[str(site)]), key=lambda d: d.metadata["Name"].lower()):
        m = d.metadata
        lic = m.get("License-Expression") or (m.get("License") or "").splitlines()[:1]
        lic = lic if isinstance(lic, str) else (lic[0] if lic and len(lic[0]) < 60 else "")
        if not lic:
            lic = next((c.split("::")[-1].strip() for c in m.get_all("Classifier") or [] if c.startswith("License")), "see its metadata")
        yield m["Name"], d.version, lic


def licences(dst, app):
    lic = dst / "licenses"
    (lic / "engines").mkdir(parents=True)
    tw = app / "tools" / "win"
    shutil.copytree(WIN / "dfc-tools" / "licenses", lic / "engines", dirs_exist_ok=True)
    doc = DEV / "cygwin" / "usr" / "share" / "doc"
    owners = dict(l.split(maxsplit=1) for l in (WIN / "dfc-tools" / "cygwin-packages.txt").read_text().splitlines() if " " in l)
    missing = []
    for pkg in sorted(set(owners.values())):
        name = re.sub(r"-\d.*$", "", pkg)
        found = [doc / f for f in CYGWIN_LICENCES.get(name, []) if (doc / f).exists()]
        for f in found:
            (lic / "engines" / f"cygwin-{name}").mkdir(exist_ok=True)
            data = {".gz": gzip.decompress, ".bz2": bz2.decompress}.get(f.suffix, bytes)(f.read_bytes())
            (lic / "engines" / f"cygwin-{name}" / re.sub(r"\.(gz|bz2)$", "", f.name)).write_bytes(data)
        if name != "zlib0" and name not in CYGWIN_LICENCES:
            raise SystemExit(f"{pkg} is new in this package: add its licence texts to CYGWIN_LICENCES")
        if len(found) < len(CYGWIN_LICENCES.get(name, [])):  # they must go with the programs: a package without them is not to be given to anyone
            raise SystemExit(f"licence texts of {pkg} are missing in {doc}: run fetch-tools.ps1 -Build again")
        if not found:
            missing.append(pkg + (" (zlib licence, text in licenses\\python\\LICENSE.txt)" if name == "zlib0" else ""))
    for name, src in (("testdisk", tw / "testdisk" / "COPYING.txt"), ("wireshark", tw / "wireshark" / "COPYING.txt"),
                      ("exiftool", tw / "exiftool" / "README.txt")):
        (lic / "engines" / name).mkdir()
        shutil.copy2(src, lic / "engines" / name)
    shutil.copytree(tw / "sleuthkit" / "licenses", lic / "engines" / "sleuthkit")
    shutil.copy2(tw / "testdisk" / "COPYING.txt", lic / "engines" / "sleuthkit" / "GPL-2.0.txt")
    (lic / "webview2").mkdir()
    for n in ("LICENSE.txt", "NOTICE.txt"):
        shutil.copy2(DEV / "webview2" / n, lic / "webview2")
    (lic / "python").mkdir()
    shutil.copy2(app / "python" / "LICENSE.txt", lic / "python")
    nm = ROOT / "frontend" / "node_modules"
    (lic / "ui").mkdir()
    ui = []
    for n in ("react", "react-dom", "scheduler", "pretendard", "@fontsource-variable/jetbrains-mono"):
        meta = json.loads((nm / n / "package.json").read_text(encoding="utf-8"))
        ui.append((n, meta["version"], str(meta.get("license", ""))))
        f = next((p for p in (nm / n).rglob("*") if p.is_file() and p.name.upper().startswith("LICENSE")), None)
        if f:
            shutil.copy2(f, lic / "ui" / (n.replace("/", "-").lstrip("@") + "-LICENSE.txt"))
        elif n == "pretendard":
            missing.append("pretendard (SIL OFL 1.1: https://github.com/orioncactus/pretendard/blob/main/LICENSE)")
    shutil.copy2(ROOT / "frontend" / "src" / "vendor" / "hn" / "LICENSE", lic / "ui" / "hacknyang-shared-foundation-LICENSE.txt")
    L = ["HackNyang DFC for Windows - third-party software", "=" * 48, "",
         "DFC itself is under the Apache License 2.0: LICENSE.txt, NOTICE.txt and BRAND.md in the folder above. Below is what others made.", "",
         "DFC starts the engines below as separate programs. Each keeps its own licence. The complete source code of the",
         "GPL and LGPL parts, with the build script and patches DFC used, is in the file",
         f"  {NAME}-engine-sources.zip",
         "which is published at the same place as this package. If you received this package without it, ask whoever gave it",
         "to you: they have to pass the source code on as well.", "", "Engines", "-------"]
    for n, v, l, url, how, folder in ENGINES:
        L += [f"{n} {v}".strip(), f"  licence: {l}", f"  project: {url}", f"  origin:  {how}", f"  folder:  app\\tools\\win\\{folder}"]
    L += ["", "Desktop window", "--------------", "Microsoft Edge WebView2 SDK 1.0.4402.50 (licenses\\webview2). The WebView2 Runtime itself is not in this package:",
          "it is part of Windows 11 and of up-to-date Windows 10. Without it DFC opens in the default browser.",
          "", "Microsoft Visual C++ runtime", "----------------------------",
          f"{', '.join(VC_RUNTIME)} from Microsoft's Visual C++ v14 Redistributable (x64), unchanged and signed by Microsoft",
          "", "Python", "------", f"CPython {sys.version.split()[0]} (PSF-2.0; python-build-standalone build), licenses\\python", ""]
    L += [f"{n} {v}: {l}" for n, v, l in python_packages(app / "python" / "Lib" / "site-packages")]
    L += ["  (licence texts: app\\python\\Lib\\site-packages\\*.dist-info)",
          "", "Not in this package", "-------------------",
          "Volatility 3 (memory analysis) is under the Volatility Software License 1.0. Whoever wants it reads that licence and",
          "downloads it from its publisher with: dfc.cmd volatility", "", "User interface", "--------------"]
    L += [f"{n} {v}: {l}" for n, v, l in ui]
    if missing:
        L += ["", "No separate licence file was found in these packages; see the project itself", "-" * 70, *missing]
    (lic / "NOTICE.txt").write_text("\r\n".join(L) + "\r\n", encoding="utf-8", newline="")
    return missing


CYGWIN_LICENCES = {"cygwin": ["Cygwin/COPYING", "Cygwin/CYGWIN_LICENSE"], "libbz2_1": ["bzip2/LICENSE"], "libssl3": ["openssl/LICENSE.txt"],
                   "libuuid1": ["util-linux/COPYING"], "libiconv2": ["common-licenses/LGPL-2.1"], "libintl8": ["gettext/COPYING.LIB"],
                   "libgcc1": ["gcc/COPYING", "gcc/COPYING.LIB"], "libstdc++6": ["gcc/COPYING", "gcc/COPYING.LIB"],
                   "ddrescue": ["ddrescue/COPYING.gz"], "smartmontools": ["smartmontools/COPYING.bz2"]}


def git(*a):
    r = subprocess.run(["git", "-C", str(ROOT), *a], capture_output=True, text=True, encoding="utf-8", creationflags=NOWIN)
    return r.stdout.strip()


def build(development=False):
    if development:
        OUT.mkdir(exist_ok=True)
        dst = Path(tempfile.mkdtemp(prefix="dev-", dir=OUT))
        print(f"development folder: {dst}")
    else:
        dst = OUT / NAME
        if dst.exists():
            shutil.rmtree(dst)
    app = dst / "app"
    (app / "python").mkdir(parents=True)
    print("python runtime"), python_runtime(app / "python")
    print("engines"), engines(app / "tools" / "win")
    tree(ROOT / "backend" / "dfc", app / "backend" / "dfc")
    tree(ROOT / "content", app / "content")
    tree(ROOT / "frontend" / "dist", app / "frontend" / "dist")
    print("desktop window"), shell(dst, app)
    print("licences"), print("  without a licence file:", licences(dst, app) or "none")
    docs = dst / "docs" / "windows"  # the Engines page names this path
    docs.mkdir(parents=True)
    for n in ("ENGINE_COMPATIBILITY.md", "VERIFICATION.md"):
        shutil.copy2(ROOT / "docs" / "windows" / n, docs)
    (dst / "README.txt").write_text((HERE / "README.txt").read_text(encoding="utf-8").replace("@NAME@", config.EDITION),
                                    encoding="utf-8-sig", newline="\r\n")
    for n, name in (("LICENSE", "LICENSE.txt"), ("NOTICE", "NOTICE.txt"), ("BRAND.md", "BRAND.md")):
        (dst / name).write_text((ROOT / n).read_text(encoding="utf-8"), encoding="utf-8", newline="\r\n")
    (dst / "dfc.cmd").write_text('@echo off\nset "DFC_APP_DIR=%~dp0."\n"%~dp0app\\python\\python.exe" -B -X utf8 -m dfc %*\n', encoding="ascii", newline="\r\n")
    dirty = [l[3:] for l in git("status", "--porcelain").splitlines()]
    (app / "BUILD-INFO.json").write_text(json.dumps({
        "name": NAME, "version": config.VERSION, "edition": config.EDITION, "built_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "commit": git("rev-parse", "HEAD"), "uncommitted_changes": len(dirty), "python": sys.version.split()[0],
        "code_signed": False}, indent=1), encoding="utf-8")
    # Compiled now, never written at run time: fast start and a program folder that stays as shipped.
    py = app / "python" / "python.exe"
    # -B: what this run imports itself would be written first, with the builder's folder in it, and then be left as it is.
    workers = int(os.environ.get("DFC_BUILD_JOBS", "0"))
    if workers < 0:
        raise ValueError("invalid DFC_BUILD_JOBS")
    subprocess.run([str(py), "-B", "-X", "utf8", "-m", "compileall", "-q", "-j", str(workers), "--invalidation-mode", "unchecked-hash",
                    "-s", str(app), str(app / "python" / "Lib"), str(app / "backend")], check=True)
    check_runtime(dst)
    files = sorted(p for p in dst.rglob("*") if p.is_file())
    longest = max(len(str(p.relative_to(dst))) for p in files)
    lines = [f"{sha256(p)}  {p.relative_to(dst).as_posix()}" for p in files]
    (dst / "app" / "FILES.sha256").write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    print(f"{len(files)} files, {sum(p.stat().st_size for p in files) / 1e6:.0f} MB, longest path inside: {longest} characters")
    home = str(Path.home()).lower()
    leaks = [p for p in files if home.encode("utf-8") in p.read_bytes().lower() or home.replace("\\", "/").encode() in p.read_bytes().lower()]
    if leaks:  # build paths would show the builder's account name
        sys.exit("the builder's home folder is written in: " + ", ".join(str(p.relative_to(dst)) for p in leaks[:10]))
    if development:
        return
    z = OUT / f"{NAME}.zip"
    z.unlink(missing_ok=True)
    with zipfile.ZipFile(z, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as f:
        for p in sorted(p for p in dst.rglob("*") if p.is_file()):
            f.write(p, f"{NAME}/{p.relative_to(dst).as_posix()}")
    print(f"{z.name}: {z.stat().st_size / 1e6:.0f} MB")


def cygwin_sources():
    """(url, sha512) of the source package of every Cygwin package whose files are shipped."""
    owners = {l.split(maxsplit=1)[1] for l in (WIN / "dfc-tools" / "cygwin-packages.txt").read_text().splitlines() if " " in l}
    # Cygwin's setup program leaves the package list it installed from here, in a folder named after the mirror. A newer list
    # may no longer have the installed versions, so it is never downloaded again.
    lists = sorted((DL / "cygpkgs").glob("*/x86_64/setup.ini"))
    problem = f"no setup.ini in {DL / 'cygpkgs'}"
    for p in lists:
        ini = p.read_text(encoding="utf-8", errors="replace")
        found = {full: cygwin_source(ini, full) for full in owners}
        if all(found.values()):
            return sorted((CYGWIN_MIRROR + path, sha) for path, sha in set(found.values()))
        problem = f"{p} does not list " + ", ".join(sorted(full for full, s in found.items() if not s))
    sys.exit(f"""The source code of the Cygwin packages cannot be found: {problem}
The package list has to be the one the engines were installed from. To get both again (about 30 minutes):
  1. delete the folders tools\\dev\\cygwin and tools\\win\\dfc-tools
  2. run scripts\\windows\\fetch-tools.ps1 -Build
  3. run scripts\\windows\\build.ps1 -Sources (the program ZIP must be built again too: it contains these engines)""")


def cygwin_source(ini, full):
    """(path, sha512) of the source package of one installed package, None when the list does not have that version."""
    name, version = re.match(r"(.+?)-(\d.*)$", full).groups()
    block = re.search(rf"^@ {re.escape(name)}\n(.*?)(?=^@ |\Z)", ini, re.S | re.M)
    for part in re.split(r"^\[.*\]$", block.group(1), flags=re.M) if block else ():
        if re.search(rf"^version: {re.escape(version)}$", part, re.M):
            m = re.search(r"^source: (\S+) \d+ (\w+)", part, re.M)
            return m and m.groups()
    return None


def wheel_sources():
    """(url, sha256) of the source release of the Python packages that contain compiled (L)GPL or TSK code, checked against the lock file."""
    lock = (HERE / "requirements.lock").read_text(encoding="ascii")
    for name in ("pytsk3", "libewf-python", "libfwsi-python", "liblnk-python", "libscca-python"):
        version, hashes = re.search(rf"^{name}==(\S+) \\\n((?:\s+--hash=\S+(?: \\)?\n?)+)", lock, re.M).groups()
        with urllib.request.urlopen(f"https://pypi.org/pypi/{name}/{version}/json", timeout=60) as r:
            f = next(u for u in json.load(r)["urls"] if u["packagetype"] == "sdist")
        if f["digests"]["sha256"] not in hashes:
            sys.exit(f"{name}: the source release is not the one in requirements.lock")
        yield f["url"], f["digests"]["sha256"]


def sources():
    folder = DL / "engine-sources"
    folder.mkdir(parents=True, exist_ok=True)
    got = []
    for url, sha in [*MORE_SOURCES, *wheel_sources(), *cygwin_sources()]:
        p = folder / url.rsplit("/", 1)[1]
        if not p.exists():
            print("download", url)
            req = urllib.request.Request(url, headers={"User-Agent": "curl/8"})
            with urllib.request.urlopen(req, timeout=120) as r, open(f"{p}.part", "wb") as f:
                shutil.copyfileobj(r, f)
            os.replace(f"{p}.part", p)
        with open(p, "rb") as f:
            same = hashlib.file_digest(f, "sha512" if len(sha) == 128 else "sha256").hexdigest() == sha
        if not same:
            p.unlink()
            sys.exit(f"{p.name}: checksum differs from the expected one")
        got.append((p, url))
    built = [p for p in (DL / "src").iterdir() if p.name.endswith((".tar.gz", ".tar.xz", ".tar.bz2")) and "gptfdisk" not in p.name]
    z = OUT / f"{NAME}-engine-sources.zip"
    OUT.mkdir(exist_ok=True)
    with zipfile.ZipFile(z, "w", zipfile.ZIP_STORED) as f:
        for p in built:
            f.write(p, f"built-by-dfc/{p.name}")
        for p in [HERE / "build-engines.sh", *(HERE / "patches").iterdir(), ROOT / "scripts" / "windows" / "build-engines.ps1", ROOT / "scripts" / "windows" / "common.ps1"]:
            f.write(p, f"built-by-dfc/build/{p.name}")
        for p, url in got:
            f.write(p, f"upstream/{p.name}")
        f.writestr("SOURCES.txt", "\n".join(f"{sha256(p)}  {p.name}  {url}" for p, url in [*[(p, "see built-by-dfc/build/common.ps1") for p in built], *got]) + "\n")
    print(f"{z.name}: {z.stat().st_size / 1e6:.0f} MB")


if __name__ == "__main__":
    a = argparse.ArgumentParser()
    mode = a.add_mutually_exclusive_group()
    mode.add_argument("--sources", action="store_true")
    mode.add_argument("--development", action="store_true")
    a.add_argument("--check-sources", action="store_true")
    a = a.parse_args()
    if a.check_sources:
        print(f"sources of the Cygwin packages: {len(cygwin_sources())} found")
        sys.exit()
    if a.development:
        build(development=True)
        sys.exit()
    sources() if a.sources else build()
    zips = sorted(OUT.glob(f"{NAME}*.zip"))
    (OUT / "SHA256SUMS.txt").write_text("".join(f"{sha256(p)}  {p.name}\n" for p in zips), encoding="ascii", newline="\n")
