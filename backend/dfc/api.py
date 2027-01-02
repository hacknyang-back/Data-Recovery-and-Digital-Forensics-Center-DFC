"""DFC HTTP API. Localhost-bound by default; every analysis call is read-only on the evidence."""
import asyncio
import csv
from collections import deque
import datetime
import hmac
import html
import io
import json
import os
import re
import sqlite3
import threading
import time
from pathlib import Path

import yaml
from fastapi import Body, FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, PlainTextResponse, RedirectResponse, Response
from starlette.middleware.trustedhost import TrustedHostMiddleware
from fastapi.staticfiles import StaticFiles

from . import academy, config, db, disk, edu, engines, jobs, network, peer, safety, services, templates, winplat

from contextlib import asynccontextmanager


@asynccontextmanager
async def _lifespan(_app):
    config.ensure_dirs()
    jobs.recover_after_restart()
    yield


# no /docs and /redoc: those pages load a script from another server into the address that can read every case. /openapi.json stays
app = FastAPI(title="HackNyang DFC", version=config.VERSION, lifespan=_lifespan, docs_url=None, redoc_url=None)

# The screen needs nothing from elsewhere. Should a name from the evidence ever end up in the page as markup, no script in it runs and
# nothing can be sent to another server. Styles: the report brings its own.
_CSP = ("default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; font-src 'self' data:; object-src 'none'; "
        "base-uri 'none'; form-action 'self'; frame-ancestors 'self'")


@app.middleware("http")
async def protect_answers(request: Request, call_next):
    r = await call_next(request)
    r.headers.setdefault("Content-Security-Policy", _CSP)  # a recovered file has a stricter one
    r.headers.setdefault("X-Content-Type-Options", "nosniff")
    r.headers.setdefault("Referrer-Policy", "same-origin")
    if request.scope["path"].startswith("/api/"):
        r.headers.setdefault("Cache-Control", "no-store")  # case data does not stay in the browser's folder
    return r


_key = None


def require_key(key, port):
    """Packaged program: only a browser that opened the address with the key may use the API. 127.0.0.1 is shared by all
    accounts of a PC. The cookie name carries the port because browsers share cookies between the ports of one host."""
    global _key
    _key = (f"dfc_{port}", key)


@app.middleware("http")
async def check_browser_origin(request: Request, call_next):
    # Windows: a backslash or colon in a URL path can only mean a drive, a share or a stream. Looking up \\server\share would
    # make this PC log on to that server, so such requests end here, before any file lookup.
    if safety.IS_WINDOWS and any(c in request.scope["path"] for c in "\\:"):
        return JSONResponse({"detail": "bad path"}, status_code=400)
    if safety.IS_WINDOWS and any(winplat.is_reserved_name(c) for c in request.scope["path"].split("/") if c):
        return JSONResponse({"detail": "bad path"}, status_code=400)  # /aux, /COM3: looking those up opens the device
    # The dev UI forwards requests through Vite on the same host, on port 5760. Not in the packaged program.
    origin = request.headers.get("origin")
    if origin is not None:
        host = request.headers.get("host", "")
        allowed = {f"http://{host}"} | (set() if _key else {f"http://{host.partition(':')[0]}:5760"})
        if origin not in allowed:
            return JSONResponse({"detail": "untrusted browser origin"}, status_code=403)
    # a picture or a frame on some web page can address DFC too, without an Origin: it sees no answer, but would start the work
    if request.scope["path"].startswith("/api/") and request.headers.get("sec-fetch-site", "none") not in ("same-origin", "none"):
        return JSONResponse({"detail": "untrusted browser origin"}, status_code=403)
    if not _key and not peer.may_use(request.client, request.scope.get("server")):
        return JSONResponse({"detail": "DFC를 켠 계정에서만 쓸 수 있습니다 / only the account that started DFC may use it"}, status_code=403)
    if _key:
        name, key = _key
        given = request.query_params.get("key", "")
        if request.scope["path"] == "/" and given:  # the address the program opens: swap the key for a cookie
            if not hmac.compare_digest(given.encode(), key.encode()):
                return PlainTextResponse("이 주소는 더 이상 쓸 수 없습니다. HackNyang DFC를 다시 여세요. / This address has expired.", 403)
            r = RedirectResponse("/", status_code=303)
            r.set_cookie(name, key, httponly=True, samesite="strict", path="/")
            return r
        if request.scope["path"].startswith("/api/") and request.scope["path"] != "/api/system/shutdown" \
                and not hmac.compare_digest(request.cookies.get(name, "").encode(), key.encode()):
            return JSONResponse({"detail": "HackNyang DFC 창에서 여세요 / open this from the HackNyang DFC window"}, status_code=401)
    return await call_next(request)


app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", config.HOST])


@app.exception_handler(safety.SafetyError)
async def _safety(_, e):
    return JSONResponse({"detail": str(e), "safety": True}, status_code=403)


def _ev(eid):
    try:
        return services.evidence(eid)
    except KeyError:
        raise HTTPException(404, "evidence not found")


def _img(e):
    try:
        return disk.open_image(services.as_registered(e)["path"])
    except disk.UNREADABLE as x:
        raise HTTPException(422, f"이미지를 열 수 없음: {x}")


# ---------------- system ----------------
@app.get("/api/system")
def system():
    return {"version": config.VERSION, "edition": config.EDITION, "data_dir": str(config.DATA_DIR),
            "platform": "windows" if safety.IS_WINDOWS else "linux", "disk": services.disk_free(),
            "real_devices": {"enabled": safety.REAL_DEVICES, "reason": safety.REAL_DEVICES_REASON},
            "timezone": services.pc_zone(), "mode": "read-only", "engines": engines.all_engines()}


