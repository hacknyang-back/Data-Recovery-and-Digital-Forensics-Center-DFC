"""Background jobs: progress, cancel, interrupt-safe state, resume (for kinds that support it)."""
import json
import sqlite3
import threading
import time
import traceback

from . import db

KINDS = {}  # kind -> fn(params, ctx) -> (result, provenance)
CANCELLABLE = {}  # kind -> True or fn(params) -> bool: only kinds that really check ctx.should_stop()
_stops: dict[int, threading.Event] = {}
_unsaved: dict[int, dict] = {}  # how a job ended, while the database cannot take it (disk full)
_submit_lock = threading.Lock()


class Cancelled(Exception):
    """Raised by a kind that stopped before it had a result worth keeping."""


class Incomplete(Exception):
    """A job that failed on the way: `result` says what is there all the same, and where. It is never started again by itself."""

    def __init__(self, why, result):
        super().__init__(why)
        self.result = result


_here = threading.local()  # .ctx: the job that this thread works on


def stop_here():
    """Ends the work of this thread when its job was told to stop. For the places where evidence can keep a job busy without end."""
    ctx = getattr(_here, "ctx", None)
    if ctx and ctx.should_stop():
        raise Cancelled()


def kind(name, cancellable=False):
    def deco(fn):
        KINDS[name] = fn
        if cancellable:
            CANCELLABLE[name] = cancellable
        return fn
    return deco


def cancellable(kind_name, params):
    c = CANCELLABLE.get(kind_name, False)
    return bool(c(params) if callable(c) else c)


class Ctx:
    def __init__(self, job_id):
        self.id = job_id
        self._last = 0.0
        self._stop = _stops.get(job_id) or threading.Event()
        self.stopped = False  # True only once the kind itself saw the stop request

    def progress(self, p, msg=None):
        now = time.time()
        if now - self._last > 0.3 or p >= 1:  # throttle DB writes
            self._last = now
            db.ex("UPDATE jobs SET progress=?, message=COALESCE(?, message), updated=? WHERE id=?",
                  (round(p, 4), msg, now, self.id))

    def works_with(self, provenance):
        """Recorded before the work begins, so that a job that is cut off also says what did it. Only the end of the job says `completed`."""
        db.ex("UPDATE jobs SET provenance=?, result=NULL, updated=? WHERE id=?", (json.dumps(provenance := {**provenance, "completed": False}), time.time(), self.id))
        return provenance

    def should_stop(self):
        if self._stop.is_set():
            self.stopped = True
        return self.stopped


def running_twin(kind_name, params, case_id):
    """A queued/running job of the same kind, case and parameters (a double click, a second tab)."""
    for j in db.q("SELECT id, params FROM jobs WHERE kind=? AND case_id IS ? AND status IN ('queued','running')",
                  (kind_name, case_id)):
        if json.loads(j["params"] or "{}") == params:
            return j["id"]
    return None


def submit(kind_name, params, case_id=None, reuse=False):
    """Start a job. With reuse=True an identical job that is still running is returned instead of a second copy."""
    if kind_name not in KINDS:
        raise ValueError(f"unknown job kind {kind_name}")
    with _submit_lock:
        if reuse and (twin := running_twin(kind_name, params, case_id)):
            return twin
        now = time.time()
        jid = db.ex("INSERT INTO jobs(case_id, kind, params, status, created, updated) VALUES(?,?,?,?,?,?)",
                    (case_id, kind_name, json.dumps(params), "queued", now, now))
    db.audit(case_id, "job.submit", job=jid, kind=kind_name, params=params)
    _start(jid)
    return jid


def _start(jid):
    with _submit_lock:
        _stops[jid] = threading.Event()
    threading.Thread(target=_run, args=(jid,), daemon=True, name=f"dfc-job-{jid}").start()


def _run(jid):
    stop = _stops[jid]
    try:
        _work(jid)
    finally:  # an event is an operating-system handle on Windows; the job may already have been resumed with a new one
        with _submit_lock:
            if _stops.get(jid) is stop:
                del _stops[jid]


