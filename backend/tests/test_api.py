import time

import pytest
from fastapi.testclient import TestClient

from dfc import api, db, edu, engines, jobs

c = TestClient(api.app, base_url="http://127.0.0.1")


def _wait(jid):
    j = jobs.wait(jid)
    assert j["status"] == "done", j
    return j


def test_system_and_content_graph():
    s = c.get("/api/system").json()
    assert s["mode"] == "read-only" and any(e["id"] == "sleuthkit" and e["available"] for e in s["engines"])
    assert edu.broken_links() == []
    feats = c.get("/api/edu/content?kind=features").json()
    assert len(feats) == 16
    item = c.get("/api/edu/item/c-deletion").json()
    kinds = {r["kind"] for r in item["related"]}
    assert {"features", "visuals", "practice"} <= kinds


def test_practice_flow_end_to_end():
    st = c.post("/api/edu/practice/p-deleted-overwrite/start").json()
    eid, cid = st["evidence_id"], st["case_id"]
    _wait(c.get(f"/api/cases/{cid}").json()["jobs"][-1]["id"])   # hash job
    ev = c.get(f"/api/evidence/{eid}").json()
    assert ev["sha256"] and ev["custody"]
    dl = c.get(f"/api/evidence/{eid}/deleted?offset=1048576").json()
    good = [d["inode"] for d in dl if d["grade"] == "A"]
    j = c.post("/api/jobs", json={"kind": "recover_deleted", "case_id": cid,
                                   "params": {"evidence_id": eid, "offset": 1048576, "inodes": good}}).json()
    rj = _wait(j["id"])
    assert rj["provenance"]["engine"].startswith("The Sleuth Kit")
    g = c.post("/api/edu/practice/p-deleted-overwrite/grade", json={"job_ids": [j["id"]]}).json()
    assert g["score"] == 1.0 and not g["missed"]
    # integrity re-verify after analysis: evidence must be unchanged
    v = _wait(c.post(f"/api/evidence/{eid}/verify").json()["job"])
    assert v["result"]["verify"] is True
    r = c.get(f"/api/cases/{cid}/report.html").text
    assert "TRAINING CASE" in r and ev["sha256"] in r


@pytest.mark.skipif(not engines.which("tshark"), reason="TShark not installed (sudo apt install tshark)")
def test_investigation_network_and_timeline():
    st = c.post("/api/edu/scenario/s-insider-leak/start").json()
    pcap = st["evidence"][1]
    net = c.get(f"/api/evidence/{pcap}/network").json()
    assert any(h["http.host"] == "files.exfil-drop.example" for h in net["http"])
    _wait(c.post("/api/jobs", json={"kind": "timeline", "case_id": st["case_id"],
                                     "params": {"evidence_id": pcap}}).json()["id"])
    assert c.get(f"/api/cases/{st['case_id']}/timeline?q=exfil").json()


def test_investigation_and_assessment():
    c.post("/api/edu/scenario/s-insider-leak/start").json()
    g = c.post("/api/edu/scenario/s-insider-leak/grade", json={"answers": {
        "q1": {"answer": "q1-3", "evidence": ["ev-usb"]}, "q2": {"answer": "files.exfil-drop.example"}}}).json()
    assert g["questions"][0]["points"] == 1.0 and g["questions"][1]["points"] == 0.5
    a = c.post("/api/edu/assessment/grade", json={"answers": {"a-mbr-sig": 1, "a-why-partial":
                                                              "새 파일이 클러스터 일부를 덮어써서"}}).json()
    assert a["score"] > 0.9
    assert "recommend" in c.get("/api/edu/progress").json()


def test_partition_job_and_hex():
    st = c.post("/api/edu/practice/p-partition/start").json()
    j = _wait(c.post("/api/jobs", json={"kind": "partition_scan", "case_id": st["case_id"],
                                         "params": {"evidence_id": st["evidence_id"]}}).json()["id"])
    cand = j["result"]["candidates"][0]
    assert cand["opens"] and cand["preview_files"] > 0
    h = c.get(f"/api/evidence/{st['evidence_id']}/hex?offset={cand['offset']}").json()
    assert h["template"] == "fat_boot"
    g = c.post("/api/edu/practice/p-partition/grade", json={"start_lba": cand["start_lba"]}).json()
    assert g["score"] == 1.0


