"""One damaged file must not cost the user the rest of the analysis, and what is missing must be said."""
import struct

import pytest
from fastapi.testclient import TestClient

from dfc import api, disk, jobs, labfactory, services
from dfc.artifacts import browser, windows

c = TestClient(api.app, base_url="http://127.0.0.1")


def _case_with(tmp_path, lab):
    img, m = labfactory.build(labfactory.load_recipe(lab) if isinstance(lab, str) else lab, tmp_path)
    cid = c.post("/api/cases", json={"name": "partial"}).json()["id"]
    r = c.post(f"/api/cases/{cid}/evidence", json={"path": str(img)}).json()
    jobs.wait(r["hash_job"])
    return cid, r["id"], img


def _run(cid, eid):
    j = jobs.wait(c.post("/api/jobs", json={"kind": "artifacts", "case_id": cid, "params": {"evidence_id": eid}}).json()["id"])
    assert j["status"] == "done", j
    return [p for p in j["result"]["partitions"]]


def test_damaged_artifacts_are_reported_and_the_rest_is_kept(tmp_path, monkeypatch):
    cid, eid, _ = _case_with(tmp_path, "lab-windows-user")
    good = _run(cid, eid)
    assert not any(p["errors"] for p in good)

    def damaged(*a, **k):
        raise struct.error("unpack requires a buffer of 8 bytes")
    monkeypatch.setattr(windows, "recycle_i", damaged)
    monkeypatch.setattr(windows, "si_fn_times", damaged)
    bad = _run(cid, eid)
    errors = [e for p in bad for e in p["errors"]]
    assert any(e.startswith("$MFT: ") for e in errors) and any("$I" in e and "unpack requires" in e for e in errors)
    kept = lambda ps, k: sum(len(p[k]) for p in ps)
    assert kept(bad, "browser") == kept(good, "browser") and kept(bad, "metadata") == kept(good, "metadata") > 0


def test_damaged_browser_database_is_named(tmp_path, monkeypatch):
    cid, eid, _ = _case_with(tmp_path, "lab-linux-desktop")
    good = _run(cid, eid)
    n = sum(len(p["browser"]) for p in good)
    assert n >= 1
    real, seen = browser.parse_history, []

    def first_is_damaged(data, source):
        seen.append(source)
        return real(b"SQLite format 3\0" + b"\xff" * 4096 if len(seen) == 1 else data, source)
    monkeypatch.setattr(browser, "parse_history", first_is_damaged)
    bad = _run(cid, eid)
    assert sum(len(p["browser"]) for p in bad) == n - 1
    assert any(e.startswith(seen[0]) for p in bad for e in p["errors"])


def test_search_continues_past_unreadable_evidence(tmp_path):
    cid, eid, img = _case_with(tmp_path, "lab-fat-basic")
    name = next(x["text"] for x in c.get(f"/api/cases/{cid}/search?q=.").json() if x["kind"] == "file")
    (tmp_path / "second").mkdir()
    gone = tmp_path / "second" / "gone.dd"
    gone.write_bytes(img.read_bytes())
    r = c.post(f"/api/cases/{cid}/evidence", json={"path": str(gone)}).json()
    jobs.wait(r["hash_job"])
    import gc
    gc.collect()
    gone.unlink()
    hits = c.get(f"/api/cases/{cid}/search", params={"q": name}).json()
    assert any(h["kind"] == "file" and h["evidence_id"] == eid for h in hits)
    assert [h["evidence_id"] for h in hits if h["kind"] == "error"] == [r["id"]]
    assert services.evidence(eid)


def test_unfinished_parts_are_counted_everywhere(tmp_path, monkeypatch):
    """The job list, the case and the report must not call an analysis complete when parts of it are missing."""
    cid, eid, _ = _case_with(tmp_path, "lab-windows-user")

    def damaged(*a, **k):
        raise ValueError("not a <valid> structure")
    monkeypatch.setattr(windows, "recycle_i", damaged)
    parts = _run(cid, eid)
    n = sum(len(p["errors"]) + len(p["limits"]) for p in parts)
    j = c.get(f"/api/cases/{cid}").json()["jobs"][0]
    assert n >= 1 and j["kind"] == "artifacts" and j["gaps"] == n
    html = c.get(f"/api/cases/{cid}/report.html").text
    assert f"{n} not covered" in html and "not a &lt;valid&gt; structure" in html and "<valid>" not in html