def _work(jid):
    job = db.one("SELECT * FROM jobs WHERE id=?", (jid,))
    ctx = _here.ctx = Ctx(jid)
    try:
        db.ex("UPDATE jobs SET status='running', updated=? WHERE id=?", (time.time(), jid))
        result, prov = KINDS[job["kind"]](json.loads(job["params"]), ctx)
        # "cancelled" only when the kind actually stopped early; a job that ran to the end is done
        status = "cancelled" if ctx.stopped else "done"
        db.ex("UPDATE jobs SET status=?, progress=?, result=?, provenance=?, updated=? WHERE id=?",
              (status, 1.0 if status == "done" else None, json.dumps(result, default=str), json.dumps(prov),
               time.time(), jid))
    except Cancelled:
        _until_saved(jid, lambda: db.ex("UPDATE jobs SET status='cancelled', progress=NULL, message=?, updated=? WHERE id=?",
                                        ("stopped before a result", time.time(), jid)),
                     status="cancelled", progress=None, message="stopped before a result")
    except Exception as e:  # failure reason is shown to the user, never swallowed
        traceback.print_exc()
        left = json.dumps(e.result, default=str) if isinstance(e, Incomplete) else None
        why = str(e) if left else f"{type(e).__name__}: {e}"
        _until_saved(jid, lambda: db.ex("UPDATE jobs SET status='failed', message=?, result=?, updated=? WHERE id=?", (why, left, time.time(), jid)),
                     status="failed", message=why)
    _until_saved(jid, lambda: db.audit(job["case_id"], "job.finish", job=jid, kind=job["kind"]))


def _until_saved(jid, save, **state):
    """Store how a job ended. On a full disk even that fails, and the job would look 'running' until the next start:
    get() reports the remembered state at once, and it is written as soon as there is room."""
    while True:
        try:
            save()
            _unsaved.pop(jid, None)
            return
        except sqlite3.Error:
            _unsaved[jid] = state or _unsaved.get(jid, {})
            time.sleep(1)


def cancel(jid):
    """Ask a running job to stop. False when this kind cannot stop part-way (it would only pretend to)."""
    j = get(jid)
    if not j or j["status"] not in ("queued", "running") or not cancellable(j["kind"], j["params"] or {}):
        return False
    ev = _stops.get(jid)
    if ev:
        ev.set()
    return bool(ev)


def resume(jid):
    """Restart a stopped job. Returns the id of an identical job that is already running instead of a second copy."""
    with _submit_lock:
        job = db.one("SELECT * FROM jobs WHERE id=?", (jid,))
        if not job or job["status"] not in ("interrupted", "cancelled", "failed"):
            return jid
        if twin := running_twin(job["kind"], json.loads(job["params"] or "{}"), job["case_id"]):
            return twin
        db.ex("UPDATE jobs SET status='queued', message='resumed' WHERE id=?", (jid,))
    _start(jid)
    return jid


def recover_after_restart():
    """Jobs that were running when the process died become 'interrupted' (resumable), never silently lost."""
    db.ex("UPDATE jobs SET status='interrupted', message='process restarted' WHERE status IN ('running','queued')")


def gaps(result):
    """What a finished job could not read or left out, as text. A result with gaps is never shown as plain 'done'."""
    if not isinstance(result, dict):
        return []
    parts = [p for p in result.get("partitions") or [] if isinstance(p, dict)]
    parts += [p["windows"] for p in parts if isinstance(p.get("windows"), dict)]  # v0.3.1 kept its errors there
    out = [*(result.get("limits") or []), *(x for p in parts for k in ("errors", "limits") for x in p.get(k) or [])]
    if (result.get("bad_bytes") or 0) > (result.get("unread_end") or 0):  # a copy; when only the end is missing, that is among its limits
        n, places = result["bad_bytes"], len(result.get("bad_sectors") or [])
        out.append(f"읽지 못해 0으로 채운 곳 {places:,}군데, {n:,}바이트 / {places:,} areas, {n:,} bytes, could not be read and are zeros in the copy")
    memory = result.get("memory")
    if isinstance(memory, dict):
        out += [f"{plugin}: {why}" for plugin, why in (memory.get("errors") or {}).items()]
    return out


def assumptions(result):
    """What had to be assumed to state a time in UTC (FAT and syslog carry no time zone)."""
    if not isinstance(result, dict):
        return []
    parts = [p for p in result.get("partitions") or [] if isinstance(p, dict)]
    return [*(result.get("assumptions") or []), *(a for p in parts for a in (p.get("linux") or {}).get("assumptions") or [])]


def get(jid):
    j = db.one("SELECT * FROM jobs WHERE id=?", (jid,))
    if j:
        j.update(_unsaved.get(jid, {}))
        for k in ("params", "result", "provenance"):
            j[k] = json.loads(j[k]) if j[k] else None
        j["cancellable"] = cancellable(j["kind"], j["params"] or {})
        j["gaps"], j["assumptions"] = len(gaps(j["result"])), assumptions(j["result"])
    return j


def wait(jid, timeout=120):
    end = time.time() + timeout
    while time.time() < end:
        j = get(jid)
        if j["status"] not in ("queued", "running"):
            return j
        time.sleep(0.1)
    raise TimeoutError(jid)