# ---------------- cases ----------------
@app.get("/api/cases")
def cases():
    return db.q("SELECT c.*, (SELECT COUNT(*) FROM evidence e WHERE e.case_id=c.id) n_evidence FROM cases c "
                "ORDER BY c.id DESC")


@app.post("/api/cases")
def new_case(body: dict = Body(...)):
    name = body.get("name")
    if not isinstance(name, str) or not name.strip():
        raise HTTPException(400, "사건 이름이 필요합니다 / a case name is required")
    return {"id": services.create_case(name.strip(), body.get("description", ""))}


@app.get("/api/cases/{cid}/context")
def case_context(cid: int):
    """Navigation, analysis and recovery need the selected case and its evidence only."""
    c = db.one("SELECT * FROM cases WHERE id=?", (cid,))
    if not c:
        raise HTTPException(404)
    c["evidence"] = db.q("SELECT * FROM evidence WHERE case_id=?", (cid,))
    return c


@app.get("/api/cases/{cid}/workspace")
def workspace(cid: int):
    """Open on the evidence tab without pulling every result and provenance through the browser."""
    c = case_context(cid)
    c["counts"] = db.one("SELECT COUNT(*) total, COUNT(CASE WHEN status='done' THEN 1 END) done "
                         "FROM jobs WHERE case_id=?", (cid,))
    c["jobs"] = []
    wanted = {e["id"] for e in c["evidence"]}
    for row in db.conn().execute("SELECT id,params,status,message,kind FROM jobs WHERE case_id=? "
                                 "AND kind='hash_evidence' ORDER BY id DESC", (cid,)):
        j = dict(row)
        j["params"] = json.loads(j["params"] or "{}")
        eid = j["params"].get("evidence_id")
        if isinstance(eid, int) and eid in wanted:
            wanted.remove(eid)
            c["jobs"].append(jobs.with_pending(j))
            if not wanted:
                break
    c["notes"] = db.q("SELECT * FROM notes WHERE case_id=? ORDER BY ts DESC", (cid,))
    c["audit"] = db.q("SELECT * FROM audit WHERE case_id=? ORDER BY ts DESC LIMIT 200", (cid,))
    c["audit_count"] = db.one("SELECT COUNT(*) n FROM audit WHERE case_id=?", (cid,))["n"]
    return c


@app.get("/api/cases/{cid}/history")
def history(cid: int, before: int | None = None):
    kinds = {e["id"]: e["kind"] for e in db.q("SELECT id,kind FROM evidence WHERE case_id=?", (cid,))}
    page = list(jobs.case_rows(cid, evidence_kinds=kinds, before=before, limit=51))
    return {"items": page[:50], "more": len(page) > 50}


@app.get("/api/cases/{cid}")
def case_view(cid: int):
    return case(cid, compact=True)


@app.get("/api/cases/{cid}/files")
def case_files(cid: int):
    """Every file that finished jobs of this case recovered or carved, newest job first."""
    rows = db.conn().execute("SELECT id,kind,result FROM jobs WHERE case_id=? AND status='done' "
                             "AND kind IN ('carve','recover_deleted') ORDER BY id DESC", (cid,))
    return [{**f, "job": row["id"], "kind": row["kind"]} for row in rows
            for f in ((json.loads(row["result"] or "null") or {}).get("files") or [])]


def _history(c):
    kinds = {e["id"]: e["kind"] for e in c["evidence"]}
    rows = db.conn().execute("SELECT * FROM jobs WHERE case_id=? ORDER BY id DESC", (c["id"],))
    return jobs.full_rows(rows, kinds)


def case(cid: int, *, compact=False):
    c = case_context(cid)
    kinds = {e["id"]: e["kind"] for e in c["evidence"]}
    c["jobs"] = list(jobs.case_rows(cid, evidence_kinds=kinds) if compact else _history(c))
    c["notes"] = db.q("SELECT * FROM notes WHERE case_id=? ORDER BY ts DESC", (cid,))
    c["audit"] = db.q("SELECT * FROM audit WHERE case_id=? ORDER BY ts DESC LIMIT 200", (cid,))
    return c


@app.post("/api/cases/{cid}/notes")
def add_note(cid: int, body: dict = Body(...)):
    if not db.one("SELECT id FROM cases WHERE id=?", (cid,)):
        raise HTTPException(404, f"사건 {cid} 없음 / no case {cid}")
    if not isinstance(body.get("body"), str) or not body["body"].strip():
        raise HTTPException(400, "메모 내용이 필요합니다 / a note body is required")
    nid = db.ex("INSERT INTO notes(case_id, ts, kind, ref, body, tags) VALUES(?,?,?,?,?,?)",
                (cid, time.time(), body.get("kind", "note"), body.get("ref"), body["body"],
                 json.dumps(body.get("tags", []))))
    db.audit(cid, "note.add", note=nid)
    return {"id": nid}


@app.post("/api/cases/{cid}/evidence")
def add_ev(cid: int, body: dict = Body(...)):
    try:
        eid, jid = services.add_evidence(cid, body["path"], body.get("label"))
    except FileNotFoundError as x:
        raise HTTPException(404, f"파일 없음 / not found: {x}")
    except PermissionError as x:
        why = "읽기 권한이 없거나 다른 프로그램이 사용 중 / no read permission, or in use by another program" \
            if safety.IS_WINDOWS else "읽기 권한 없음 / no read permission"
        raise HTTPException(403, f"{why}: {x}")
    except ValueError as x:
        raise HTTPException(400, str(x))
    return {"id": eid, "hash_job": jid}


