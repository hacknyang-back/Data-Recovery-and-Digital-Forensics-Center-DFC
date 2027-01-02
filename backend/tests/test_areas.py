"""Areas that used to be only "implemented" (docs/PROJECT_STATUS.md), checked against something DFC did not compute itself:
the lab manifest, The Sleuth Kit's fls, TShark, or a second process reading the same data folder."""
import csv
import hashlib
import html
import io
import json
import os
import re
import subprocess
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from dfc import api, config, db, edu, engines, jobs, services
from dfc.engines import adapters

c = TestClient(api.app, base_url="http://127.0.0.1", raise_server_exceptions=False)
needs = lambda *names: pytest.mark.skipif(not all(engines.which(n) for n in names), reason=f"needs {', '.join(names)}")


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def new_case(name="areas"):
    return c.post("/api/cases", json={"name": name}).json()["id"]


def add(cid, path):
    r = c.post(f"/api/cases/{cid}/evidence", json={"path": str(path)}).json()
    jobs.wait(r["hash_job"])
    return r["id"]


def run(kind, cid, **params):
    j = jobs.wait(c.post("/api/jobs", json={"kind": kind, "case_id": cid, "params": params}).json()["id"])
    assert j["status"] == "done", j
    return j


def lab(cid, name):
    """(evidence id, file system offset, manifest, image) of a lab image in this case."""
    img, m = services.lab_image(name), services.lab_manifest(name)
    eid = add(cid, img)
    off = next((f["offset"] for f in c.get(f"/api/evidence/{eid}/fs").json()["filesystems"] if f["fs"]), None)
    return eid, off, m, img