def test_an_unreadable_folder_is_counted_in_every_result(tmp_path):
    """A real ext4 image whose folder points outside the file system: its files are missing from the timeline and the analysis."""
    img, _ = labfactory.build({"id": "dirs", "seed": 3, "fs": "ext4", "size_mb": 16, "ops": [
        {"op": "mkdir", "path": "keep"}, {"op": "mkdir", "path": "lost"},
        {"op": "add", "path": "keep/a.txt", "gen": "text", "size": 3000}, {"op": "add", "path": "lost/b.txt", "gen": "text", "size": 3000}]}, tmp_path)
    im = disk.open_image(img)
    off = next(f["offset"] for f in disk.filesystems(im)["filesystems"] if f["fs"])
    block = next(run.addr for attr in disk.pytsk3.FS_Info(im, offset=off).open("/lost") for run in attr)
    raw, extent = img.read_bytes(), struct.pack("<HHI", 1, 0, block)  # one block, at this address
    assert raw.count(extent) == 1
    img.write_bytes(raw.replace(extent, struct.pack("<HHI", 1, 0, 0x7FFFFFF0)))
    cid = c.post("/api/cases", json={"name": "folder"}).json()["id"]
    r = c.post(f"/api/cases/{cid}/evidence", json={"path": str(img)}).json()
    jobs.wait(r["hash_job"])
    for kind in ("timeline", "artifacts"):
        j = jobs.wait(c.post("/api/jobs", json={"kind": kind, "case_id": cid, "params": {"evidence_id": r["id"]}}).json()["id"])
        assert j["status"] == "done" and j["gaps"] == 1 and "/lost" in jobs.gaps(j["result"])[0], (kind, j)


def test_limits_are_reported_and_an_exact_fit_is_not(tmp_path, monkeypatch):
    from dfc import disk
    img, _ = labfactory.build(labfactory.load_recipe("lab-windows-user"), tmp_path)
    im = disk.open_image(img)
    off = next(f["offset"] for f in disk.filesystems(im)["filesystems"] if f["fs"])
    n = len(browser.scan_metadata(im, off))
    exact, cut = [], []
    assert len(browser.scan_metadata(im, off, limit=n, limits=exact)) == n
    assert len(browser.scan_metadata(im, off, limit=n - 1, limits=cut)) == n - 1 and len(cut) == 1
    total, notes = len(disk.list_files(im, off)), []
    assert exact == [] and total > 5
    monkeypatch.setattr(disk.walk, "__defaults__", (5, None))
    assert len(disk.list_files(im, off, limits=notes)) <= 5 and len(notes) == 1


@pytest.mark.parametrize("kind", ["timeline", "artifacts"])
def test_a_failed_run_keeps_the_events_of_the_last_good_one(tmp_path, kind):
    cid, eid, img = _case_with(tmp_path, "lab-windows-user")
    run = lambda: jobs.wait(c.post("/api/jobs", json={"kind": kind, "case_id": cid, "params": {"evidence_id": eid}}).json()["id"])
    assert run()["status"] == "done"
    before = c.get(f"/api/cases/{cid}/timeline").json()
    import gc
    gc.collect()  # Windows does not rename an open file: the image object of the job must be gone
    img.rename(tmp_path / "unplugged.img")
    assert before and run()["status"] == "failed" and c.get(f"/api/cases/{cid}/timeline").json() == before


def test_our_own_failure_ends_the_job_instead_of_becoming_a_note(tmp_path, monkeypatch):
    cid, eid, _ = _case_with(tmp_path, {"id": "bad-lnk", "seed": 42, "fs": "ntfs", "size_mb": 16, "ops": [{"op": "add", "path": "A.LNK", "gen": "bin", "size": 2000}]})

    def full(*a, **k):
        raise OSError(28, "No space left on device")
    monkeypatch.setattr(services.os, "rename" if services.os.name == "nt" else "link", full)
    j = jobs.wait(c.post("/api/jobs", json={"kind": "artifacts", "case_id": cid, "params": {"evidence_id": eid}}).json()["id"])
    monkeypatch.undo()
    assert j["status"] == "failed" and "No space" in j["message"]
    assert not list(services.case_dir(cid).rglob("*.part"))
    assert [e for p in _run(cid, eid) for e in p["errors"] if "A.LNK" in e]  # with space again: only the damaged file is noted


