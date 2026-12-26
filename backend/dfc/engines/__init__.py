"""Engine adapter registry: detect presence/version/license; missing engines show install guidance, never vanish."""
import importlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
from contextlib import contextmanager
from functools import lru_cache
from pathlib import Path

from .. import config, winplat

IS_WINDOWS = winplat.IS_WINDOWS
# User-level engines unpacked by scripts/fetch-tools.sh (no sudo). Searched before the system PATH.
TOOLS = config.ROOT / "tools" / "root"
_LIB = TOOLS / "usr/lib/x86_64-linux-gnu"
# Windows: engines prepared by scripts/windows/fetch-tools.ps1, or shipped inside the portable package.
WIN_TOOLS = Path(os.environ.get("DFC_TOOLS_DIR", config.ROOT / "tools" / "win"))
# DFC's engine name -> file under WIN_TOOLS. Everything else is dfc-tools/<name>.exe.
_WIN_EXE = {"testdisk": "testdisk/testdisk_win.exe", "photorec": "testdisk/photorec_win.exe",
            "exiftool": "exiftool/exiftool.exe", "tshark": "wireshark/tshark.exe",
            "mkfs.ext4": "dfc-tools/mke2fs.exe",
            **{n: f"sleuthkit/bin/{n}.exe" for n in ("fls", "mmls", "blkls", "icat", "fsstat", "istat", "img_stat")}}


def tool_env():
    env = dict(os.environ)
    if IS_WINDOWS:
        env["PATH"] = f"{WIN_TOOLS / 'dfc-tools'};" + env.get("PATH", "")
        # testdisk/photorec ask for administrator rights in their manifest. DFC only gives them image files, so they
        # run with the rights DFC has: no UAC prompt, and no way for them to open a physical disk.
        env["__COMPAT_LAYER"] = "RunAsInvoker"
        # not C.UTF-8: the TestDisk/PhotoRec 7.2 build then fails to open names outside ASCII
        env.update(LC_ALL="en_US.UTF-8", PYTHONUTF8="1", MKE2FS_CONFIG=str(WIN_TOOLS / "dfc-tools" / "mke2fs.conf"))
        for k in ("PERL5LIB", "PERL5OPT", "PYTHONHOME", "PYTHONPATH"):  # settings of other software on this PC
            env.pop(k, None)
        return env
    if TOOLS.exists():
        env["PATH"] = f"{TOOLS}/usr/bin:{TOOLS}/usr/sbin:" + env.get("PATH", "")
        env["LD_LIBRARY_PATH"] = f"{_LIB}:" + env.get("LD_LIBRARY_PATH", "")
        env["PERL5LIB"] = f"{TOOLS}/usr/share/perl5"
    return env


def _which_windows(name):
    """Bundled engine first, then a normal installation. Never the current folder (shutil.which would look there
    first on Windows, and the current folder may hold evidence)."""
    p = WIN_TOOLS / _WIN_EXE.get(name, f"dfc-tools/{name}.exe")
    if p.is_file():
        return str(p)
    dirs = [d.strip('"') for d in os.environ.get("PATH", "").split(";")]
    if name == "tshark":
        dirs += [str(Path(os.environ[v]) / "Wireshark") for v in ("ProgramFiles", "ProgramW6432") if os.environ.get(v)]
    for d in dirs:
        if d and os.path.isabs(d) and (f := Path(d) / f"{name}.exe").is_file():
            return str(f)
    return None


def which(name):
    return _which_windows(name) if IS_WINDOWS else shutil.which(name, path=tool_env()["PATH"])