# ---------------- 13 Timeline ----------------
@needs("fls")
@pytest.mark.parametrize("name", ["lab-ntfs-basic", "lab-ext4-basic", "lab-fat32-lfn", "lab-linux-server", "lab-windows-user"])
def test_timeline_has_every_time_that_fls_finds(name):
    cid = new_case()
    eid, off, _, img = lab(cid, name)
    run("timeline", cid, evidence_id=eid)
    ours = Counter()
    for e in c.get(f"/api/cases/{cid}/timeline?limit=1000000").json():
        assert e["evidence_id"] == eid and e["source"] == "fs"
        ours[(e["description"].removeprefix("[삭제] "), e["type"][-1], int(e["ts"]))] += 1
    r = engines.run_on(img, [engines.which("fls"), "-r", "-p", "-m", "/", "-o", str(off // 512), str(img)])
    assert r.returncode == 0, r.stderr
    theirs = set()
    for ln in r.stdout.splitlines():
        f = ln.split("|")  # MD5|name|inode|mode|UID|GID|size|atime|mtime|ctime|crtime
        path, times = f[1], dict(zip("AMCB", map(int, f[7:11])))
        if "(deleted" in path or "($FILE_NAME)" in path or "$OrphanFiles" in path or path.endswith(("/.", "/..")):
            continue
        path = re.sub(r" -> .*$", "", path)
        if re.fullmatch(r"\d+-\d+-\d+", f[2]) and re.search(r":[^/]+$", path):  # NTFS alternate streams share the file's times
            path = path.rsplit(":", 1)[0]
        theirs |= {(path, k, t) for k, t in times.items() if t and t != 3373865674}  # fls 4.12 prints this for "no time" (0)
    missing = theirs - set(ours)
    assert theirs and not missing, sorted(missing)[:10]
    assert not [k for k, n in ours.items() if n > 1 and not k[0].startswith("/$")][:5]  # nothing twice


def test_timeline_of_a_fat_volume_is_in_the_zone_it_states():
    """FAT stores local time. DFC reads it in this PC's zone and says so; the clock on the wall must come out unchanged."""
    cid = new_case()
    eid, _, m, _ = lab(cid, "lab-fat-basic")
    j = run("timeline", cid, evidence_id=eid)
    assert j["assumptions"]
    seen = {e["description"]: e["ts"] for e in c.get(f"/api/cases/{cid}/timeline").json() if e["type"] == "file.M"}
    wall = lambda ts, zone: datetime.fromtimestamp(ts, zone).strftime("%Y-%m-%d %H:%M")
    n = 0
    for f in m["files"]:
        if not f["deleted"] and f.get("mtime"):
            assert wall(seen[f["path"]], None) == wall(f["mtime"], timezone.utc)
            n += 1
    assert n or not any(f.get("mtime") for f in m["files"])


@needs("tshark")
def test_timeline_puts_all_sources_on_one_axis_and_filters_them():
    st = c.post("/api/edu/scenario/s-insider-leak/start").json()
    cid, (usb, pcap) = st["case_id"], st["evidence"]
    for e in (usb, pcap, usb):  # again: replaced, not doubled
        run("timeline", cid, evidence_id=e)
    note = c.get(f"/api/cases/{cid}/timeline?limit=100000").json()
    assert [e["ts"] for e in note] == sorted(e["ts"] for e in note)
    assert {e["source"] for e in note} == {"fs", "network"} and {e["evidence_id"] for e in note} == {usb, pcap}
    assert len({(e["ts"], e["type"], e["description"]) for e in note}) >= len(note) - sum(e["source"] == "network" for e in note)
    path = services.evidence(pcap)["path"]
    r = engines.run([engines.which("tshark"), "-r", path, "-Y", "http.request or (dns and dns.flags.response == 0)", "-T", "fields", "-e", "frame.time_epoch"])
    frames = {round(float(x), 3) for x in r.stdout.split()}
    assert frames and frames <= {round(e["ts"], 3) for e in note if e["source"] == "network"}
    hit = c.get(f"/api/cases/{cid}/timeline?q=exfil").json()
    assert hit and all("exfil" in e["description"] for e in hit)
    a, b = note[2]["ts"], note[-3]["ts"]
    assert c.get(f"/api/cases/{cid}/timeline", params={"start": a, "end": b, "limit": 100000}).json() == [e for e in note if a <= e["ts"] <= b]


# ---------------- 05 Media Recovery ----------------
@pytest.mark.parametrize("name", ["lab-fat-basic", "lab-ntfs-basic"])
def test_recovered_pictures_open_and_are_the_originals(name):
    """What the gallery shows: every picture among the results, served by DFC, decodable and byte for byte the original."""
    from PIL import Image
    cid = new_case()
    eid, off, m, _ = lab(cid, name)
    run("recover_deleted", cid, evidence_id=eid, offset=off)
    run("carve", cid, evidence_id=eid)
    want = {f["sha256"] for f in m["files"] if f["deleted"] and f["expected"] == "recoverable" and f["path"].lower().endswith((".jpg", ".png"))}
    got = {}
    for f in c.get(f"/api/cases/{cid}/files").json():
        if f["out"].lower().endswith((".jpg", ".jpeg", ".png")):
            r = c.get("/api/files", params={"path": f["out"]})
            assert r.status_code == 200 and r.headers["content-type"] in ("image/jpeg", "image/png")
            assert hashlib.sha256(r.content).hexdigest() == f["sha256"] == sha(f["out"])
            if f["valid"]["ok"]:
                Image.open(io.BytesIO(r.content)).load()
            got.setdefault(f["kind"], set()).add(f["sha256"])
    assert want and want <= got["recover_deleted"] and want & got["carve"]


# ---------------- 15 Reports & Export ----------------
def test_report_json_and_csv_say_what_is_in_the_case(tmp_path):
    cid = new_case("보고서 <시험> & Co")
    eid, off, m, img = lab(cid, "lab-ntfs-basic")
    changed = tmp_path / "changed.dd"
    changed.write_bytes(b"\1" * 5000)
    bad = add(cid, changed)
    run("timeline", cid, evidence_id=eid)
    run("recover_deleted", cid, evidence_id=eid, offset=off)
    note = 'HOLIDAY.JPG <script>alert("x")</script> 은 복구됨, 근거 #1'
    assert c.post(f"/api/cases/{cid}/notes", json={"body": note}).status_code == 200
    changed.write_bytes(b"\2" * 5000)
    assert jobs.wait(c.post(f"/api/evidence/{bad}/verify").json()["job"])["result"]["verify"] is False

    page = c.get(f"/api/cases/{cid}/report.html").text
    text = html.unescape(re.sub(r"<[^>]+>", "\n", page))
    assert "<script>" not in page and note.replace('<script>alert("x")</script>', "") != note and "HOLIDAY.JPG" in text
    assert html.escape(note) in page and "보고서 <시험> & Co" in text and "TRAINING" not in text and config.VERSION in text
    rows = re.findall(r"<tr><td>(\d+)</td><td>(.*?)</td><td>(\w+)</td><td>(\d+)</td><td class=m>(\w+)</td><td>(.*?)</td></tr>", page)
    assert {int(r[0]): (r[4], int(r[3]), "MISMATCH" in r[5]) for r in rows} == {
        eid: (sha(img), img.stat().st_size, False), bad: (hashlib.sha256(b"\1" * 5000).hexdigest(), 5000, True)}
    case = c.get(f"/api/cases/{cid}").json()
    assert len(case["jobs"]) == 5
    for j in case["jobs"]:
        assert f"<td>{j['id']}</td><td>{j['kind']}</td>" in page
        assert html.escape(json.dumps(j["provenance"], ensure_ascii=False)) in page

    r = c.get(f"/api/cases/{cid}/export.json")
    data = json.loads(r.content)
    assert f"dfc-case-{cid}.json" in r.headers["content-disposition"]
    assert [e["sha256"] for e in data["evidence"]] == [e["sha256"] for e in case["evidence"]] and data["notes"][0]["body"] == note
    sheet = c.get(f"/api/cases/{cid}/timeline.csv")
    assert "attachment" in sheet.headers["content-disposition"]
    line = list(csv.DictReader(io.StringIO(sheet.text)))
    events = c.get(f"/api/cases/{cid}/timeline?limit=1000000").json()
    assert len(line) == len(events) == len(data["timeline"]) > 10
    for a, b in zip(line, events):
        assert a["description"] == b["description"] and a["source"] == b["source"]
        assert datetime.fromisoformat(a["ts_utc"]).timestamp() == int(b["ts"])


# ---------------- 16 Case Workspace, search, audit ----------------
def test_cases_are_separate_and_survive_a_restart(tmp_path):
    a, b = new_case("첫 사건"), new_case("둘째 사건")
    files = {}
    for cid, word in ((a, b"alpha"), (b, b"bravo")):
        p = tmp_path / f"{word.decode()}.dd"
        p.write_bytes(word * 1000)
        files[cid] = add(cid, p)
        c.post(f"/api/cases/{cid}/notes", json={"body": f"note {word.decode()}", "kind": "finding", "ref": "x", "tags": ["하나"]})
    va, vb = c.get(f"/api/cases/{a}").json(), c.get(f"/api/cases/{b}").json()
    for v, mine, other in ((va, "alpha", "bravo"), (vb, "bravo", "alpha")):
        assert mine in json.dumps(v) and other not in json.dumps(v)
        assert {x["action"] for x in v["audit"]} >= {"evidence.add", "note.add"} and all(x["case_id"] == v["id"] for x in v["audit"])
    assert [h["kind"] for h in c.get(f"/api/cases/{a}/search?q=bravo").json()] == []
    kinds = {x["id"]: x["kind"] for x in c.get("/api/cases").json()}
    training = c.post("/api/edu/practice/p-deleted-basic/start").json()["case_id"]
    assert kinds[a] == kinds[b] != "training" and c.get(f"/api/cases/{training}").json()["kind"] == "training"
    # a new process on the same data folder sees the same cases
    code = ("import json; from dfc import api; from fastapi.testclient import TestClient\n"
            f"print(json.dumps(TestClient(api.app, base_url='http://127.0.0.1').get('/api/cases/{a}').json()))")
    r = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, encoding="utf-8", cwd=config.ROOT / "backend",
                       env={**os.environ, "DFC_DATA_DIR": str(config.DATA_DIR), "PYTHONIOENCODING": "utf-8"})
    assert json.loads(r.stdout.splitlines()[-1]) == c.get(f"/api/cases/{a}").json(), r.stderr[-500:]


def test_case_search_finds_files_hashes_events_and_notes():
    cid = new_case()
    eid, off, m, img = lab(cid, "lab-ntfs-basic")
    run("timeline", cid, evidence_id=eid)
    c.post(f"/api/cases/{cid}/notes", json={"body": "휴가 사진 HOLIDAY 확인, 100% 일치"})
    find = lambda q: c.get(f"/api/cases/{cid}/search", params={"q": q}).json()
    hits = find("holiday")
    assert {h["kind"] for h in hits} == {"file", "event", "note"}
    f = next(h for h in hits if h["kind"] == "file")
    assert f["deleted"] and f["offset"] == off and f["evidence_id"] == eid
    want = next(x["sha256"] for x in m["files"] if x["path"] == "/HOLIDAY.JPG")
    data = c.get(f"/api/evidence/{eid}/content?offset={off}&inode={f['inode']}").content
    assert hashlib.sha256(data).hexdigest() == want  # the hit leads to the file itself
    assert [h["evidence_id"] for h in find(sha(img)[:20].upper())] == [eid]
    assert [h["kind"] for h in find("휴가")] == ["note"] and find("no such thing") == []
    # % and _ are characters to look for, not placeholders
    assert [h["kind"] for h in find("100%")] == ["note"] and find("%") == find("100%") and find("HOL_DAY") == []
    assert c.get(f"/api/cases/{cid}/timeline", params={"q": "%"}).json() == []
    services.replace_events(cid, eid, ("test",), [(i, "test", "x", f"many {i}", None) for i in range(201)])
    hits = find("many")
    assert len(hits) == 201 and hits[-1]["kind"] == "error" and "more" in hits[-1]["text"]  # the cut is said


# ---------------- jobs and provenance ----------------
def test_every_kind_of_job_says_where_its_result_comes_from(tmp_path):
    cid = new_case()
    eid, off, _, img = lab(cid, "lab-ntfs-basic")
    params = {"hash_evidence": {}, "recover_deleted": {"offset": off}, "carve": {}, "image": {}, "partition_scan": {}, "artifacts": {},
              "timeline": {}, "build_lab": {"recipe": "lab-fat-basic"}, "import_dataset": None}
    assert set(params) == set(jobs.KINDS)  # a new kind of job has to be added here
    before = sha(img)
    for kind, p in params.items():
        if p is None:
            continue  # downloads; the hash it must have is pinned in datasets.py
        j = run(kind, cid, **({"evidence_id": eid} if kind != "build_lab" else {}), **p)
        v = j["provenance"]
        assert v["engine"] and v["version"] and v["command"], (kind, v)
        assert kind == "build_lab" or v["input_sha256"] == before, (kind, v)
        assert j["updated"] >= j["created"] > 0 and j["progress"] == 1.0, j
    for engine, name in (("ddrescue", "GNU ddrescue"), ("e01", "libewf tools"), ("photorec", "PhotoRec")):
        if engines.detect("ewf_tools" if engine == "e01" else engine)["available"]:
            j = run("carve" if engine == "photorec" else "image", cid, evidence_id=eid, engine=engine)
            assert name in j["provenance"]["engine"] and j["provenance"]["input_sha256"] == before
            assert re.search(r"\d", j["provenance"]["version"]) and engine[:3] in j["provenance"]["command"].lower().replace("ewfa", "e01")
    assert sha(img) == before


# ---------------- triage ----------------
def test_triage_says_what_to_do_first(tmp_path, monkeypatch):
    cid = new_case()
    todo = lambda eid: [s["do"] for s in c.get(f"/api/evidence/{eid}/triage").json()["steps"]]
    facts = lambda eid: " ".join(f["en"] for f in c.get(f"/api/evidence/{eid}/triage").json()["facts"])
    good, off, _, _ = lab(cid, "lab-ntfs-basic")
    steps = c.get(f"/api/evidence/{good}/triage").json()["steps"]
    assert [s["do"] for s in steps] == ["deleted", "carve"] and steps[0]["offset"] == off and "NTFS" in facts(good)
    lost, *_ = lab(cid, "lab-fat-partition")
    assert todo(lost) == ["partition_scan", "carve"]
    for name, head in (("luks.dd", b"LUKS\xba\xbe\0\2"), ("bitlocker.dd", b"\xeb\x58\x90-FVE-FS-")):
        p = tmp_path / name
        p.write_bytes(head + bytes(4 << 20))
        assert "encrypted volume" in facts(add(cid, p)), name
    # a disk that reports bad sectors is copied before anything else reads it
    db.ex("UPDATE evidence SET is_device=1 WHERE id=?", (good,))
    monkeypatch.setattr(engines, "detect", lambda n, real=engines.detect: {"available": True, "path": "x"} if n == "smartctl" else real(n))
    for answer, first in (({"passed": True, "reallocated": 0, "pending": 8, "uncorrectable": 0}, "imaging"),
                          ({"passed": False}, "imaging"), ({"passed": True}, "image"), ({"error": "Permission denied"}, "image")):
        monkeypatch.setattr(adapters, "smart", lambda d, a=answer: (a, []))
        assert todo(good)[0] == first, answer


@needs("cryptsetup", "mkfs.ext4")
def test_triage_recognises_a_real_luks_volume(tmp_path):
    p = tmp_path / "luks.img"
    with open(p, "wb") as f:
        f.truncate(32 << 20)
    subprocess.run(["cryptsetup", "-q", "luksFormat", "--type", "luks2", "--pbkdf", "pbkdf2", "--pbkdf-force-iterations", "1000", str(p), "-"],
                   input=b"secret", check=True, capture_output=True)
    cid = new_case()
    r = c.get(f"/api/evidence/{add(cid, p)}/triage").json()
    assert any("LUKS" in f["en"] for f in r["facts"])


# ---------------- engines ----------------
def test_missing_engines_are_named_and_the_rest_works(tmp_path, monkeypatch):
    cid = new_case()
    eid, off, m, _ = lab(cid, "lab-ntfs-basic")
    present = {e["id"]: e for e in c.get("/api/system").json()["engines"]}
    assert set(present) == set(engines.ENGINES)
    for e in present.values():
        assert e["license"] and e["name"] and (e["available"] and e["version"] or e["install"]), e
    getattr(engines.detect, "cache_clear", lambda: None)()
    monkeypatch.setattr(engines, "which", lambda name: None)
    try:
        for e in c.get("/api/system").json()["engines"]:
            if engines.ENGINES[e["id"]][1] == "bin":
                assert not e["available"] and e["install"], e
        for kind, p in (("image", {"engine": "ddrescue"}), ("image", {"engine": "e01"}), ("carve", {"engine": "photorec"})):
            j = jobs.wait(c.post("/api/jobs", json={"kind": kind, "case_id": cid, "params": {"evidence_id": eid, **p}}).json()["id"])
            assert j["status"] == "failed" and re.search("fetch-tools|install", j["message"]), j
        files = run("recover_deleted", cid, evidence_id=eid, offset=off)["result"]["files"]
        assert {f["sha256"] for f in files} >= {f["sha256"] for f in m["files"] if f["deleted"] and f["expected"] == "recoverable"}
        assert run("carve", cid, evidence_id=eid)["result"]["files"] and run("image", cid, evidence_id=eid)["result"]["sha256"] == m["image_sha256"]
        assert run("partition_scan", cid, evidence_id=eid)["result"]["candidates"]
        assert c.get(f"/api/evidence/{eid}/blockmap?offset={off}&cells=99").status_code == 200
    finally:
        monkeypatch.undo()
        getattr(engines.detect, "cache_clear", lambda: None)()


# ---------------- education ----------------
def test_learning_path_has_an_order_and_every_concept_is_complete():
    concepts = {x["id"]: x for x in edu.by_kind("concepts")}
    done = set()
    while todo := [i for i in concepts if i not in done]:  # every lesson can be reached with the ones before it
        ready = [i for i in todo if set(concepts[i].get("prereq", [])) <= done]
        assert ready, f"circle or unknown prerequisite: {todo}"
        done |= set(ready)
    linked = {i for x in edu.content().values() for i in x["links"]}
    for i, x in concepts.items():
        assert x["title"]["ko"] and x["title"]["en"] and (x["links"] or x["backlinks"]), i
        assert c.get(f"/api/edu/item/{i}").status_code == 200
    assert linked


@pytest.mark.parametrize("wizard", ["e-undelete-photos", "e-dead-usb", "e-safe-image"])
def test_the_easy_wizards_end_with_the_original_files(wizard):
    """The same calls the wizard makes (frontend/src/pages/Edu.tsx), graded against the lab manifest."""
    w = edu.content()[wizard]
    practice = re.search(r"PRACTICE[^{]*\{([^}]*)\}", (config.ROOT / "frontend/src/pages/Edu.tsx").read_text(encoding="utf-8")).group(1)
    st = c.post(f"/api/edu/practice/{dict(re.findall(r'(\w+): \"([\w-]+)\"', practice))[w['scan']]}/start").json()
    cid, eid = st["case_id"], st["evidence_id"]
    e = c.get(f"/api/evidence/{eid}").json()
    m = json.loads(Path(e["path"]).with_suffix(".manifest.json").read_text(encoding="utf-8"))
    before = sha(e["path"])
    if "image" in w["steps"]:
        r = run("image", cid, evidence_id=eid, simulate_lab=True)["result"]
        bad = sum(b["count"] for b in m.get("bad_sectors") or [])
        assert r["bad_bytes"] == bad * 512 and r["rescued"] == e["size"] - bad * 512
        a, b = Path(e["path"]).read_bytes(), Path(r["dest"]).read_bytes()
        holes = {s for x in m.get("bad_sectors") or [] for s in range(x["lba"], x["lba"] + x["count"])}
        assert len(a) == len(b) and {i // 512 for i in range(0, len(a), 512) if a[i:i + 512] != b[i:i + 512]} <= holes
        if "scan" in w["steps"]:
            eid = add(cid, r["dest"])
    want = {f["sha256"] for f in m["files"] if f["deleted"] and f["expected"] == "recoverable"}
    if w["scan"] == "partition":
        cand = run("partition_scan", cid, evidence_id=eid)["result"]["candidates"]
        assert cand[0]["start_lba"] == m["partition_damage"]["true_start_lba"] and cand[0]["opens"]
        inodes = c.get(f"/api/evidence/{eid}/files?offset={cand[0]['offset']}").json()
        inodes = [x["inode"] for x in (inodes["files"] if isinstance(inodes, dict) else inodes) if x["type"] == "file" or not x.get("type")]
        got = run("recover_deleted", cid, evidence_id=eid, offset=cand[0]["offset"], inodes=inodes)["result"]["files"]
        assert {f["sha256"] for f in m["files"] if not f["deleted"]} <= {f["sha256"] for f in got}
    elif w["scan"] == "deleted":
        off = next(f["offset"] for f in c.get(f"/api/evidence/{eid}/fs").json()["filesystems"] if f["fs"])
        rows = [d for d in c.get(f"/api/evidence/{eid}/deleted?offset={off}").json() if d["name"].lower().endswith(tuple(w["types"]))]
        got = run("recover_deleted", cid, evidence_id=eid, offset=off, inodes=[d["inode"] for d in rows if d["grade"] == "A"])["result"]["files"]
        pictures = {f["sha256"] for f in m["files"] if f["sha256"] in want and f["path"].lower().endswith(tuple(w["types"]))}
        assert pictures and pictures <= {f["sha256"] for f in got}
    jobs.wait(c.post(f"/api/evidence/{st['evidence_id']}/verify").json()["job"])  # the hash of a new evidence comes from a job of its own
    assert sha(e["path"]) == before == c.get(f"/api/evidence/{st['evidence_id']}").json()["sha256"]


@needs("tshark")
def test_the_investigation_can_be_solved_from_the_evidence_alone():
    """The answers are chosen by what the screens show, not taken from the content file. Until 0.6.0 this test put in what no screen shows:
    the lost first letter of the name, and a deletion after an upload."""
    st = c.post("/api/edu/scenario/s-insider-leak/start").json()
    usb, pcap = st["evidence"]
    shown = next(s for s in c.get("/api/edu/content?kind=scenarios").json() if s["id"] == "s-insider-leak")
    off = next(f["offset"] for f in c.get(f"/api/evidence/{usb}/fs").json()["filesystems"] if f["fs"])
    gone = [d for d in c.get(f"/api/evidence/{usb}/deleted?offset={off}").json() if d["name"].upper().endswith(".PDF")]
    out = next(h for h in c.get(f"/api/evidence/{pcap}/network").json()["http"] if h["ip.dst"].startswith("203."))
    assert len(gone) == 1 and gone[0]["name"] == "_ESIGN.PDF" and not any("delet" in k and "time" in k for k in gone[0])

    def option(qid, *words):
        hit = [o["id"] for q in shown["questions"] if q["id"] == qid for o in q["options"] if all(w in o["ko"] for w in words)]
        assert len(hit) == 1, (qid, hit)
        return hit[0]
    asked, answered = [f for f in shown["excerpt"] if "203." in f["src"] + f["dst"]]
    assert (asked["http"], asked["body"], answered["http"]) == ("request", 0, "response") and answered["body"] > 0  # nothing was sent out, something came in
    found = {"q1": (option("q1", gone[0]["name"][1:], "남아 있지 않다"), ["ev-usb"]), "q2": (out["http.host"], ["ev-pcap"]),
             "q3": (option("q3", f"{out['http.request.method']} {out['http.request.uri']}"), ["ev-pcap"]), "q4": (option("q4", "알 수 없다"), ["ev-usb", "ev-pcap"])}
    grade = lambda a: c.post("/api/edu/scenario/s-insider-leak/grade", json={"answers": a}).json()
    full = grade({k: {"answer": v, "evidence": e} for k, (v, e) in found.items()})
    assert full["score"] == 1.0 and all(q["points"] == 1.0 and q["evidence_fits"] for q in full["questions"]) and "{{" not in full["report"]["ko"] + full["report"]["en"]
    assert grade({k: {"answer": v} for k, (v, _) in found.items()})["score"] == 0.5  # a conclusion without evidence earns half
    assert grade({k: {"answer": "모름", "evidence": ["x"]} for k in found})["score"] == 0.0 == grade({})["score"]


def _solve(sid, found):
    """Grade what was found on the screens; an option is named by words that occur in exactly one of them."""
    shown = next(s for s in c.get("/api/edu/content?kind=scenarios").json() if s["id"] == sid)
    assert "{{" not in str(shown) and not any(k in q for q in shown["questions"] for k in ("answer", "accept", "explain", "needs"))
    answers = {}
    for q in shown["questions"]:
        a = found[q["id"]]
        if "options" in q:
            hit = [o["id"] for o in q["options"] if (o["ko"] == a[0] if any(x["ko"] == a[0] for x in q["options"]) else all(w in o["ko"] for w in a))]
            assert len(hit) == 1, (q["id"], a, hit)
            a = hit[0]
        answers[q["id"]] = {"answer": a, "evidence": [shown["evidence"][0]["id"]]}
    r = c.post(f"/api/edu/scenario/{sid}/grade", json={"answers": answers}).json()
    assert r["score"] == 1.0 and all(q["evidence_fits"] for q in r["questions"]) and "{{" not in str(r)
    none = c.post(f"/api/edu/scenario/{sid}/grade", json={"answers": {q["id"]: {"answer": o["id"], "evidence": ["x"]} for q in shown["questions"] for o in q.get("options", []) if o["id"] != answers[q["id"]]["answer"]}}).json()
    assert none["score"] == 0


def _analysed(sid):
    st = c.post(f"/api/edu/scenario/{sid}/start").json()
    ev = st["evidence"][0]
    jobs.wait(c.post("/api/jobs", json={"kind": "artifacts", "case_id": st["case_id"], "params": {"evidence_id": ev}}).json()["id"])
    return ev, c.get(f"/api/evidence/{ev}/artifacts").json()["partitions"][0]


def test_the_windows_investigation_can_be_solved_from_the_screens():
    ev, p = _analysed("s-windows-traces")
    bin_ = p["windows"]["recycle"][0]
    gone = next(d for d in c.get(f"/api/evidence/{ev}/deleted?offset={p['offset']}").json() if d["name"] == "FALCON.PDF")
    assert gone["size"] != bin_["original_size"] and any("sdelete64.zip" in d["target"] for d in p["browser"][0]["downloads"])
    assert not any(p["windows"][k] for k in ("prefetch", "evtx", "lnk", "hives"))  # nothing here could say that a program was run
    doc = next(m for m in p["metadata"] if "PLAN.DOCX" in str(m))
    assert "Lee" in str(doc) and "kim" in str(doc) and "INVOICE.PDF" in str(p["timestomp"])
    _solve("s-windows-traces", {"q1": bin_["original_path"], "q2": ["근거가 없다"], "q3": ["저장한 기록"], "q4": ["만든 이는 Lee"], "q5": ["확인되지 않는다"]})


def test_the_text_after_an_investigation_is_kept_once():
    st = c.post("/api/edu/scenario/s-windows-traces/start").json()
    for _ in "123":
        c.post("/api/edu/scenario/s-windows-traces/grade", json={"answers": {}, "followup": "Prefetch", "case_id": st["case_id"]})
    assert [n["body"] for n in c.get(f"/api/cases/{st['case_id']}").json()["notes"]] == ["Prefetch"]


def test_the_linux_investigation_can_be_solved_from_the_screens():
    r = _analysed("s-linux-server")[1]["linux"]
    zero = next(a["user"] for a in r["accounts"] if str(a["uid"]) == "0" and a["user"] != "root")
    assert "miner.sh" in str(r["persistence"]) and "useradd" in str(r["auth"]) and r["journal"] == [] and r["assumptions"]
    _solve("s-linux-server", {"q1": r["brute_force"][0]["ip"], "q2": [zero], "q3": ["sudo"], "q4": ["확인되지 않는다"], "q5": ["추정했다"]})


def test_the_investigation_does_not_reward_what_the_evidence_does_not_show():
    grade = lambda q, a, *e: next(x for x in c.post("/api/edu/scenario/s-insider-leak/grade", json={"answers": {q: {"answer": a, "evidence": list(e)}}}).json()["questions"] if x["id"] == q)
    for q, wrong in (("q1", "DESIGN.PDF"), ("q1", "DESIGN.PDF 아님"), ("q1", "q1-1"), ("q3", "q3-2"), ("q4", "삭제"), ("q4", "q4-1"), ("q4", "q4-3"), ("q4", "q4-4")):
        assert grade(q, wrong, "ev-usb", "ev-pcap")["points"] == 0, wrong
    for right in ("q4-2", "이 증거로는 알 수 없음", "입증되지 않음", "It cannot be determined"):
        assert grade("q4", right, "ev-usb", "ev-pcap")["points"] == 1, right
    # the wrong evidence is pointed out, the points stay as they were
    r = grade("q2", "files.exfil-drop.example", "ev-usb")
    assert r["points"] == 1 and r["evidence_fits"] is False and grade("q4", "q4-2", "ev-usb")["evidence_fits"] is False
    assert grade("q2", "files.exfil-drop.example")["evidence_fits"] is None


def test_results_of_the_older_questions_are_kept_apart():
    db.ex("INSERT INTO progress(item, kind, score, max_score, detail, ts) VALUES('s-insider-leak', 'investigation', 0.25, 1, '{}', 1)")
    c.post("/api/edu/scenario/s-insider-leak/grade", json={"answers": {"q4": {"answer": "q4-2", "evidence": ["ev-usb", "ev-pcap"]}}})
    s = c.get("/api/edu/progress").json()
    rows = {r["item"]: r for r in s["items"] if r["kind"] == "investigation"}
    assert rows["s-insider-leak"]["old"] and rows["s-insider-leak"]["best"] == 0.25 and not rows["s-insider-leak@2"]["old"]
    assert "s-insider-leak" not in s["weak"]


def test_the_assessment_grades_each_answer_and_points_to_the_lesson():
    items = {q["id"]: q for q in edu.by_kind("assessment")}
    shown = {q["id"]: q for q in c.get("/api/edu/assessment").json()}
    assert set(shown) == set(items) and not any({"answer", "rubric", "explain"} & set(q) for q in shown.values())
    grade = lambda a: c.post("/api/edu/assessment/grade", json={"answers": a}).json()
    right = {}
    for i, q in items.items():
        if q["type"] == "mcq":
            assert 0 <= q["answer"] < len(q["options"]) and len({json.dumps(o) for o in q["options"]}) == len(q["options"])
            right[i] = q["answer"]
            for wrong in set(range(len(q["options"]))) - {q["answer"]}:
                r = grade({i: wrong})["items"][0]
                assert r["score"] == 0 and r["review"] == q["links"]
        else:
            for lang in (0, -1):  # either language fulfils the rubric
                assert grade({i: " ".join(k.split("|")[lang] for k in q["rubric"])})["score"] == 1.0
            assert grade({i: "?"})["score"] == 0
            right[i] = " ".join(q["rubric"])
    r = grade(right)
    assert r["score"] == 1.0 and set(r["areas"]) == {q.get("area", "general") for q in items.values()} and set(r["areas"].values()) == {1.0}
    miss = next(i for i, q in items.items() if q["type"] == "mcq")
    r = grade({**right, miss: (right[miss] + 1) % len(items[miss]["options"])})
    assert 0 < r["score"] < 1 and r["areas"][items[miss].get("area", "general")] < 1
    advice = {x["id"] for x in c.get("/api/edu/progress").json()["recommend"]}
    assert advice & set(items[miss]["links"])
