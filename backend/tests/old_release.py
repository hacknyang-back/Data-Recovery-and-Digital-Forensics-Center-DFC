"""Runs in a process of its own, called by test_update_from_releases.py: python old_release.py <backend folder> <make|read|copy> <in.json>.
`make` uses the real code of an old release (checked out next to the test) and leaves a data folder the way a user would have it."""
import json
import os
import sys
import threading
import time

backend, what, setup = sys.argv[1:]
sys.path.insert(0, backend)
S = json.load(open(setup, encoding="utf-8"))
if os.name == "nt" and what == "make" and S.get("linux_only"):  # v0.3.x ran on Linux only; a few calls stand between them and Windows
    import shutil
    from types import SimpleNamespace
    _open = os.open
    os.open = lambda p, flags, *a, **k: _open(p, flags | os.O_BINARY, *a, **k)

    def pread(fd, n, off):
        os.lseek(fd, off, os.SEEK_SET)
        return os.read(fd, n)
    os.pread = pread
    os.major = os.minor = lambda dev: 0  # no /sys either: "cannot tell", which is fine for an image file as the source
    os.statvfs = lambda p: SimpleNamespace(f_bavail=shutil.disk_usage(p).free, f_frsize=1, f_blocks=shutil.disk_usage(p).total, f_bfree=shutil.disk_usage(p).free)

from fastapi.testclient import TestClient  # noqa: E402

from dfc import api, config, imaging  # noqa: E402

out = {"version": config.VERSION}
with TestClient(api.app, base_url="http://127.0.0.1") as c:
    def ok(r):
        assert r.status_code < 400, r.text
        return r.json()

    def wait(jid):
        for _ in range(1200):
            j = ok(c.get(f"/api/jobs/{jid}"))
            if j["status"] not in ("queued", "running"):
                return j
            time.sleep(0.05)
        raise TimeoutError(j)

    def start(kind, **params):
        return ok(c.post("/api/jobs", json={"kind": kind, "case_id": S["case"], "params": params}))["id"]

    if what == "make":
        S["case"] = ok(c.post("/api/cases", json={"name": "옛 사건 old case"}))["id"]
        ok(c.post(f"/api/cases/{S['case']}/notes", json={"body": "메모 note"}))
        ev = {}
        for name, path in S["sources"].items():
            ev[name] = ok(c.post(f"/api/cases/{S['case']}/evidence", json={"path": path}))["id"]
        for _ in range(600):
            if all(ok(c.get(f"/api/evidence/{e}"))["sha256"] for e in ev.values()):
                break
            time.sleep(0.05)
        for kind in ("timeline", "artifacts"):
            assert wait(start(kind, evidence_id=ev["lab"]))["status"] == "done"
        assert wait(start("image", evidence_id=ev["finished"]))["status"] == "done"
        real, reached, go, reads = imaging.FileReader.pread, threading.Event(), threading.Event(), []

        def slow(self, off, n):
            reads.append(off)
            if len(reads) == 10:
                reached.set()
                go.wait(30)
            return real(self, off, n)
        imaging.FileReader.pread = slow
        for name in ("stopped", "exchanged"):
            reads.clear(), reached.clear(), go.clear()
            jid = start("image", evidence_id=ev[name])
            assert reached.wait(30)
            c.post(f"/api/jobs/{jid}/cancel")
            go.set()
            assert wait(jid)["status"] in ("cancelled", "paused", "interrupted"), ok(c.get(f"/api/jobs/{jid}"))
        out.update(case=S["case"], evidence=ev)
        reads.clear(), reached.clear(), go.clear()
        start("image", evidence_id=ev["crashed"])
        assert reached.wait(30)
        sys.stdout.write(json.dumps(out))
        sys.stdout.flush()
        os._exit(0)  # in the middle of a copy: nothing is tidied up, as when the PC loses power
    if what == "copy":
        for name, eid in S["evidence"].items():
            if name != "lab":
                j = wait(start("image", evidence_id=eid))
                out[name] = {"status": j["status"], "error": j.get("error"), "result": j.get("result")}
    case = ok(c.get(f"/api/cases/{S['case']}"))
    out["evidence"] = {e["id"]: {k: e[k] for k in ("path", "sha256", "md5", "size")} for e in case["evidence"]}
    out["notes"] = [n["body"] for n in case["notes"]]
    out["jobs"] = {j["id"]: [j["kind"], j["status"]] for j in ok(c.get(f"/api/jobs?case_id={S['case']}"))}
    out["timeline"] = len(ok(c.get(f"/api/cases/{S['case']}/timeline?limit=100000")))
    out["artifacts"] = bool(ok(c.get(f"/api/evidence/{S['evidence']['lab']}/artifacts")))
    out["report"] = len(c.get(f"/api/cases/{S['case']}/report.html").text)
print(json.dumps(out))