def test_safety_refusal_is_403(tmp_path):
    st = c.post("/api/edu/practice/p-deleted-basic/start").json()
    ev = c.get(f"/api/evidence/{st['evidence_id']}").json()
    j = c.post("/api/jobs", json={"kind": "carve", "params": {"evidence_id": st["evidence_id"],
                                                              "out_dir": ev["path"] + "/x"}}).json()
    assert jobs.wait(j["id"])["status"] == "failed"


def test_visual_lab_export_matches_simulation_rules():
    ops = [{"op": "add", "path": "PHOTO.JPG", "size": 4000}, {"op": "delete", "path": "PHOTO.JPG"},
           {"op": "add", "path": "NEW.TXT", "size": 4000}]
    r = c.post("/api/labs/custom", json={"ops": ops}).json()
    d = c.get(f"/api/evidence/{r['evidence_id']}/deleted?offset=1048576").json()
    assert [x["grade"] for x in d] == ["C"]  # lowest-free reuse overwrote it, same as the simulation
    assert c.post("/api/labs/custom", json={"ops": [{"op": "rm -rf"}]}).status_code == 400
    assert c.post("/api/labs/custom", json={"ops": [{"op": "add", "path": "../../X"}]}).status_code == 400


@pytest.mark.parametrize("name", ["PHOTO.JPG", "SCAN.PNG", "PLAN.PDF", "NOTE.TXT", "DATA.BIN"])
def test_visual_lab_export_gets_the_grade_the_simulation_shows(name):
    def grades(*ops):
        r = c.post("/api/labs/custom", json={"ops": ops}).json()
        return [x["grade"] for x in c.get(f"/api/evidence/{r['evidence_id']}/deleted?offset=1048576").json()]
    for clusters in (1, 4, 12):
        add = {"op": "add", "path": name, "size": clusters * 1024 - 100}
        assert grades(add, {"op": "delete", "path": name}) == ["A"]
        assert grades(add, {"op": "delete", "path": name, "trim": True}) == ["B"]
    if name not in ("NOTE.TXT", "DATA.BIN"):  # only a file type with a structure can tell that the pieces do not fit
        assert grades({"op": "add", "path": "A.BIN", "size": 900}, {**add, "fragment_gap": 3}, {"op": "delete", "path": name}) == ["B"]


def test_artifacts_api(tmp_path):
    client = c
    from dfc import labfactory
    img, _ = labfactory.build(labfactory.load_recipe("lab-linux-server"), tmp_path)
    cid = client.post("/api/cases", json={"name": "art"}).json()["id"]
    eid = client.post(f"/api/cases/{cid}/evidence", json={"path": str(img)}).json()["id"]
    assert client.get(f"/api/evidence/{eid}/artifacts").json() is None
    jid = client.post("/api/jobs", json={"kind": "artifacts", "params": {"evidence_id": eid, "year": 2025},
                                         "case_id": cid}).json()["id"]
    from dfc import jobs
    assert jobs.wait(jid, 300)["status"] == "done"
    r = client.get(f"/api/evidence/{eid}/artifacts").json()
    assert r["partitions"][0]["linux"]["brute_force"][0]["ip"] == "198.51.100.23"
    ev = client.get(f"/api/cases/{cid}/timeline").json()
    assert any(e["type"] == "ssh.login" for e in (ev if isinstance(ev, list) else ev["events"]))
    names = {d["name"] for d in client.get("/api/datasets").json()}
    assert "security.evtx" in names