# ---------------- evidence / disk ----------------
@app.get("/api/evidence/{eid}")
def ev(eid: int):
    e = _ev(eid)
    e["custody"] = db.q("SELECT * FROM custody WHERE evidence_id=? ORDER BY ts", (eid,))
    return e


@app.post("/api/evidence/{eid}/verify")
def verify(eid: int):
    e = _ev(eid)
    return {"job": jobs.submit("hash_evidence", {"evidence_id": eid}, e["case_id"], reuse=True)}


@app.get("/api/evidence/{eid}/fs")
def fs(eid: int):
    e = _ev(eid)
    if e["kind"] == "pcap":
        return {"pcap": True}
    return disk.filesystems(_img(e))


@app.get("/api/evidence/{eid}/blockmap")
def blockmap(eid: int, offset: int = 0, cells: int = 1024, start: int = 0, end: int = 0):
    """Cached per evidence hash (evidence never changes; the hash is verified)."""
    e = _ev(eid)
    cells = max(16, min(cells, 8192))
    key = f"{e.get('sha256') or e['id']}-{offset}-{cells}-{start}-{end}-v2"
    cache = config.DATA_DIR / "cache" / f"blockmap-{key}.json"
    try:
        return json.loads(cache.read_text(encoding="utf-8"))
    except (OSError, ValueError):  # not there yet, or cut off by a full disk: compute it
        pass
    try:
        m = disk.block_map(_img(e), offset, cells, image_path=e["path"] if e["kind"] == "raw" else None,
                           start=start, end=end or None)
    except disk.UNREADABLE as x:
        raise HTTPException(422, f"파일시스템을 열 수 없음: {x}")
    if e.get("sha256"):
        cache.parent.mkdir(parents=True, exist_ok=True)
        cache.write_text(json.dumps(m), encoding="utf-8")
    return m


@app.get("/api/evidence/{eid}/files")
def files(eid: int, offset: int = 0, deleted: bool = False):
    try:
        return JSONResponse(disk.list_files(_img(_ev(eid)), offset, deleted))  # plain data: skip the slow re-encoding
    except disk.UNREADABLE as x:
        raise HTTPException(422, f"파일시스템을 열 수 없음: {x}")


@app.get("/api/evidence/{eid}/deleted")
def deleted(eid: int, offset: int = 0):
    try:
        return disk.deleted_with_recoverability(_img(_ev(eid)), offset)
    except disk.UNREADABLE as x:
        raise HTTPException(422, f"파일시스템을 열 수 없음: {x}")


@app.get("/api/evidence/{eid}/hex")
def hexview(eid: int, offset: int = 0, length: int = 512, template: str | None = None):
    img = _img(_ev(eid))
    size = img.get_size()
    length = max(16, min(length, 64 * 1024))
    offset = max(0, min(offset, max(0, size - 1)))
    data = img.read(offset, min(length, size - offset))
    tpl = template or templates.guess(data[:512]) if offset % 512 == 0 else template
    if tpl == "fat_dirent":
        fields = [f for i in range(0, len(data), 32) for f in templates.apply("fat_dirent", data[i:i + 32], offset + i)]
    else:
        fields = templates.apply(tpl, data, offset) if tpl in templates.T else []
    return {"offset": offset, "size": size, "hex": data.hex(), "template": tpl, "fields": fields,
            "templates": list(templates.T)}


@app.get("/api/evidence/{eid}/search_bytes")
def search_bytes(eid: int, q: str, hex: bool = False, start: int = 0, limit: int = 50):
    img = _img(_ev(eid))
    try:
        needle = bytes.fromhex(q) if hex else q.encode()
    except ValueError:
        raise HTTPException(400, "16진수가 아닙니다 / not hexadecimal")
    if not needle:
        raise HTTPException(400, "찾을 내용이 필요합니다 / nothing to search for")
    start, limit = max(0, start), max(1, min(limit, 1000))
    size, hits, off, chunk = img.get_size(), [], start, 8 << 20
    while off < size and len(hits) < limit:  # shortcut: synchronous scan; move to a job for >1 GB images
        buf = img.read(off, min(chunk + len(needle), size - off))
        i = buf.find(needle)
        while i != -1 and len(hits) < limit:
            hits.append(off + i)
            i = buf.find(needle, i + 1)
        off += chunk
    return {"hits": hits}


@app.get("/api/evidence/{eid}/content")
def content_(eid: int, offset: int, inode: int, preview: bool = False):
    """Preview a file's bytes (max 20 MiB) e.g. for the media gallery."""
    try:
        data = disk.read_file(_img(_ev(eid)), offset, inode, max_bytes=256 if preview else 20 << 20)
    except disk.Unread as exc:
        raise HTTPException(422, "파일을 끝까지 읽을 수 없습니다 / could not read the requested bytes") from exc
    return Response(data, media_type="application/octet-stream")