@contextmanager
def short_path(path):
    r"""Path that a command-line engine can open. Beyond 260 characters DFC itself uses the \\?\ form, which most
    engines misread (TSK takes it for a device), so they get a temporary junction to the folder instead."""
    p = str(path)
    if not (IS_WINDOWS and p.startswith("\\\\?\\")):
        yield p
        return
    td = tempfile.mkdtemp(prefix="dfc-")
    links = []

    def alias(target):
        links.append(os.path.join(td, f"d{len(links)}"))
        winplat.junction(links[-1], target)
        return links[-1]
    try:
        # Creating a junction has the same 260 limit for its target, so a deep folder is reached in several hops.
        head, *parts = winplat.strip_extended(os.path.dirname(p)).split("\\")
        at = head + "\\"
        for part in parts:
            if len(at) + len(part) > winplat.MAX_PLAIN - 2:
                at = alias(at)
            at = os.path.join(at, part)
        yield os.path.join(alias(at), os.path.basename(p))
    finally:
        for link in reversed(links):
            if os.path.isjunction(link):
                os.rmdir(link)  # removes the alias, never what it points to
        os.rmdir(td)


def run_on(src, args, writes=None, **kw):
    """run() for an argument list that names the evidence `src`; the caller keeps the real path for provenance. The engine cannot write
    to the evidence, whatever is in it: a parser of hostile files can have a hole. Linux: it can write to `writes` (a folder, or a list
    of folders and files) and nowhere else. Windows: nobody can open the evidence for writing while the engine runs."""
    with short_path(src) as p, _nobody_writes(p):
        return run(writes_only_in(writes, [p if a == str(src) else a for a in args], src), **kw)


@contextmanager
def _nobody_writes(path):
    held = []
    try:
        for p in _files_of(path) if IS_WINDOWS else ():
            hold = winplat.deny_writes(p)
            try:
                hold.__enter__()
                held.append(hold)
            except OSError:  # another program has it open for writing already, or it is no file: the engine only reads, as before
                pass
        yield
    finally:
        for hold in held:
            hold.__exit__(None, None, None)


def _files_of(evidence):
    from .. import disk
    try:
        return disk.parts(evidence)
    except (OSError, ValueError):  # not readable: the engine will say so
        return [str(evidence)]


def writes_only_in(places, args, evidence=None):
    """Command line that runs `args` without write access to anything but `places` (a folder, or a list of folders and files), or to
    anything at all without one. Where the system allows it, the files of the evidence are read-only for it even inside such a folder,
    and reading them leaves no trace (Linux; see readonly.py)."""
    if IS_WINDOWS:
        return args
    limits = {"writes": [str(p) for p in ([places] if isinstance(places, (str, Path)) else places or [])],
              "evidence": [os.path.realpath(p) for p in _files_of(evidence)] if evidence else []}
    held = {*limits["writes"], *map(os.path.dirname, limits["evidence"])}
    if len(json.dumps(limits, ensure_ascii=False).encode(errors="surrogateescape")) > 120_000:  # longer than an argument can be: an image in very many parts
        limits["evidence"] = []
    cmd = _Limited([sys.executable, "-I", "-S", str(Path(__file__).with_name("readonly.py")), json.dumps(limits, ensure_ascii=False), *args])
    cmd.held = held
    return cmd


class _Limited(list):
    held = ()  # folders on whose disks the command works


@contextmanager
def _in_use(folders):
    """Their disks cannot be unmounted meanwhile. The engine has its own view of the mounts, so the system would not see it using them and
    would call a USB stick safe to remove."""
    fds = []
    try:
        for p in folders:
            try:
                fds.append(os.open(p, os.O_PATH | os.O_CLOEXEC))
            except OSError:  # not there: the engine will say so
                pass
        yield
    finally:
        for fd in fds:
            os.close(fd)


def run(args, timeout=600, env=None, **kw):
    """Run an external engine with the DFC tool environment; never via a shell."""
    args, held, kw = _prepared(args, env, kw)
    with _in_use(held):
        return subprocess.run(args, capture_output=True, timeout=timeout, **kw)


