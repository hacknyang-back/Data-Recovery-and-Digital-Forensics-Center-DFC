"""A long case must retain the same forensic results on every read path."""
import json

from dfc import api, db, jobs, services


def fixture_case():
    cid = services.create_case("history <case>", kind="training")
    eid = db.ex("INSERT INTO evidence(case_id,kind,label,sha256,path) VALUES(?,'raw','sample','abc','synthetic.img')", (cid,))
    payload = {"partitions": [{"windows": {"errors": ["legacy <error>"]},
                               "linux": {"assumptions": [{"ko": "시각", "en": "clock"}]}}],
               "memory": {"errors": {"plugin": "not available"}}, "rows": ["x" * 50000]}
    recovered = {"files": [{"path": "/x", "partial": True, "sha256": "123"}], "limits": ["short read"]}
    ids = []
    with db.conn() as c:
        for i in range(24):
            kind, data = ("artifacts", payload) if i % 2 else ("recover_deleted", recovered)
            ids.append(c.execute("INSERT INTO jobs(case_id,kind,params,status,provenance,result) VALUES(?,?,?,'done',?,?)",
                                 (cid, kind, json.dumps({"evidence_id": eid}), '{"engine":"tsk"}',
                                  json.dumps(data))).lastrowid)
        c.executemany("INSERT INTO audit(case_id,ts,action,detail) VALUES(?,?,'test',?)",
                      [(cid, i, str(i)) for i in range(250)])
    return cid, ids


def test_export_does_not_truncate_audit_to_screen_window():
    cid, ids = fixture_case()
    assert len(api.case_view(cid)["audit"]) == 200
    exported = json.loads(api.export_json(cid).body)
    assert exported["audit"] == db.q("SELECT * FROM audit WHERE case_id=? ORDER BY ts DESC", (cid,))
    assert exported["jobs"] == [jobs.get(j) for j in reversed(ids)]


def test_case_and_report_do_not_issue_per_job_queries():
    cid, ids = fixture_case()
    reference = [jobs.get(j) for j in reversed(ids)]
    old = api.case_view(cid)
    for j in reference:
        if j["kind"] == "artifacts":
            j["result"] = None
        else:
            j["result"]["n_files"] = len(j["result"].pop("files"))
    assert old["jobs"] == reference
    for f in (api.case_view, api.report, api.case_files, api.case):
        queries = []
        db.conn().set_trace_callback(queries.append)
        try:
            f(cid)
        finally:
            db.conn().set_trace_callback(None)
        assert len(queries) <= 8, (f.__name__, len(queries))
    assert len(api.case_files(cid)) == 12


def test_report_does_not_reparse_large_results_or_lose_gaps(monkeypatch):
    cid, ids = fixture_case()
    first = api.report(cid)
    assert first.count("legacy &lt;error&gt;") == 12 and first.count("plugin: not available") == 12
    assert "clock" in first and first.count("short read") == 12
    decode = json.loads

    def guarded(value, *args, **kwargs):
        assert len(value) < 50000
        return decode(value, *args, **kwargs)

    monkeypatch.setattr(json, "loads", guarded)
    assert api.report(cid).count("short read") == 12
    assert api.case_view(cid)["jobs"][0]["gaps"] == 2
    db.ex("UPDATE jobs SET result=? WHERE id=?", ('{"limits":["new gap"]}', ids[-1]))
    assert "new gap" in api.report(cid)
    assert api.case_view(cid)["jobs"][0]["gaps"] == 1
    monkeypatch.setitem(jobs._unsaved, ids[-1], {"status": "failed", "message": "disk full"})
    assert api.case_view(cid)["jobs"][0]["message"] == "disk full"
    assert "failed" in api.report(cid)


def test_workspace_pages_do_not_skip_or_duplicate_after_new_jobs():
    cid, ids = fixture_case()
    for i in range(35):
        ids.append(db.ex("INSERT INTO jobs(case_id,kind,status) VALUES(?,'image','done')", (cid,)))
    c = api.workspace(cid)
    assert c["counts"] == {"total": 59, "done": 59} and c["audit_count"] == 251
    assert not c["jobs"] and "jobs" not in api.case_context(cid)
    page = api.history(cid)
    assert not db.one("SELECT id FROM job_summary_v1 WHERE id=?", (ids[0],))
    assert page["more"] and len(page["items"]) == 50
    db.ex("INSERT INTO jobs(case_id,kind,status) VALUES(?,'image','queued')", (cid,))
    other = api.history(cid, page["items"][-1]["id"])
    assert not other["more"]
    assert [j["id"] for j in page["items"] + other["items"]] == ids[::-1]


def test_replacing_an_old_result_never_reuses_previous_facts():
    cid, ids = fixture_case()
    api.report(cid)
    db.ex("INSERT OR REPLACE INTO jobs(id,case_id,kind,status,result) VALUES(?,?,'image','failed',?)",
          (ids[-1], cid, '{"bad_bytes":512,"bad_sectors":[3]}'))
    assert "512 bytes" in api.report(cid)
    db.ex("UPDATE jobs SET result=NULL WHERE id=?", (ids[-1],))
    assert "512 bytes" not in api.report(cid)
    assert api.case_view(cid)["jobs"][0]["gaps"] == 0


def test_no_summary_write_inside_existing_transaction():
    cid, ids = fixture_case()
    c = db.conn()
    c.execute("BEGIN")
    try:
        assert "plugin: not available" in api.report(cid)
        assert api.case_view(cid)["jobs"][0]["gaps"] == 2
        assert c.in_transaction
    finally:
        c.rollback()