@app.get("/api/evidence/{eid}/triage")
def triage(eid: int):
    """Recovery decision support: what to do first, and why."""
    e = _ev(eid)
    steps, facts = [], []
    if e["kind"] == "pcap":
        return {"facts": [{"ko": "네트워크 캡처", "en": "Network capture"}], "steps": [{"do": "network", "why": {"ko": "PCAP은 네트워크 포렌식에서 분석", "en": "Analyse PCAPs in Network Forensics"}}]}
    smart = None
    if e["is_device"]:
        steps.append({"do": "image", "why": {"ko": "실제 디바이스: 분석 전에 이미지를 먼저 만들어 원본 접근을 최소화한다", "en": "Real device: image it before analysis to minimise access to the original"}})
        if not engines.detect("smartctl")["available"]:
            facts.append({"ko": "SMART 확인 불가(smartmontools 미설치) — 디스크 상태를 모르면 이미징을 먼저 하는 것이 안전", "en": "SMART unavailable (smartmontools not installed): with the disk health unknown, imaging first is safest"})
        else:
            from .engines import adapters
            smart, _ = adapters.smart(e["path"])
            bad = (smart.get("reallocated") or 0) + (smart.get("pending") or 0) + (smart.get("uncorrectable") or 0)
            if smart.get("passed") is False or bad:
                counts = f"{smart.get('reallocated')}/{smart.get('pending')}/{smart.get('uncorrectable')}"
                facts.append({"ko": f"SMART 경고: 재할당/보류/복구불가 {counts} → 스캔 금지, ddrescue 이미징 먼저",
                              "en": f"SMART warning: reallocated/pending/uncorrectable {counts} → don't scan, image with ddrescue first"})
                steps.insert(0, {"do": "imaging", "why": {"ko": "불량 섹터 징후: 읽을수록 악화될 수 있으므로 즉시 이미징", "en": "Bad-sector signs: reading can make it worse, so image now"}})
            elif smart.get("error"):
                facts.append({"ko": f"SMART 조회 실패(권한 필요할 수 있음): {str(smart['error'])[:120]}", "en": f"SMART query failed (may need permissions): {str(smart['error'])[:120]}"})
            else:
                facts.append({"ko": "SMART 정상", "en": "SMART OK"})
    facts += safety.surroundings(e["path"], e["is_device"]) + disk.not_unpacked(e["path"], e["kind"])
    info = disk.filesystems(_img(e))
    if not info["volume"]["partitions"] and not any(f["fs"] for f in info["filesystems"]):
        steps.append({"do": "partition_scan", "why": {"ko": "파티션 테이블과 파일시스템을 찾지 못함 → 손실 파티션 탐색", "en": "No partition table or file system found → search for lost partitions"}})
    for f in info["filesystems"]:
        if f["encryption"]:
            facts.append({"ko": f"오프셋 {f['offset']}: {f['encryption']} 암호화 볼륨 — 키 없이는 내용 복구 불가", "en": f"Offset {f['offset']}: {f['encryption']} encrypted volume, content unrecoverable without the key"})
        if f["fs"]:
            facts.append({"ko": f"오프셋 {f['offset']}: {f['fs']} 파일시스템", "en": f"Offset {f['offset']}: {f['fs']} file system"})
            steps.append({"do": "deleted", "offset": f["offset"], "why": {"ko": "파일시스템이 살아 있으므로 메타데이터 복구가 이름·경로·시간을 보존한다 — 먼저 시도",
                          "en": "The file system is intact, so metadata recovery keeps names, paths and times. Try it first"}})
    steps.append({"do": "carve", "why": {"ko": "메타데이터로 찾지 못한 파일은 시그니처 카빙으로 보완", "en": "Signature carving fills in files metadata can't find"}})
    facts.append({"ko": "SSD라면 TRIM으로 삭제 블록이 이미 0일 수 있음(이미지 파일은 판별 불가)", "en": "On an SSD, TRIM may already have zeroed deleted blocks (can't tell from an image file)"})
    return {"facts": facts, "steps": steps, "fs": info, "smart": smart}


@app.get("/api/evidence/{eid}/network")
def net(eid: int):
    e = _ev(eid)
    try:
        return network.analyze(e["path"])
    except RuntimeError as x:
        raise HTTPException(422, str(x))


@app.get("/api/evidence/{eid}/artifacts")
def artifacts(eid: int):
    """Latest finished artifact analysis for this evidence (Windows/Linux/browser/metadata/memory)."""
    _ev(eid)
    for r in db.q("SELECT id, params FROM jobs WHERE kind='artifacts' AND status='done' ORDER BY id DESC"):
        if json.loads(r["params"] or "{}").get("evidence_id") == eid:
            j = jobs.get(r["id"])
            return JSONResponse({"job": j["id"], "finished": j["updated"], "provenance": j.get("provenance"), **j["result"]})
    return None


# ---------------- public datasets ----------------
@app.get("/api/datasets")
def datasets_list():
    from . import datasets
    return datasets.listing()


@app.post("/api/cases/{cid}/datasets/{name}")
def dataset_import(cid: int, name: str):
    """Fetch (pinned SHA-256) if needed, then register as evidence. Runs as a job: memory samples are large."""
    from . import datasets
    if name not in datasets.DATASETS:
        raise HTTPException(404, "unknown dataset")
    return {"job": jobs.submit("import_dataset", {"name": name, "case_id": cid}, cid)}


# ---------------- jobs ----------------
@app.post("/api/jobs")
def submit(body: dict = Body(...)):
    try:
        kind, params, cid = body["kind"], body.get("params", {}), body.get("case_id")
        twin = jobs.running_twin(kind, params, cid) if kind in jobs.KINDS else None
        jid = jobs.submit(kind, params, cid, reuse=True)
        return {"id": jid, "existing": jid == twin} if twin else {"id": jid}
    except ValueError as x:
        raise HTTPException(400, str(x))


@app.get("/api/jobs/active")
def active_jobs():
    """How many jobs would be cut off by quitting now. Cheap: the window asks while it is closing."""
    return {"active": db.one("SELECT COUNT(*) n FROM jobs WHERE status IN ('queued','running')")["n"]}