def test_edu_endpoints_never_leak_answers():
    """Answers, accepted strings and rubrics stay server-side in every content endpoint."""
    dump = str(c.get("/api/edu/content").json()) + str(c.get("/api/edu/item/p-partition").json()) + \
        str(c.get("/api/edu/content?kind=scenarios").json()) + str(c.get("/api/edu/assessment").json())
    for secret in ("'accept'", "'rubric'", "'answer'", "'grading'", "'needs'", "'report'"):
        assert secret not in dump, secret
    assert c.get("/api/edu/item/p-partition").json()["explain"]["q"]


def test_practice_self_explanation_graded_and_kept_as_note():
    cid = c.post("/api/cases", json={"name": "explain test"}).json()["id"]
    good = c.post("/api/edu/practice/p-partition/explain", json={
        "text": "부트 섹터의 hidden sectors 값이 2048로 실제 위치와 같았고, MBR 파티션 테이블만 지워졌다", "case_id": cid}).json()
    assert good["score"] == 1.0 and not good["missing"] and good["model"]
    weak = c.post("/api/edu/practice/p-partition/explain", json={"text": "그냥 찾았다"}).json()
    assert weak["score"] == 0 and len(weak["missing"]) == 4
    notes = c.get(f"/api/cases/{cid}").json()["notes"]
    assert any(n["kind"] == "explanation" and "2048" in n["body"] for n in notes)


def test_displayed_content_is_bilingual():
    """Every Hangul string the UI shows comes as {ko, en}; only grading keywords (rubric/accept) may be Korean-only."""
    import re
    from dfc import edu
    bad = []

    def walk(x, path):
        if isinstance(x, dict):
            if {"ko", "en"} <= set(x):
                assert x["en"] and not re.search("[가-힣]", x["en"]), path
                return
            for k, v in x.items():
                if k not in ("rubric", "accept"):
                    walk(v, f"{path}.{k}")
        elif isinstance(x, list):
            for i, v in enumerate(x):
                walk(v, f"{path}[{i}]")
        elif isinstance(x, str) and re.search("[가-힣]", x):
            bad.append(path)
    for iid, it in edu.content().items():
        walk(it, iid)
    assert not bad, bad[:10]


def test_local_api_browser_boundary():
    assert c.get("/api/cases", headers={"Host": "untrusted.invalid"}).status_code == 400
    assert c.get("/api/cases", headers={"Origin": "http://untrusted.invalid"}).status_code == 403
    assert c.get("/api/cases", headers={"Origin": "http://127.0.0.1:5760"}).status_code == 200


def test_recovery_preview_is_sandboxed(tmp_path, monkeypatch):
    from dfc import config

    monkeypatch.setattr(config, "DATA_DIR", tmp_path)
    recovered = tmp_path / "cases" / "1" / "recovered" / "recovered.html"  # previews serve case outputs only
    recovered.parent.mkdir(parents=True)
    recovered.write_text("<script>ignored</script>")
    response = c.get("/api/files", params={"path": str(recovered)})
    assert response.status_code == 200
    assert response.headers["content-security-policy"] == "sandbox; default-src 'none'"
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["cache-control"] == "no-store"

def _task(tid, *kinds):
    """Start a task, do its work with the real engines, and hand the jobs in."""
    st = c.post(f"/api/edu/practice/{tid}/start").json()
    eid, cid = st["evidence_id"], st["case_id"]
    ids = []
    for kind in kinds:
        p = {"evidence_id": eid}
        if kind == "recover_deleted":
            off = next(f["offset"] for f in c.get(f"/api/evidence/{eid}/fs").json()["filesystems"] if f["fs"])
            p.update(offset=off, inodes=[d["inode"] for d in c.get(f"/api/evidence/{eid}/deleted?offset={off}").json() if d["inode"] and d["size"]])
        ids.append(_wait(c.post("/api/jobs", json={"kind": kind, "case_id": cid, "params": p}).json()["id"])["id"])
    return st, ids