def lines_on(src, args, timeout=600, longest=1 << 20):
    """run_on() for output of any size: its lines as they come, none of them kept, a longer one cut. RuntimeError when the engine fails or does not
    end in time. Ends the engine when the caller stops asking."""
    with short_path(src) as p, _nobody_writes(p), tempfile.TemporaryFile() as errors:
        args, held, kw = _prepared(writes_only_in(None, [p if a == str(src) else a for a in args], src), None, {})
        with _in_use(held), subprocess.Popen(args, stdout=subprocess.PIPE, stderr=errors, **kw) as engine:
            late = threading.Event()
            clock = threading.Timer(timeout, lambda: (late.set(), engine.kill()))
            clock.daemon = True
            clock.start()
            try:
                while line := engine.stdout.readline(longest):
                    whole = line.endswith("\n")
                    yield line.rstrip("\r\n")
                    while not whole and (rest := engine.stdout.readline(longest)):
                        whole = rest.endswith("\n")
                engine.wait()
            finally:
                clock.cancel()
                if engine.poll() is None:
                    engine.kill()
        if late.is_set():
            raise RuntimeError(f"{timeout}초 안에 끝나지 않아 멈췄습니다 / stopped after {timeout} seconds")
        if engine.returncode:
            errors.seek(0)
            raise RuntimeError(errors.read(4000).decode("utf-8", "replace").strip()[:500])


def _prepared(args, env, kw):
    """(arguments, folders in use, settings) for starting an engine."""
    if kw.pop("text", True):  # engines print UTF-8; Windows' own default (cp949 on Korean systems) would garble it
        kw.update(encoding="utf-8", errors="replace")
    if IS_WINDOWS:
        kw["creationflags"] = subprocess.CREATE_NO_WINDOW
    if "input" not in kw:
        kw["stdin"] = subprocess.DEVNULL  # an engine that asks a question must fail, not wait for ever
    kw["env"] = env = {**tool_env(), **(env or {})}
    held, args = getattr(args, "held", ()), [str(a) for a in args]
    if IS_WINDOWS:
        env["CYGWIN"], args = _as_written(args)
    return args, held, kw


def _as_written(args):
    """(CYGWIN setting, command) with which a Cygwin program gets its arguments as they are. Started from a Windows program it expands
    {1}, [1], * and ' in them: "disk{1}.img" opened disk1.img beside it, for reading and for writing, after DFC had checked the other
    name. "noglob" stops that but splits an argument with a " in it (the title of a case; no file name has one). Then every argument
    is put in quotes, where nothing is expanded either."""
    if not any('"' in a for a in args):
        return "noglob", args
    return "", " ".join('"' + re.sub(r'(\\*)("|$)', lambda m: m[1] * 2 + ("\\" + m[2] if m[2] else ""), a) + '"' for a in args)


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
    "ddrescue": ("GNU ddrescue", "bin", "ddrescue", "GPL-2.0+ (subprocess only)", "scripts/fetch-tools.sh",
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
WIN_HINT = "scripts/windows/fetch-tools.ps1"
# Engines without a Windows build that DFC can use: said plainly instead of an install hint that leads nowhere.
WIN_UNSUPPORTED = {
    "foremost": "Windows용 공식 빌드 없음(PhotoRec과 DFC 카버로 대체) / no official Windows build; use PhotoRec or the DFC carver",
    "plaso": "Windows용 공식 실행 파일 없음(소스 설치만 제공) / no official Windows binary, source install only",
    "bulk_extractor": "검증한 공식 Windows 빌드 없음 / no verified official Windows build",
}


def _volatility_folder():
    """Where the separately fetched Volatility 3 is (volatility.py), for Python's module search. An installed one comes first."""
    from . import volatility
    if IS_WINDOWS and volatility.folder().is_dir() and str(volatility.folder()) not in sys.path:
        sys.path.append(str(volatility.folder()))
    return str(volatility.folder())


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
            "available": False, "version": None, "path": None, "unsupported": False, "separate": False}
    if IS_WINDOWS and engine_id == "volatility3":  # not in the package: everyone reads its licence and fetches it (volatility.py)
        _volatility_folder()
        info["separate"], info["install"] = True, "dfc.cmd volatility"
    if IS_WINDOWS and kind == "bin":
        info["install"] = WIN_UNSUPPORTED.get(engine_id, WIN_HINT)
        info["unsupported"] = engine_id in WIN_UNSUPPORTED
        probe = {"mcopy": "mtools"}.get(probe, probe)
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
            info["local"] = str(path).startswith(str(WIN_TOOLS if IS_WINDOWS else TOOLS))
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