@app.get("/api/jobs")
def list_jobs(limit: int = 50):
    rows = db.conn().execute("SELECT * FROM jobs ORDER BY id DESC LIMIT ?", (limit,))
    return list(jobs.full_rows(rows, None))


@app.get("/api/jobs/{jid}")
def job(jid: int):
    j = jobs.get(jid)
    if not j:
        raise HTTPException(404)
    return j


@app.post("/api/jobs/{jid}/cancel")
def cancel(jid: int):
    j = jobs.get(jid)
    if not j:
        raise HTTPException(404)
    if j["status"] not in ("queued", "running"):
        raise HTTPException(409, "이미 끝난 작업입니다. / This job has already finished.")
    if not jobs.cancel(jid):
        raise HTTPException(409, "이 작업은 중간에 멈출 수 없습니다. 끝날 때까지 기다리세요. / "
                                 "This job cannot stop part-way; wait for it to finish.")
    return {"ok": True}


@app.post("/api/jobs/{jid}/resume")
def resume(jid: int):
    if not jobs.get(jid):
        raise HTTPException(404)
    rid = jobs.resume(jid)
    if rid != jid:
        raise HTTPException(409, f"같은 작업 #{rid}이 이미 실행 중입니다. / The same job #{rid} is already running.")
    return {"id": rid}


@app.get("/api/files")
def serve_output(path: str):
    """Serve a recovery output for preview. Only case outputs: not lab answer manifests, caches or the database."""
    root = config.DATA_DIR / "cases"
    if "\0" in path:
        raise HTTPException(403)
    if safety.IS_WINDOWS:
        # Decide from the text before touching the path: merely resolving \\server\share makes Windows log on to that
        # server, and any web page can trigger this GET.
        path = os.path.normpath(winplat.strip_extended(path))
        if winplat.device_path(path) or winplat.stream_path(path) or root not in Path(path).parents:
            raise HTTPException(403)
        path = winplat.extended(path)
    p = Path(path).resolve()
    if root not in Path(winplat.strip_extended(str(p))).parents or not p.is_file():
        raise HTTPException(403)
    return FileResponse(p, headers={
        "Content-Security-Policy": "sandbox; default-src 'none'",
        "X-Content-Type-Options": "nosniff",
        "Cache-Control": "no-store",
    })


# ---------------- timeline / search ----------------
@jobs.kind("timeline", cancellable=True)
def _timeline(params, ctx):
    e = services.as_registered(services.evidence(params["evidence_id"]))
    rows, assumed, limits, unread = [], [], [], []
    if e["kind"] == "pcap":
        r = network.analyze(e["path"])
        limits += r["limits"]
        for d in r["dns"]:
            rows.append((float(d["frame.time_epoch"]), "network", "dns.query", f"{d['ip.src']} → {d['dns.qry.name']}"))
        for h in r["http"]:
            rows.append((float(h["frame.time_epoch"]), "network", "http.request",
                         f"{h['ip.src']} {h['http.request.method']} {h['http.host']}{h['http.request.uri']}"))
    else:
        img = disk.open_image(e["path"])
        for f in disk.filesystems(img)["filesystems"]:
            if not f["fs"]:
                continue
            if "FAT" in f["fs"]:
                assumed.append(services.fat_time_note(f"{e['label']} · {f['fs']}"))
            try:
                found = disk.list_files(img, f["offset"], limits=limits)
            except disk.UNREADABLE as x:  # this file system cannot be listed; the others can
                unread.append(f"{f['fs']} @ {f['offset']}: {x}"[:300])
                continue
            for x in found:
                for k, label in (("mtime", "M"), ("atime", "A"), ("ctime", "C"), ("crtime", "B")):
                    if x.get(k):
                        rows.append((x[k], "fs", f"file.{label}", f"{'[삭제] ' if x['deleted'] else ''}{x['path']}"))
    if unread and not rows:
        raise OSError(unread[0])
    services.replace_events(e["case_id"], e["id"], ("fs", "network"), [(*r, None) for r in rows])
    return {"events": len(rows), "assumptions": assumed, "limits": limits + unread}, {"engine": "DFC timeline (TSK/TShark)", "version": config.VERSION,
                           "command": "fs MACB + network metadata", "input_sha256": e["sha256"]}


@app.get("/api/cases/{cid}/timeline")
def timeline(cid: int, q: str = "", start: float = -62135596800, end: float = 1e11, limit: int = 5000):
    return JSONResponse(events(cid, q, start, end, limit))


def like(q):
    """LIKE pattern for text that contains `q`; % and _ in it are ordinary characters."""
    return "%" + re.sub(r"([\\%_])", r"\\\1", q) + "%"


def events(cid, q="", start=-62135596800, end=1e11, limit=5000):
    return [dict(row) for row in _events(cid, q, start, end, limit)]


def _events(cid, q="", start=-62135596800, end=1e11, limit=5000):
    return db.conn().execute("SELECT ev.*, e.label evidence_label FROM events ev LEFT JOIN evidence e ON e.id=ev.evidence_id "
                "WHERE ev.case_id=? AND ev.ts BETWEEN ? AND ? AND ev.description LIKE ? ESCAPE '\\' ORDER BY ev.ts LIMIT ?",
                (cid, start, end, like(q), limit))