def test_thousands_of_notes_stay_readable():
    n = services.Notes()
    for i in range(1000):
        n.append("x" * 1000)
    n.close()
    assert len(n) == services.Notes.MAX + 1 and "800" in n[-1] and max(map(len, n)) <= 300


def test_time_assumptions_are_stated(tmp_path):
    """FAT times depend on the zone of the PC that reads them; NTFS times do not."""
    cid, eid, _ = _case_with(tmp_path, "lab-fat-basic")
    j = jobs.wait(c.post("/api/jobs", json={"kind": "timeline", "case_id": cid, "params": {"evidence_id": eid}}).json()["id"])
    assert len(j["assumptions"]) == 1 and services.pc_zone() in j["assumptions"][0]["en"]
    assert "FAT records no time zone" in c.get(f"/api/cases/{cid}/report.html").text
    assert c.get("/api/system").json()["timezone"] == services.pc_zone()
    (tmp_path / "n").mkdir()
    cid, eid, _ = _case_with(tmp_path / "n", "lab-ntfs-basic")
    j = jobs.wait(c.post("/api/jobs", json={"kind": "timeline", "case_id": cid, "params": {"evidence_id": eid}}).json()["id"])
    assert j["status"] == "done" and j["assumptions"] == []


def test_linux_logs_without_a_zone_mention_the_systems_own_zone(tmp_path):
    cid, eid, _ = _case_with(tmp_path, "lab-linux-server")
    parts = _run(cid, eid)
    said = [a["en"] for p in parts for a in (p.get("linux") or {}).get("assumptions", [])]
    j = c.get(f"/api/cases/{cid}").json()["jobs"][0]
    assert said and [a["en"] for a in j["assumptions"]] == said


def test_times_before_1970_are_kept_and_exported(tmp_path):
    from dfc import db
    cid, eid, _ = _case_with(tmp_path, "lab-fat-basic")
    db.ex("INSERT INTO events(case_id, ts, source, type, description, evidence_id) VALUES(?,?,?,?,?,?)",
          (cid, -315619200.0, "fs", "file.modified", "forged", eid))
    assert any(e["description"] == "forged" for e in c.get(f"/api/cases/{cid}/timeline").json())
    assert "1960-01-01T00:00:00Z" in c.get(f"/api/cases/{cid}/timeline.csv").text


def test_ioc_lists_say_how_much_they_left_out(tmp_path):
    from dfc.artifacts import memory
    dump = tmp_path / "m.raw"
    low = b"".join(b"1.3.6.%d \0" % (i % 250) * 3 for i in range(250)) \
        + b"".join(b"2.5.%d.%d \0" % (i // 250, i % 250) * 3 for i in range(1500))  # certificate numbers: frequent and worthless
    high = b"".join(b"http://site%d.example/a \0connect 93.184.%d.%d port\0" % (i, i // 250, i % 250 + 1) for i in range(300))
    dump.write_bytes(low + high)
    r = memory.ioc_scan(str(dump), top=200)
    t = r["totals"]
    assert t["urls"] == 300 and len(r["urls"]) == 200
    assert t["ipv4"] == 300 and len(r["ipv4"]) == 200  # the frequent worthless ones used to crowd these out
    assert t["ipv4_low"] == 1750 and len(r["ipv4_low"]) == 200


def test_a_copy_with_holes_is_not_just_done():
    r = {"status": "done", "bad_bytes": 2048, "bad_sectors": [[7, 3], [90, 1]], "limits": []}
    assert "2 areas, 2,048 bytes" in jobs.gaps(r)[0] and jobs.gaps({**r, "bad_bytes": 0, "bad_sectors": []}) == []
    assert jobs.gaps({**r, "unread_end": 2048, "limits": ["the end is missing"]}) == ["the end is missing"]
    assert len(jobs.gaps({**r, "unread_end": 1536, "limits": ["the end is missing"]})) == 2
