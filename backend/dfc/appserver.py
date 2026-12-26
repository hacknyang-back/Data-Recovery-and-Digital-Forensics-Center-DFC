"""Desktop host for the DFC backend: one instance per data folder, port fallback, run log, clean shutdown.

`python -m dfc app` prints exactly one JSON line on stdout and then serves until it is told to stop:
  {"event": "ready", "url": "http://127.0.0.1:8760/", "pid": 1, "data_dir": "..."}      serving
  {"event": "already-running", "url": ...}   exit code 3, another instance owns this data folder
  {"event": "error", "message": ...}         exit code 4, details in <data>/logs/dfc.log
The url carries a one-time-per-run key; without it the API answers 401 (see api.require_key).
It stops when the owner closes its stdin (--parent-pipe, used by the desktop window), on POST /api/system/shutdown with
the token from <data>/runtime.json (used by stop.ps1), or on Ctrl+C.
"""
import hmac
import ipaddress
import json
import logging
import logging.handlers
import os
import re
import secrets
import socket
import sys
import threading
import time

from . import config, winplat

PORT_TRIES = 10  # 8760..8769


class AlreadyRunning(Exception):
    pass


class InstanceLock:
    """Advisory lock on <data>/dfc.lock. The OS drops it when the process ends, so a crash never leaves it stale."""

    def __init__(self, path):
        self.f = open(path, "a+b")
        try:
            if winplat.IS_WINDOWS:
                import msvcrt
                self.f.seek(0)
                msvcrt.locking(self.f.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(self.f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            self.f.close()
            raise AlreadyRunning from None

    def release(self):
        self.f.close()


def runtime_file():
    return config.DATA_DIR / "runtime.json"


def read_runtime():
    try:
        return json.loads(runtime_file().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def bind(port, tries=PORT_TRIES, host="127.0.0.1"):
    """First free port from `port`. Exclusive: no other program can bind the same address behind our back."""
    last = None
    for p in range(port, port + tries):
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        if winplat.IS_WINDOWS:
            s.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        try:
            s.bind((host, p))
            s.listen(128)
            return s
        except OSError as x:
            last = x
            s.close()
    raise OSError(f"포트 {port}-{port + tries - 1}을 모두 사용할 수 없습니다 / no free port in that range: {last}")


def _logging():
    logs = config.DATA_DIR / "logs"
    logs.mkdir(parents=True, exist_ok=True)
    h = logging.handlers.RotatingFileHandler(logs / "dfc.log", maxBytes=1 << 20, backupCount=3, encoding="utf-8")
    h.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    root = logging.getLogger()
    root.addHandler(h)
    root.setLevel(logging.INFO)
    return logging.getLogger("dfc")


class _LogStream:
    """Tracebacks printed by worker threads go to the run log (a windowed program has no console)."""

    def __init__(self, log):
        self.log, self.buf = log, ""

    def write(self, s):
        self.buf += s
        *lines, self.buf = self.buf.split("\n")
        for ln in lines:
            if ln.strip():
                self.log.error(ln)
        return len(s)

    def flush(self):
        pass

    def isatty(self):
        return False


def _private_temp():
    """Temporary copies of evidence files stay in the user's own data folder. TMP can point anywhere, even to a folder
    every account on the PC can read. This instance owns the data folder, so leftovers of a crash are removed first. The folder has a
    name that nobody else uses: with a data folder in the home folder or on an external disk, "tmp" can be the user's, with evidence in it."""
    import shutil
    import tempfile
    tmp = config.DATA_DIR / ".dfc-tmp"
    shutil.rmtree(tmp, ignore_errors=True)
    tmp.mkdir(exist_ok=True)
    tempfile.tempdir = str(tmp)
    os.environ.update(TMP=str(tmp), TEMP=str(tmp), TMPDIR=str(tmp))


def _private_folder():
    """The portable folder lies where the user put it, and in C:\\Tools every account of the PC can read what is there. The data folder in it is
    DFC's own: on the disk of Windows it is opened to this account only. Elsewhere it stays as it is: on a USB disk that is carried to another PC,
    the same person is another account there and would be locked out."""
    if not config.PORTABLE:
        return
    if config.DATA_DIR.drive.upper() != os.environ.get("SystemDrive", "C:").upper():
        logging.getLogger("dfc").info("data folder not on the disk of Windows: who can read it depends on that disk")
    elif not winplat.only_this_account(config.DATA_DIR):
        logging.getLogger("dfc").warning("could not restrict the data folder to this account")


def _without_key(record):
    """The access log names every address that was asked for, and the first one has the key in it."""
    record.args = tuple(re.sub(r"([?&]key=)[^&]*", r"\1...", a) if isinstance(a, str) else a for a in record.args or ())
    return True


def _say(event, **kw):
    print(json.dumps({"event": event, **kw}, ensure_ascii=True), flush=True)


def main(port=None, parent_pipe=False):
    lock = None
    if not winplat.IS_WINDOWS:
        os.umask(0o077)  # case data, and the key in runtime.json, are for this account only (as in scripts/run.sh)
    try:
        config.ensure_dirs()
        for _ in range(20):  # the owner may still be starting (publishing its address) or just ending: give it a moment
            try:
                lock = InstanceLock(config.DATA_DIR / "dfc.lock")
                break
            except AlreadyRunning:
                if rt := read_runtime():
                    _say("already-running", url=rt.get("open", rt["url"]), pid=rt["pid"], data_dir=str(config.DATA_DIR), app=rt.get("app"))
                    return 3
                time.sleep(0.25)
    except OSError as x:
        _say("error", message=f"데이터 폴더를 쓸 수 없습니다 / data folder not writable: {config.DATA_DIR}: {x}")
        return 4
    if not lock:
        _say("already-running", url=None, pid=None, data_dir=str(config.DATA_DIR), app=None)
        return 3
    runtime_file().unlink(missing_ok=True)  # left by a crash
    log = _logging()
    _private_folder()
    try:
        sock = bind(port or config.PORT)
    except OSError as x:
        log.error("%s", x)
        _say("error", message=str(x))
        lock.release()
        return 4
    try:
        return _serve(sock, lock, log, parent_pipe)
    except Exception as x:  # a library that does not load, a damaged database ...: a windowed program must say why
        log.exception("could not start")
        _say("error", message=f"{type(x).__name__}: {x}\n\n{config.DATA_DIR / 'logs' / 'dfc.log'}")
        runtime_file().unlink(missing_ok=True)
        lock.release()
        return 4


def serve():
    """`python -m dfc serve`, what scripts/run.sh starts: in the foreground, at the configured address, until Ctrl+C."""
    if not winplat.IS_WINDOWS:
        os.umask(0o077)
    try:
        address = ipaddress.IPv4Address("127.0.0.1" if config.HOST == "localhost" else config.HOST)
    except ValueError:
        return _refuse(f"DFC_HOST에는 이 PC의 IPv4 주소를 적으세요 / DFC_HOST must be an IPv4 address of this PC: {config.HOST}")
    if address.is_unspecified:
        return _refuse("DFC_HOST=0.0.0.0은 모든 네트워크에 사건 자료를 엽니다. 쓸 네트워크의 주소 하나를 적으세요 / "
                       "this would open the cases to every network: give the one address that is meant")
    try:
        config.ensure_dirs()
        lock = InstanceLock(config.DATA_DIR / "dfc.lock")
    except AlreadyRunning:
        return _refuse(f"같은 자료 폴더를 쓰는 DFC가 이미 켜져 있습니다 / another DFC is running with this data folder: {config.DATA_DIR}", 3)
    except OSError as x:
        return _refuse(f"자료 폴더를 쓸 수 없습니다 / data folder not writable: {config.DATA_DIR}: {x}", 4)
    try:
        winplat.own_process_tree()  # Windows: engines and parsers end with DFC
        _private_folder()
        _private_temp()
        import uvicorn
        from . import api
        if winplat.IS_WINDOWS or not address.is_loopback:  # reachable by others: only who has this address with its key gets in
            key = secrets.token_urlsafe(32)
            api.require_key(key, config.PORT)
            why = ("이 PC의 다른 계정도 닿는 주소입니다. 아래 주소로만 열 수 있습니다 / reachable by every account of this PC, only with this address:" if address.is_loopback else
                   "다른 PC에서도 닿는 주소입니다. 아래 주소를 아는 사람만 열 수 있고, 내용은 암호화되지 않습니다 / reachable from other PCs, only with this address, and not encrypted:")
            print(f"{why}\n  http://{address}:{config.PORT}/?key={key}", file=sys.stderr, flush=True)
            logging.getLogger("uvicorn.access").addFilter(_without_key)
        # proxy_headers: by default uvicorn believes a line "X-Forwarded-For" from this PC, and peer.may_use() would ask about an address that the
        # other account made up
        uvicorn.run(api.app, host=str(address), port=config.PORT, access_log=address.is_loopback, proxy_headers=False)
        return 0
    finally:
        lock.release()


def _refuse(why, code=4):
    print(why, file=sys.stderr)
    return code


def _serve(sock, lock, log, parent_pipe):
    contained = winplat.own_process_tree()
    _private_temp()
    os.environ["OTEL_SDK_DISABLED"] = "true"  # FastAPI can export telemetry when the environment asks for it: never here

    import uvicorn
    from fastapi import Header, HTTPException
    from . import api

    server = uvicorn.Server(uvicorn.Config(api.app, log_config=None, access_log=False, proxy_headers=False, timeout_graceful_shutdown=3))
    token = secrets.token_urlsafe(32)
    # 127.0.0.1 is shared by every account on this PC. The key keeps other users and programs out of the case data.
    key = secrets.token_urlsafe(32)
    api.require_key(key, sock.getsockname()[1])

    @api.app.post("/api/system/shutdown", include_in_schema=False)
    def shutdown(x_dfc_token: str = Header("")):
        if not hmac.compare_digest(x_dfc_token.encode(), token.encode()):
            raise HTTPException(403)
        server.should_exit = True
        return {"ok": True}

    if parent_pipe:
        def watch():
            try:
                # not sys.stdin: its lock would still be held here when the interpreter shuts down, which aborts the process
                while os.read(0, 1):
                    pass
            except (OSError, ValueError):
                pass
            log.info("owner closed the pipe: stopping")
            server.should_exit = True
        threading.Thread(target=watch, daemon=True, name="dfc-owner").start()

    url = f"http://127.0.0.1:{sock.getsockname()[1]}/"
    opener = f"{url}?key={key}"
    info = {"url": url, "open": opener, "app": str(config.ROOT), "pid": os.getpid(), "version": config.VERSION, "edition": config.EDITION,
            "started": time.time(), "token": token}
    log.info("start version=%s edition=%s pid=%s url=%s contained=%s python=%s", config.VERSION, config.EDITION,
             os.getpid(), url, contained, sys.version.split()[0])

    def announce():
        while not server.started and not server.should_exit:
            time.sleep(0.02)
        if server.started:
            runtime_file().write_text(json.dumps(info), encoding="utf-8")
            _say("ready", url=opener, pid=os.getpid(), data_dir=str(config.DATA_DIR), app=str(config.ROOT))
            sys.stderr = _LogStream(logging.getLogger("dfc.stderr"))
    threading.Thread(target=announce, daemon=True, name="dfc-announce").start()
    try:
        server.run(sockets=[sock])
    finally:
        runtime_file().unlink(missing_ok=True)
        busy = [t.name for t in threading.enumerate() if t.name.startswith("dfc-job-")]
        log.info("stopped%s", f", interrupted: {', '.join(busy)}" if busy else "")
        logging.shutdown()
        lock.release()
    if busy:  # a job in the middle of a read cannot be unwound: end now, its engines go with the job object
        sys.stdout.flush()
        os._exit(0)
    return 0


def stop(timeout=15):
    """Ask the instance that owns this data folder to stop. Returns a status word."""
    import urllib.request
    rt = read_runtime()
    if not rt or not status()["running"]:  # never send the token to whatever listens on a dead instance's port
        return "not-running"
    req = urllib.request.Request(rt["url"] + "api/system/shutdown", method="POST", headers={"X-DFC-Token": rt["token"]})
    try:
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))  # never through a system proxy
        opener.open(req, timeout=5).read()
    except OSError:
        pass
    end = time.time() + timeout
    while time.time() < end:
        try:
            InstanceLock(config.DATA_DIR / "dfc.lock").release()
            runtime_file().unlink(missing_ok=True)
            return "stopped"
        except AlreadyRunning:
            time.sleep(0.2)
    return "still-running"


def status():
    rt = read_runtime()
    try:
        InstanceLock(config.DATA_DIR / "dfc.lock").release()
        return {"running": False, "data_dir": str(config.DATA_DIR), "version": config.VERSION, "edition": config.EDITION}
    except AlreadyRunning:
        return {"running": True, "data_dir": str(config.DATA_DIR),
                **{k: v for k, v in (rt or {}).items() if k not in ("token", "open")}}
    except FileNotFoundError:  # never started with this data folder
        return {"running": False, "data_dir": str(config.DATA_DIR), "version": config.VERSION, "edition": config.EDITION}
    except OSError as x:
        return {"running": False, "data_dir": str(config.DATA_DIR), "error": str(x)}