@app.get("/api/cases/{cid}/search")
def search(cid: int, q: str):
    """Case-wide search: file names in every evidence FS, events, notes, and hashes."""
    hits = []
    ql = q.lower()
    for e in db.q("SELECT * FROM evidence WHERE case_id=?", (cid,)):
        if ql in (e["sha256"] or "") or ql in (e["md5"] or ""):
            hits.append({"kind": "evidence", "evidence_id": e["id"], "text": e["label"]})
        if e["kind"] in ("raw", "e01", "device"):
            limits = []
            try:
                img = disk.open_image(services.as_registered(e)["path"])
                for f in disk.filesystems(img)["filesystems"]:
                    if f["fs"]:
                        hits += [{"kind": "file", "evidence_id": e["id"], "offset": f["offset"], "inode": x["inode"],
                                  "text": x["path"], "deleted": x["deleted"]}
                                 for x in disk.list_files(img, f["offset"], limits=limits) if ql in x["path"].lower()]
            except Exception as x:  # moved, unplugged or damaged evidence: said in the result, the rest is searched
                hits.append({"kind": "error", "evidence_id": e["id"],
                             "text": f"{e['label']}: 증거를 끝까지 읽지 못해 결과가 빠졌을 수 있습니다 / could not be read to "
                                     f"the end, matches may be missing ({str(x)[:200]})"})
            hits += [{"kind": "error", "evidence_id": e["id"], "text": f"{e['label']}: {x}"} for x in limits]
    found = db.q("SELECT * FROM events WHERE case_id=? AND description LIKE ? ESCAPE '\\' LIMIT 201", (cid, like(q)))
    hits += [{"kind": "event", "text": r["description"], "ts": r["ts"]} for r in found[:200]]
    if len(found) > 200:
        hits.append({"kind": "error", "text": "타임라인에는 일치하는 항목이 더 있습니다. 여기에는 200개까지만 보입니다 / the timeline has more "
                                              "matches; only 200 are listed here"})
    hits += [{"kind": "note", "text": r["body"]}
             for r in db.q("SELECT * FROM notes WHERE case_id=? AND body LIKE ? ESCAPE '\\'", (cid, like(q)))]
    return hits


# ---------------- reports ----------------
@app.get("/api/cases/{cid}/report.html", response_class=HTMLResponse)
def report(cid: int):
    c = case_context(cid)
    c["notes"] = db.q("SELECT body FROM notes WHERE case_id=? ORDER BY ts DESC", (cid,))
    esc = html.escape

    def integrity(e):  # three honest states: matched, differs, could not be checked
        return {1: "OK", 0: "불일치 / MISMATCH"}.get(e["verify_ok"], "확인 못 함 / not verified")

    def prov(p):
        return esc(json.dumps(p, ensure_ascii=False)) if p else "-"
    ev_rows = "".join(f"<tr><td>{e['id']}</td><td>{esc(e['label'])}</td><td>{e['kind']}</td><td>{e['size']}</td>"
                      f"<td class=m>{esc(e['sha256'] or '-')}</td><td>{integrity(e)}</td></tr>"
                      for e in c["evidence"])
    def state(j):
        return esc(j["status"]) + (f"<br><b>빠진 항목 {j['gaps']} / {j['gaps']} not covered</b>" if j["gaps"] else "")
    rows, issues, times = io.StringIO(), [], {}
    for j in jobs.case_rows(cid, report=True):
        rows.write(f"<tr><td>{j['id']}</td><td>{esc(j['kind'])}</td><td>{state(j)}</td>"
                   f"<td class=m>{prov(j['provenance'])}</td></tr>")
        issues.extend(f"#{j['id']} {esc(j['kind'])}: {esc(str(g))}" for g in j["issues"])
        for a in j["assumptions"]:
            times[f"{esc(a['ko'])}<br><small>{esc(a['en'])}</small>"] = None
    job_rows = rows.getvalue()

    def section(title, items):  # only when there is something to say
        return f"<h3>{title}</h3><ul>{''.join(f'<li>{x}</li>' for x in items)}</ul>" if items else ""
    missing = section("읽지 못했거나 상한 때문에 빠진 항목 / Not read, or left out by a limit",
                      issues)
    assumed = section("시각에 관한 가정 / Assumptions about times", times)
    notes = "".join(f"<li>{esc(n['body'])}</li>" for n in c["notes"])
    sim = "<p class=sim>교육용 시뮬레이션 데이터 사건 / TRAINING CASE (simulated data)</p>" if c["kind"] == "training" else ""
    return f"""<!doctype html><html lang=ko><meta charset=utf-8><title>DFC Report — {esc(c['name'])}</title>
<style>body{{font:14px system-ui;max-width:1000px;margin:2em auto;color:#111}}table{{border-collapse:collapse;width:100%}}
td,th{{border:1px solid #ccc;padding:4px;vertical-align:top}}.m{{font-family:monospace;font-size:11px;word-break:break-all}}
.sim{{background:#fff3cd;padding:6px}}</style>
<h1>사건 보고서 / Case Report: {esc(c['name'])}</h1>{sim}
<p>생성: {time.strftime('%Y-%m-%d %H:%M:%S')} ({services.pc_zone()}) · HackNyang DFC {config.VERSION}</p>
<h2>1. 증거 / Evidence</h2><table><tr><th>#</th><th>Label</th><th>Kind</th><th>Bytes</th><th>SHA-256</th><th>무결성</th></tr>{ev_rows}</table>
<h2>2. 분석 작업과 출처 / Jobs & provenance</h2><table><tr><th>#</th><th>Kind</th><th>Status</th><th>Provenance</th></tr>{job_rows}</table>
{missing}{assumed}
<h2>3. 분석가 메모 / Findings</h2><ul>{notes or '<li>-</li>'}</ul>
<p><small>PDF: 브라우저 인쇄 → PDF로 저장.</small></p></html>"""