def test_a_result_is_sorted_into_right_and_different_files():
    """Handing in everything still gives the full score (the policy is kept), but the learner sees which files are not the original."""
    st, ids = _task("p-deleted-overwrite", "recover_deleted")
    g = c.post("/api/edu/practice/p-deleted-overwrite/grade", json={"job_ids": ids}).json()
    assert g["score"] == 1.0 and g["files"]["targets"] == 1 and g["files"]["handed_in"] == 3
    assert [f["original"] for f in g["files"]["same"]] == ["/MEMO.TXT"] and {f["name"] for f in g["files"]["different"]} == {"_ECRET.PDF", "_RIP1.JPG"}
    assert all(f["why"]["ko"] and f["why"]["en"] for k in ("same", "different") for f in g["files"][k])


def test_long_names_and_the_partition():
    st, ids = _task("p-long-names", "recover_deleted")
    grade = lambda **b: c.post("/api/edu/practice/p-long-names/grade", json=b).json()
    assert grade(job_ids=ids, start_lba=2048)["score"] == 1.0
    r = grade(job_ids=ids, start_lba=1)  # the protective MBR
    assert round(r["score"], 2) == 0.67 and "보호 MBR" in r["missed"][0]["why"]["ko"]
    assert {f["original"] for f in r["files"]["same"]} == {"/DCIM/family picnic 2024.jpg", "/tax return 2024.pdf"} and not r["files"]["different"]


def test_files_left_in_the_mft():
    st, ids = _task("p-mft-record", "recover_deleted", "carve")
    grade = lambda ids: c.post("/api/edu/practice/p-mft-record/grade", json={"job_ids": ids}).json()
    r = grade(ids[:1])
    assert r["score"] == 1.0 and {f["path"]: f["expected"] for f in r["found"]} == {"/HOLIDAY.JPG": "recoverable", "/NOTES.TXT": "resident"}
    r = grade(ids)  # carving adds the document whose record was used again, and files that were never deleted
    assert "/BUDGET.PDF" in {f["original"] for f in r["files"]["same"]} and {f["original"] for f in r["files"]["live"]} == {"/DIAGRAM.PNG", "/CONTRACT.PDF"}
    assert grade(ids[1:])["score"] == 0.5  # the note has no signature: carving alone does not find it


def test_data_found_without_a_name():
    st, ids = _task("p-nameless", "carve")
    r = c.post("/api/edu/practice/p-nameless/grade", json={"job_ids": ids}).json()
    assert r["score"] == 1.0 and len(r["files"]["same"]) == 2 and [f["original"] for f in r["files"]["live"]] == ["/home/alice/chart.png"]
    assert not any("photo" in f["name"] or "design" in f["name"] for f in r["files"]["same"])  # a carved file has no name of its own


def test_only_finished_work_of_the_same_task_is_graded():
    st, ids = _task("p-nameless", "carve")
    r = c.post("/api/edu/practice/p-carving/grade", json={"job_ids": ids})
    assert r.status_code == 400 and "p-nameless" in r.json()["detail"]
    db.ex("UPDATE jobs SET status='failed' WHERE id=?", (ids[0],))
    before = db.one("SELECT COUNT(*) n FROM progress WHERE item='p-nameless'")["n"]
    assert c.post("/api/edu/practice/p-nameless/grade", json={"job_ids": ids}).json()["score"] == 0
    assert db.one("SELECT COUNT(*) n FROM progress WHERE item='p-nameless'")["n"] == before + 1


def test_every_task_has_something_to_find_and_every_kind_of_file_is_explained():
    from dfc import services
    kinds = set()
    for t in edu.by_kind("practice"):
        files = services.lab_manifest(t["lab"])["files"]
        kinds |= {f["expected"] for f in files}
        if t["grading"]["type"] in ("recover_deleted", "carve"):
            assert [f for f in files if f["deleted"] and f["expected"] in t["grading"]["expected"]], t["id"]
        assert t["submit"] and set(t["submit"]) <= {"jobs", "lba", "imaging"} and t["tools"]
        shown = edu.public(t)
        assert shown["tools"] == t["tools"] and "grading" not in shown
    assert len(edu.by_kind("practice")) == 8
    for k in kinds | {"resident", "metadata_reused", "carve_only", "lost_fragmented", "empty"}:
        assert edu.WHY[k]["ko"] and edu.WHY[k]["en"], k
