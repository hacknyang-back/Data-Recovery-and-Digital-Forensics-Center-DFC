"""Background jobs: progress, cancel, interrupt-safe state, resume (for kinds that support it)."""
import json
import threading
import time
import traceback

from . import db

KINDS = {}  # kind -> fn(params, ctx) -> (result, provenance)
CANCELLABLE = {}  # kind -> True or fn(params) -> bool: only kinds that really check ctx.should_stop()
_stops: dict[int, threading.Event] = {}
_submit_lock = threading.Lock()


class Cancelled(Exception):
    """Raised by a kind that stopped before it had a result worth keeping."""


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
        self.stopped = False  # True only once the kind itself saw the stop request

    def progress(self, p, msg=None):
        now = time.time()
        if now - self._last > 0.3 or p >= 1:  # throttle DB writes
            self._last = now
            db.ex("UPDATE jobs SET progress=?, message=COALESCE(?, message), updated=? WHERE id=?",
                  (round(p, 4), msg, now, self.id))

    def should_stop(self):
        if _stops[self.id].is_set():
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
    _stops[jid] = threading.Event()
    threading.Thread(target=_run, args=(jid,), daemon=True, name=f"dfc-job-{jid}").start()


def _run(jid):
    job = db.one("SELECT * FROM jobs WHERE id=?", (jid,))
    db.ex("UPDATE jobs SET status='running', updated=? WHERE id=?", (time.time(), jid))
    ctx = Ctx(jid)
    try:
        result, prov = KINDS[job["kind"]](json.loads(job["params"]), ctx)
        # "cancelled" only when the kind actually stopped early; a job that ran to the end is done
        status = "cancelled" if ctx.stopped else "done"
        db.ex("UPDATE jobs SET status=?, progress=?, result=?, provenance=?, updated=? WHERE id=?",
              (status, 1.0 if status == "done" else None, json.dumps(result, default=str), json.dumps(prov),
               time.time(), jid))
    except Cancelled:
        db.ex("UPDATE jobs SET status='cancelled', progress=NULL, message=?, updated=? WHERE id=?",
              ("stopped before a result", time.time(), jid))
    except Exception as e:  # failure reason is shown to the user, never swallowed
        db.ex("UPDATE jobs SET status='failed', message=?, updated=? WHERE id=?",
              (f"{type(e).__name__}: {e}", time.time(), jid))
        traceback.print_exc()
    db.audit(job["case_id"], "job.finish", job=jid, kind=job["kind"])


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


def get(jid):
    j = db.one("SELECT * FROM jobs WHERE id=?", (jid,))
    if j:
        for k in ("params", "result", "provenance"):
            j[k] = json.loads(j[k]) if j[k] else None
        j["cancellable"] = cancellable(j["kind"], j["params"] or {})
    return j


def wait(jid, timeout=120):
    end = time.time() + timeout
    while time.time() < end:
        j = get(jid)
        if j["status"] not in ("queued", "running"):
            return j
        time.sleep(0.1)
    raise TimeoutError(jid)