@app.get("/api/cases/{cid}/export.json")
def export_json(cid: int):
    # Serialize one record at a time from a single WAL snapshot. Never export the screen's 200-row audit window.
    out = io.BytesIO()

    def encode(value):
        return json.dumps(value, ensure_ascii=False, separators=(",", ":"), default=str).encode()

    def records(key, rows):
        out.write(b',' + encode(key) + b':[')
        for i, row in enumerate(rows):
            if i:
                out.write(b',')
            out.write(encode(dict(row)))
        out.write(b']')

    conn = db.conn()
    conn.execute("SAVEPOINT case_export")
    try:
        c = case_context(cid)
        out.write(encode(c)[:-1])
        records("jobs", _history(c))
        records("notes", conn.execute("SELECT * FROM notes WHERE case_id=? ORDER BY ts DESC", (cid,)))
        records("audit", conn.execute("SELECT * FROM audit WHERE case_id=? ORDER BY ts DESC", (cid,)))
        records("timeline", _events(cid, limit=-1))
        out.write(b'}')
    finally:
        conn.execute("RELEASE case_export")
    return Response(out.getvalue(), media_type="application/json",
                    headers={"Content-Disposition": f"attachment; filename=dfc-case-{cid}.json"})


def utc_text(ts):
    """Like gmtime, but also for times before 1970 (a forged file date), which Windows' gmtime refuses."""
    return (datetime.datetime(1970, 1, 1) + datetime.timedelta(seconds=int(ts))).isoformat() + "Z"


def as_text(s):
    """A cell that a spreadsheet program shows and does not run: a file name or a web address of the evidence can start like a formula."""
    return "'" + s if s and s.lstrip()[:1] in ("=", "+", "-", "@") or s and s[0] in "\t\r\n" else s


@app.get("/api/cases/{cid}/timeline.csv")
def export_csv(cid: int):
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["ts_utc", "source", "type", "description", "evidence"])
    for r in _events(cid, limit=-1):
        w.writerow([utc_text(r["ts"]), r["source"], r["type"], as_text(r["description"]), as_text(r["evidence_label"])])
    # an attachment: shown in place, the text would replace the whole screen of DFC
    return Response(buf.getvalue(), media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": f"attachment; filename=dfc-case-{cid}-timeline.csv"})


# ---------------- education ----------------
@app.get("/api/edu/content")
def edu_content(kind: str | None = None):
    items = edu.by_kind(kind) if kind else list(edu.content().values())
    return [edu.public(it) for it in items]


@app.get("/api/edu/item/{item_id}")
def edu_item(item_id: str):
    if item_id not in edu.content():
        raise HTTPException(404)
    return {**edu.public(edu.content()[item_id]), "related": edu.related(item_id)}


@app.post("/api/edu/practice/{tid}/start")
def practice_start(tid: str):
    t = edu.content()[tid]
    about = json.dumps({"practice": tid, "briefing": t["background"]}, ensure_ascii=False)  # the screen finds the case by this id, not by its name
    cid = services.create_case(f"[실습] {t['title']['ko']}", about, kind="training")
    eid, _ = services.add_evidence(cid, services.lab_image(t["lab"]), label=t["lab"])
    return {"case_id": cid, "evidence_id": eid}


@app.post("/api/edu/practice/{tid}/grade")
def practice_grade(tid: str, body: dict = Body(...)):
    try:
        return edu.grade_practice(tid, body)
    except ValueError as x:
        raise HTTPException(400, str(x))


@app.post("/api/edu/practice/{tid}/explain")
def practice_explain(tid: str, body: dict = Body(...)):
    """Grade a learner's own explanation; also keep it in the practice case's notes as their finding."""
    if tid not in edu.content() or "explain" not in edu.content()[tid]:
        raise HTTPException(404)
    text = str(body.get("text", ""))[:5000]
    if body.get("case_id"):
        add_note(int(body["case_id"]), {"body": text, "kind": "explanation", "ref": tid})
    return edu.grade_explain(tid, text)


@app.post("/api/edu/scenario/{sid}/start")
def scenario_start(sid: str):
    cid, evs = services.start_scenario(sid)
    return {"case_id": cid, "evidence": evs}


@app.post("/api/edu/scenario/{sid}/grade")
def scenario_grade(sid: str, body: dict = Body(...)):
    text = str(body.get("followup") or "").strip()[:5000]
    if text and body.get("case_id") and not db.one("SELECT id FROM notes WHERE case_id=? AND ref=? AND body=?", (int(body["case_id"]), sid, text)):
        # not graded: kept once in the training case as the learner's own note
        add_note(int(body["case_id"]), {"body": text, "kind": "explanation", "ref": sid})
    return edu.grade_investigation(sid, body["answers"])


@app.get("/api/edu/assessment")
def assessment_items():
    return [{k: v for k, v in q.items() if k not in ("answer", "rubric", "explain")} for q in edu.by_kind("assessment")]


@app.post("/api/edu/assessment/grade")
def assessment_grade(body: dict = Body(...)):
    return edu.grade_assessment(body["answers"])


@app.get("/api/edu/progress")
def progress():
    return edu.progress_summary()


def _course(call, *args):
    """A call of the academy. What goes wrong in there is said there and stops nothing else."""
    try:
        return call(*args)
    except academy.Unknown:
        raise HTTPException(404, "그런 단원이 없습니다 / no such unit")
    except academy.Refused as x:
        raise HTTPException(409, str(x))
    except sqlite3.Error as x:
        raise HTTPException(503, f"저장하지 못했습니다. 통과로 적지 않았습니다. 다시 눌러 주세요 / could not be saved and does not count, press again ({x})")
    except (OSError, ValueError, TypeError, AttributeError, LookupError, yaml.YAMLError) as x:
        raise HTTPException(503, f"과정을 읽지 못했습니다. 다른 기능은 그대로 쓸 수 있습니다 / the course could not be read, everything else works ({type(x).__name__})")


@app.get("/api/academy")
def academy_summary():
    return _course(academy.summary)


@app.get("/api/academy/map")
def academy_map():
    return _course(academy.overview)


@app.get("/api/academy/together")
def academy_together(unit: str | None = None):
    return _course(academy.together, unit)


@app.post("/api/academy/seen")
def academy_seen(body: dict = Body(...)):
    return _course(academy.seen, str(body.get("stage")))


# A reload may read the preceding WAL snapshot before a pagehide POST commits.
# Keep only bounded, opaque acknowledgements. No learner text or durable changes.
_saved = deque(maxlen=256)
_saved_lock = threading.Lock()


def _ack(result, receipt):
    if receipt and re.fullmatch(r"[0-9a-f]{32}", receipt):
        with _saved_lock:
            _saved.append(receipt)
    return result


@app.get("/api/academy/saved/{receipt}")
async def academy_saved(receipt: str):
    if not re.fullmatch(r"[0-9a-f]{32}", receipt):
        raise HTTPException(400, "Invalid receipt")
    deadline = time.monotonic() + 5
    while True:
        with _saved_lock:
            if receipt in _saved:
                return True
        if time.monotonic() >= deadline:
            return False
        await asyncio.sleep(0.05)  # leave worker threads available for the writers


@app.get("/api/academy/report")
def academy_report():
    return _course(academy.report)


@app.post("/api/academy/report")
def academy_report_save(body: dict = Body(...), receipt: str = ""):
    return _ack(_course(academy.save_report, body, body.get("send") is True), receipt)


@app.post("/api/academy/report/review")
def academy_report_review(body: dict = Body(...)):
    return _course(academy.review, body.get("on") is True)


@app.get("/api/academy/units/{uid}")
def academy_unit(uid: str):
    return _course(academy.view, uid)


@app.get("/api/academy/units/{uid}/question")
def academy_question(uid: str, check: str, variant: str):
    return _course(academy.question, uid, check, variant)


@app.post("/api/academy/units/{uid}/check")
def academy_check(uid: str, body: dict = Body(...)):
    return _course(academy.submit, uid, str(body.get("check")), str(body.get("variant")), body.get("answer"))


@app.post("/api/academy/units/{uid}/reveal")
def academy_reveal(uid: str, body: dict = Body(...)):
    return _course(academy.reveal, uid, str(body.get("check")), str(body.get("variant")))


@app.post("/api/academy/units/{uid}/place")
def academy_place(uid: str, body: dict = Body(...), receipt: str = ""):
    return _ack(_course(academy.save_place, uid, body), receipt)


@app.post("/api/academy/units/{uid}/lab")
def academy_lab(uid: str):
    return _course(academy.start_lab, uid)


@app.get("/api/labs")
def labs():
    from . import labfactory
    return [{"id": r["id"], "title": r.get("title"), "seed": r["seed"]} for r in labfactory.list_recipes()]


@app.post("/api/labs/custom")
def custom_lab(body: dict = Body(...)):
    """Visual Lab -> real image: replay the learner's simulated operations through the Lab Image Factory."""
    import hashlib as _h
    from . import labfactory
    ops = body.get("ops", [])
    if not ops or len(ops) > 200:
        raise HTTPException(400, "1–200 operations required")
    clean = []
    for o in ops:  # untrusted input: whitelist fields and bound sizes
        if o.get("op") == "add":
            clean.append({"op": "add", "path": str(o["path"])[:12], "gen": "named",
                          "size": max(1, min(int(o.get("size", 1024)), 64 * 1024)),
                          "fragment_gap": max(0, min(int(o.get("fragment_gap", 0)), 8))})
        elif o.get("op") == "delete":
            clean.append({"op": "delete", "path": str(o["path"])[:12], "trim": bool(o.get("trim"))})
        else:
            raise HTTPException(400, f"unsupported op {o.get('op')}")
    rid = "custom-" + _h.sha256(json.dumps(clean).encode()).hexdigest()[:12]
    try:
        path, m = labfactory.build({"id": rid, "seed": 42, "ops": clean})
    except (AssertionError, KeyError, ValueError) as x:
        raise HTTPException(400, f"invalid operations: {x}")
    cid = services.create_case("[Visual Lab] 내보낸 시뮬레이션", "Visual Lab에서 만든 상태를 실제 FAT16 이미지로 재현", kind="training")
    eid, _ = services.add_evidence(cid, path, label=rid)
    return {"case_id": cid, "evidence_id": eid, "image_sha256": m["image_sha256"]}


# ---------------- static UI ----------------
_dist = config.ROOT / "frontend" / "dist"
if _dist.exists():
    app.mount("/assets", StaticFiles(directory=_dist / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str):
        if safety.IS_WINDOWS and path.startswith("/"):  # ///server/share
            path = ""
        f = (_dist / path).resolve()
        if path and _dist in f.parents and f.is_file():
            immutable = path.startswith("assets/")  # content-hashed names
            return FileResponse(f, headers={"Cache-Control": "public, max-age=31536000, immutable" if immutable else "no-cache"})
        return FileResponse(_dist / "index.html", headers={"Cache-Control": "no-cache"})  # always pick up new bundles
