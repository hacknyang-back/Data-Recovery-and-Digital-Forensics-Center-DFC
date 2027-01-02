"""The course: what it shows is what the samples hold, what opens and what counts, and that it locks nothing but lessons.
The G numbers are those of the acceptance list the course was built to."""
import copy
import json
import re
import shutil
import struct
import sys
import threading
import zlib
from collections import Counter
from pathlib import Path

import pytest
import yaml
from fastapi.testclient import TestClient

from dfc import academy, api, config, db, disk, edu, engines, jobs, labfactory, network, observe, services

c = TestClient(api.app, base_url="http://127.0.0.1")
O = observe.load()
READY = sorted(academy.course()[1])  # the units that have a lesson: the first ones, without a gap


@pytest.fixture(autouse=True)
def new_learner():
    for t in ("academy_checks", "academy_done", "academy_place"):
        db.ex(f"DELETE FROM {t}")
    db.ex("UPDATE cases SET description='' WHERE description LIKE '%\"academy\"%'")


def test_draft_receipt_requires_a_committed_write(monkeypatch):
    receipt = "a1" * 16
    path = "/api/academy/units/u01/place?receipt=" + receipt
    assert c.get("/api/academy/saved/invalid").status_code == 400
    with monkeypatch.context() as m:
        def failed(*args):
            raise academy.Refused("not saved")
        m.setattr(academy, "save_place", failed)
        assert c.post(path, json={"say": "first"}).status_code == 409
        assert receipt not in api._saved
    assert c.post(path, json={"say": "second"}).status_code == 200
    assert c.get("/api/academy/saved/" + receipt).json() is True
    assert unit("u01")["place"]["say"] == "second"


def unit(uid):
    r = c.get(f"/api/academy/units/{uid}")
    assert r.status_code == 200, r.text
    return r.json()


def right(uid, vid):
    v = next(v for k in academy.course()[1][uid]["checks"] for v in k["variants"] if v["id"] == vid)
    return v["answer"] if "answer" in v else {f["id"]: str(f["answer"]) for f in v["fields"]}


REPORT = {"question": "유출됐는가", "saw": "디렉터리 항목의 첫 바이트가 E5", "unknown": "지운 사람과 시각", "refs": ["e-usb", "e-reply"]}


def hand_in(status=200, **new):
    r = c.post("/api/academy/report", json={**REPORT, **new, "send": True})
    assert r.status_code == status, r.text
    return r.json()


def wrong(uid, vid):
    v = next(v for k in academy.course()[1][uid]["checks"] for v in k["variants"] if v["id"] == vid)
    if v["type"] == "numbers":
        return {f["id"]: "7" for f in v["fields"]}
    return next(o["id"] for o in v["options"] if o["id"] != v["answer"]) if v["type"] == "choice" else [o["id"] for o in v["options"]]


def send(uid, check, answer, variant=None, status=200):
    vid = variant or next(q["id"] for q in unit(uid)["checks"] if q["check"] == check)
    r = c.post(f"/api/academy/units/{uid}/check", json={"check": check, "variant": vid, "answer": answer})
    assert r.status_code == status, r.text
    return r.json()


def solve(uid, check):
    vid = next(q["id"] for q in unit(uid)["checks"] if q["check"] == check)
    return send(uid, check, right(uid, vid), vid)


def finish(*uids):
    for u in uids:
        checks = [k["id"] for k in academy.course()[1][u]["checks"]]
        r = [solve(u, k) for k in checks][-1]
        if academy.course()[1][u].get("report") == "submit":
            assert not r["finished"]
            r = hand_in()
        assert r["finished"], u
    return r


states = lambda: {u["id"]: u["state"] for s in c.get("/api/academy/map").json()["stages"] for u in s["units"]}


# ---------------- the values the lessons show ----------------
def test_the_lessons_show_what_the_samples_hold():
    assert observe.check() == []


def test_the_bytes_a_lesson_writes_out_are_in_the_samples():
    """`FF D8 FF` in a text is typed by the author: it has to occur in what was read (or be the start of a value that was)."""
    seen = json.dumps(O).lower().replace(" ", "")
    for uid in academy.course()[1]:
        text = (academy.DIR / "units" / f"{uid}.yaml").read_text(encoding="utf-8")
        for b in set(re.findall(r"`([0-9A-F]{2}(?: [0-9A-F]{2})+)`", text)):
            assert b.lower().replace(" ", "") in seen, (uid, b)


@pytest.mark.skipif(not engines.which("mkfs.ext4"), reason="needs mkfs.ext4")
def test_an_old_ext4_sample_is_neither_used_nor_touched():
    """0.6.0 on Windows may have left an ext4 sample with other numbers, and it may be the evidence of a case."""
    old = config.DATA_DIR / "labs" / "lab-ext4-basic.img"
    had = old.read_bytes() if old.exists() else None
    old.parent.mkdir(parents=True, exist_ok=True)
    old.write_bytes(b"an old sample")
    new = services.lab_image("lab-ext4-basic")
    assert new != old and new.stat().st_size > 1 << 20 and services.lab_manifest("lab-ext4-basic")["image_size"] == new.stat().st_size
    assert old.read_bytes() == b"an old sample"
    old.write_bytes(had) if had else old.unlink()


def test_ext4_samples_do_not_depend_on_the_version_of_the_tool():
    """e2fsprogs 1.47 adds features by default that move inodes and blocks; the lessons name those numbers."""
    from dfc.labfactory import multifs
    assert multifs.EXT4_FEATURES.startswith("none,") and "orphan" not in multifs.EXT4_FEATURES
    assert (O["u08"]["ino"], O["u08"]["block"], O["u08"]["chart"]["ino"]) == (16, 316, 17)


def test_a_changed_value_is_noticed():
    other = json.loads(json.dumps(O))
    other["u04"]["entry"]["fields"][2]["value"] = 1
    assert observe.differences(O, other) == ["u04.entry.fields[2].value: 2048 != 1"]
    # mtools signs with its version, 4032 here and 4043 on Ubuntu 24.04: only those digits may differ
    signed = json.loads(json.dumps(O).replace("MTOO4032", "MTOO4043").replace("4d544f4f34303332", "4d544f4f34303433"))
    assert signed != O and not observe.differences(*map(observe._any_mtools, (O, signed)))
    signed["u03"]["gpt_boot"]["hex"] = signed["u03"]["gpt_boot"]["hex"].replace("4d544f4f", "4d544f50")
    assert observe.differences(*map(observe._any_mtools, (O, signed)))


def test_the_values_agree_with_the_engines(tmp_path):
    """observe.py reads the bytes itself; The Sleuth Kit has to find the same."""
    built = {}
    for lab in ("lab-insider-usb", "lab-fat-basic", "lab-fat32-lfn", "lab-fat-partition"):
        built[lab] = labfactory.build(labfactory.load_recipe(lab), tmp_path)[0]
    value = observe.value
    for lab, key, name in (("lab-insider-usb", "u01.usb", "_ESIGN.PDF"), ("lab-fat-basic", "u01.basic", "_HOTO1.JPG")):
        d = next(d for d in disk.deleted_with_recoverability(disk.open_image(built[lab]), 1048576) if d["name"] == name)
        assert d["size"] == value(f"{key}.size") and value(f"{key}.mark") == "E5" and name[1:] == f"{value(f'{key}.name')}.{value(f'{key}.ext')}"
    gpt = disk.filesystems(disk.open_image(built["lab-fat32-lfn"]))["filesystems"]
    assert [f["offset"] for f in gpt if f["fs"]] == [value("u04.start_offset")] == [value("u04.start") * 512]
    assert not [f for f in disk.filesystems(disk.open_image(built["lab-fat-partition"]))["filesystems"] if f["fs"]]
    raw = built["lab-fat32-lfn"].read_bytes()
    assert raw.rfind(b"EFI PART") == value("u04.backup_offset") == len(raw) - 512 and value("u04.protective.lba") == 1
    head = raw[512:604]
    assert zlib.crc32(head[:16] + bytes(4) + head[20:]) == struct.unpack_from("<I", head, 16)[0] and value("u04.crc_primary") and value("u04.crc_backup")


def test_the_file_systems_agree_with_the_sleuth_kit(tmp_path):
    """observe_more.py reads FAT, NTFS and ext4 with struct. The Sleuth Kit must find the same content at the same places."""
    import hashlib

    import pytsk3
    v = observe.value
    built = {lab: labfactory.build(labfactory.load_recipe(lab), tmp_path) for lab in ("lab-fat-basic", "lab-ntfs-basic", "lab-ext4-basic")}  # once: Windows replaces no open file

    def runs(lab, path):
        fs = pytsk3.FS_Info(disk.open_image(built[lab][0]), offset=1048576)
        f = fs.open(path)
        return [1048576 + r.addr * fs.info.block_size for a in f if a.info.flags & pytsk3.TSK_FS_ATTR_NONRES for r in a][0], f.info.meta
    at, meta = runs("lab-fat-basic", "/DOCS/REPORT.PDF")
    assert (at, meta.size) == (v("u05.at"), v("u05.report.size"))
    assert runs("lab-fat-basic", "/LOGO.PNG")[0] == v("u05.logo.at")
    at, meta = runs("lab-ntfs-basic", "/CONTRACT.PDF")
    assert (at, meta.size) == (v("u07.contract.at"), v("u07.contract.size"))
    at, meta = runs("lab-ext4-basic", "/home/alice/todo.txt")
    assert (at, meta.addr, meta.size) == (v("u08.at"), v("u08.ino"), v("u08.inode.size"))
    gone = {d["name"]: d for d in disk.deleted_with_recoverability(disk.open_image(tmp_path / "lab-ntfs-basic.img"), 1048576)}
    assert set(gone) == {r["name"] for r in v("u07.table") if r["listed"]["en"] == "yes"} and "BUDGET.PDF" not in gone
    assert gone["HOLIDAY.JPG"]["inode"] == v("u07.files.photo.record") and gone["NOTES.TXT"]["blocks"] == 0
    img = disk.open_image(tmp_path / "lab-ext4-basic-v2.img")
    truth = built["lab-ext4-basic"][1]
    for f in truth["files"]:
        if f["deleted"]:
            g = v("u08.gone." + f["name"].split(".")[0])
            assert g["at"] == f["image_offset"] and hashlib.sha256(img.read(g["at"], g["size"])).hexdigest() == f["sha256"] and g["whole"]


def test_sectors_and_clusters_of_the_overwritten_files():
    """The engine counts sectors; the lesson counts clusters. Both must describe the same places."""
    for r in O["u09"]["rows"]:
        assert -(-r["sectors"] // O["u09"]["spc"]) == r["clusters"] and -(-r["reused_sectors"] // O["u09"]["spc"]) == r["reused"]
        assert r["clusters"] == -(-r["size"] // O["u09"]["room"]) and r["left"] == r["clusters"] - r["reused"]
    assert [(r["name"], r["clusters"], r["reused"], r["grade"], r["same"]) for r in O["u09"]["rows"]] == [("_ECRET.PDF", 6, 6, "C", False), ("_RIP1.JPG", 38, 14, "B", False), ("_EMO.TXT", 4, 0, "A", True)]


def test_the_traces_agree_with_the_parsers(tmp_path):
    """What units 12 to 14 show, against the parsers behind the Windows, Linux and browser screens."""
    from dfc.artifacts import browser, linux, windows
    from dfc.observe_more import utc
    v = observe.value
    at = lambda t: disk.open_image(labfactory.build(labfactory.load_recipe(t), tmp_path)[0])
    w = at("lab-windows-user")
    times = {t["path"].strip("/"): t for t in windows.si_fn_times(w, 1048576)}
    for r in v("u12.times"):
        assert [utc(times[r["name"]][k]["created"]) for k in ("si", "fn")] == [r["si"], r["fn"]]
    bin_ = next(f for f in disk.list_files(w, 1048576) if f["name"].startswith("$I"))
    rec = windows.recycle_i(disk.read_file(w, 1048576, bin_["inode"]))
    assert (rec["original_path"], rec["original_size"]) == (v("u12.bin_path"), v("u12.bin_size")) and (utc(rec["deleted"]) if isinstance(rec["deleted"], (int, float)) else str(rec["deleted"])[:19].replace("T", " ")) == v("u12.bin_when")
    chrome = browser.find_browser_dbs(w, 1048576)[0]
    assert [x["url"] for x in chrome["visits"]] == [x["url"] for x in v("u14.visits")] and [x["target"] for x in chrome["downloads"]] == [x["path"] for x in v("u14.downloads")]
    assert [utc(x["ts"]) for x in chrome["visits"]] == [x["utc"] for x in v("u14.visits")]
    fox = browser.find_browser_dbs(at("lab-linux-desktop"), 1048576)[0]
    assert [(x["url"], utc(x["ts"])) for x in fox["visits"]] == [(x["url"], x["utc"]) for x in v("u14.firefox")]
    r = linux.analyze(at("lab-linux-server"), 1048576)
    assert {a["user"] for a in r["accounts"] if str(a["uid"]) == "0"} == set(v("u13.zero")) and r["brute_force"][0]["ip"] == v("u13.ok_ip")


@pytest.mark.skipif(not engines.which("tshark"), reason="needs TShark")
def test_the_traffic_agrees_with_tshark(tmp_path):
    from dfc.labfactory.pcaps import PCAPS
    p = tmp_path / "leak.pcap"
    PCAPS["insider-leak"](p)
    _, out = network._tshark(p, "-Y", "http", "-T", "fields", "-e", "frame.number", "-e", "ip.src", "-e", "ip.dst", "-e", "http.request.method", "-e", "http.request.uri", "-e", "http.response.code", "-e", "http.content_length")
    seen = [r.split("\t") for r in out.splitlines()]
    assert len(seen) == len(O["leak"]["http"]) == 4
    for (n, src, dst, method, uri, code, length), f in zip(seen, O["leak"]["http"]):
        assert (int(n), src, dst, int(length or 0)) == (f["n"], f["src"], f["dst"], f["body"])
        assert f["line"].startswith(f"{method} {uri} " if method else f"HTTP/1.1 {code} ") and (f["http"] == "request") == bool(method)


# ---------------- the content is whole ----------------
def test_the_course_is_whole():
    assert academy.problems() == []
    stages = academy.course()[0]["stages"]
    assert [len(s["units"]) for s in stages] == [3, 5, 7, 3] and [u["id"] for s in stages for u in s["units"]] == [f"u{n:02}" for n in range(1, 19)]


def test_the_lessons_say_what_a_thing_is():
    """Figurative words that were found in lessons once and replaced: a format is no vessel, a hash no fingerprint."""
    for p in [*(academy.DIR / "units").glob("*.yaml"), *(config.CONTENT_DIR / "scenarios").glob("*.yaml")]:
        text = p.read_text(encoding="utf-8")
        assert not (m := re.search(r"그릇|지문|창고|발자국|열쇠|서랍|이름표|말해 주|마치 |\bcontainer\b|fingerprint|footprint", text)), (p.name, m)


def test_the_right_answer_is_not_always_at_the_same_place():
    at = Counter()
    for x in academy.course()[1].values():
        for k in x["checks"]:
            for v in k["variants"]:
                if v["type"] == "choice":
                    at[[o["id"] for o in v["options"]].index(v["answer"])] += 1
    assert len(at) == 4 and max(at.values()) <= sum(at.values()) / 2, at


def test_the_tools_a_lesson_opens_exist():
    known = set(re.findall(r'id: "(\w+)"', (config.ROOT / "frontend/src/areas.ts").read_text(encoding="utf-8")))
    for uid, x in academy.course()[1].items():
        for t in x["tools"]:
            _, where, name, *rest = t["route"].split("/")
            assert where in ("pro", "edu") and name in known and all(r in edu.content() for r in rest), (uid, t["route"])


def test_the_buttons_a_lesson_names_are_on_the_screens():
    screens = "".join(p.read_text(encoding="utf-8") for p in (config.ROOT / "frontend/src").rglob("*.tsx"))
    named = [(uid, n) for uid, x in academy.course()[1].items() for t in x["tools"] for lang, quoted in (("ko", "‘([^’]+)’"), ("en", "“([^”]+)”")) for n in re.findall(quoted, t["does"][lang])]
    assert len(named) >= 6 and not [n for n in named if f'"{n[1]}"' not in screens]


@pytest.mark.parametrize("spoil, says", [
    (lambda d: d["stages"][0].update(units=[]), "finished at once"),
    (lambda d: d["stages"][1]["units"][0].update(id="u01"), "used twice"),
    (lambda d: d["ranks"].pop(), "one rank more"),
])
def test_a_broken_order_is_found(tmp_path, monkeypatch, spoil, says):  # G14
    folder = Path(shutil.copytree(academy.DIR, tmp_path / "academy"))
    d = yaml.safe_load((folder / "course.yaml").read_text(encoding="utf-8"))
    spoil(d)
    (folder / "course.yaml").write_text(yaml.safe_dump(d, allow_unicode=True), encoding="utf-8")
    monkeypatch.setattr(academy, "DIR", folder)
    academy.course.cache_clear()
    try:
        assert any(says in p for p in academy.problems())
    finally:
        monkeypatch.undo()
        academy.course.cache_clear()


# ---------------- what opens, what counts ----------------
def test_g01_a_new_learner_starts_with_one_thing():
    s = c.get("/api/academy").json()
    assert s["rank"]["ko"] == "이병" and s["stage"] == {"id": "s1", "title": {"ko": "입문", "en": "Introduction"}, "units": 3, "done": 0}
    assert s["now"]["id"] == "u01" and s["now"]["state"] == "open" and not s["badge"] and s["promoted"] is None
    assert Counter(states().values()) == Counter(open=1, locked=len(READY) - 1, soon=18 - len(READY)) and READY == [f"u{n:02}" for n in range(1, len(READY) + 1)]


def test_g02_looking_and_guessing_do_not_count():
    unit("u01")
    c.post("/api/academy/units/u01/place", json={"step": 4, "predict": "p1", "say": "지운 사람은 모른다", "draft": {"a": ["k1"]}})
    c.post("/api/academy/units/u01/place", json={"predict": "p3"})
    s = c.get("/api/academy").json()
    assert s["stage"]["done"] == 0 and s["now"]["state"] == "doing" and s["now"]["step"] == 4
    assert unit("u01")["place"] == {"step": 4, "predict": "p1", "say": "지운 사람은 모른다", "draft": {"a": ["k1"]}}  # the first guess stays


def test_g03_what_is_right_stays_and_a_wrong_answer_points_at_the_place():
    assert solve("u01", "a")["ok"]
    first, second = send("u01", "b", "k1"), send("u01", "b", "k2")
    assert not first["ok"] and first["look"]["ko"] and first["mark"] is None and second["mark"] == {"block": "entry", "field": "attr"}
    assert "answer" not in first and "explain" not in first
    assert [q["passed"] for q in unit("u01")["checks"]] == [True, False] and states()["u02"] == "locked"
    assert solve("u01", "b")["finished"] and states()["u02"] == "open" and states()["u03"] == "locked"


def test_g03_the_right_part_of_numbers_is_kept_and_a_known_mistake_is_named():
    finish("u01", "u02", "u03")
    r = send("u04", "a", {"lba": "1", "at": "1,048,576"})
    assert not r["ok"] and r["parts"]["at"] == {"ok": True} and "보호 MBR" in r["parts"]["lba"]["say"]["ko"]
    assert send("u04", "a", {"lba": "0x800", "at": "1 048 576"})["ok"]


def test_g04_after_the_answer_was_shown_another_question_counts():
    first = unit("u01")["checks"][0]
    r = c.post("/api/academy/units/u01/reveal", json={"check": "a", "variant": first["id"]}).json()
    assert r["answer"] and r["explain"]
    send("u01", "a", right("u01", first["id"]), first["id"], status=409)
    q = unit("u01")["checks"][0]
    assert q["id"] != first["id"] and q["again"] and q["q"] != first["q"] and q["material"]["data"] and not q["passed"]
    assert solve("u01", "a")["ok"] and unit("u01")["checks"][0]["id"] == q["id"]
    # the last question keeps its answer, so the first one never comes back
    r = c.post("/api/academy/units/u01/reveal", json={"check": "a", "variant": q["id"]})
    assert r.status_code == 200 and unit("u01")["checks"][0]["passed"]  # solved already: looking changes nothing
    # pressed twice: the second one is about a question that is gone
    v = unit("u01")["checks"][1]["id"]
    assert [c.post("/api/academy/units/u01/reveal", json={"check": "b", "variant": v}).status_code for _ in "12"] == [200, 409]


def test_g04_no_question_counts_whose_answer_was_seen():
    for uid, x in academy.course()[1].items():
        for k in x["checks"]:
            if k.get("pick"):
                continue
            for v in k["variants"][:-1]:
                q = next(q for q in unit(uid)["checks"] if q["check"] == k["id"])
                assert q["id"] == v["id"] and not q["last"]
                assert c.post(f"/api/academy/units/{uid}/reveal", json={"check": k["id"], "variant": v["id"]}).status_code == 200
            last = k["variants"][-1]["id"]
            assert c.post(f"/api/academy/units/{uid}/reveal", json={"check": k["id"], "variant": last}).status_code == 409
            q = next(q for q in unit(uid)["checks"] if q["check"] == k["id"])
            assert q["id"] == last and q["last"]
            for v in k["variants"][:-1]:
                send(uid, k["id"], right(uid, v["id"]), v["id"], status=409)
            assert solve(uid, k["id"])["ok"]
        if x.get("report") == "submit":
            pick = next(k for k in x["checks"] if k.get("pick"))
            one, two = (v["id"] for v in pick["variants"])
            asked = lambda v: c.get(f"/api/academy/units/{uid}/question?check={pick['id']}&variant={v}").status_code
            assert asked(one) == asked(two) == 200 and asked("a1") == 409
            assert c.post(f"/api/academy/units/{uid}/reveal", json={"check": pick["id"], "variant": two}).status_code == 200  # the learner had chosen the second
            q = next(q for q in unit(uid)["checks"] if q["check"] == pick["id"])
            assert q["id"] == one and q["again"] and q["last"] and [x["id"] for x in q["choices"]] == [one] and asked(two) == 409
            send(uid, pick["id"], right(uid, two), two, status=409)
            assert c.post(f"/api/academy/units/{uid}/reveal", json={"check": pick["id"], "variant": one}).status_code == 409 and solve(uid, pick["id"])["ok"]
            hand_in()


def test_g03_the_right_half_of_a_pair_is_kept_and_the_other_says_where_to_look():
    finish(*[u for u in READY if u < "u17"])
    r = send("u17", "a", {"usb": "k2", "net": "k3"}, "a1")
    assert not r["ok"] and r["parts"]["usb"] == {"ok": True} and r["parts"]["net"]["say"]["ko"] and not r["parts"]["net"]["ok"] and "answer" not in r["parts"]["net"]
    assert send("u17", "a", {"usb": "k2", "net": "k1"}, "a1")["ok"]


def test_g06_the_course_ends_with_evidence_of_both_sources_and_a_report():
    finish(*[u for u in READY if u < "u17"])
    assert c.post("/api/academy/report", json={"saw": "x"}).status_code == 200  # unit 17 is open: a draft
    hand_in(409)
    finish("u17")
    assert c.post("/api/academy/report", json=REPORT).json()["finished"] is False
    for bad, part in (({"refs": ["e-usb", "e-time"]}, "net"), ({"refs": ["e-ask"]}, "usb"), ({"refs": ["e-usb", "e-ask", "e-log"]}, "foreign"), ({"saw": "  "}, "saw"), ({"unknown": ""}, "unknown")):
        r = hand_in(**bad)
        assert not r["ok"] and set(r["parts"]) == {part} and not c.get("/api/academy/report").json()["sent"], bad
    r = hand_in()
    assert r["ok"] and not r["finished"] and states()["u18"] != "done"  # the report alone does not finish the course
    solve("u18", "a"), solve("u18", "b")
    assert not c.get("/api/academy").json()["badge"]
    assert not send("u18", "c", {"saw": "k2", "not": "k1"}, "c1")["ok"]
    r = send("u18", "c", right("u18", "c2"), "c2")  # the other sample, chosen by the learner
    assert r["finished"] and r["promoted"]["badge"] and r["promoted"]["rank"]["ko"] == "병장" and r["promoted"]["next"] is None
    s = c.get("/api/academy").json()
    assert s["finished"] and s["badge"] and s["report"] and s["now"] is None and s["waiting"] is None
    assert [c.post("/api/academy/seen", json={"stage": "s4"}).json()["first"] for _ in "12"] == [True, False]
    assert not hand_in()["finished"] and db.one("SELECT COUNT(*) n FROM academy_done WHERE item='s4'")["n"] == 1


def test_g06_what_was_handed_in_is_not_changed_by_the_draft_and_a_review_is_no_grade():
    finish(*[u for u in READY if u < "u17"])
    assert c.post("/api/academy/report/review", json={"on": True}).status_code == 409
    finish("u17", "u18")
    before, sent = c.get("/api/academy").json(), c.get("/api/academy/report").json()
    assert c.post("/api/academy/report/review", json={"on": True}).json()["reviewed"] and c.get("/api/academy").json() == before
    c.post("/api/academy/report", json={"saw": "초안을 고침", "refs": []})
    r = c.get("/api/academy/report").json()
    assert r["texts"]["saw"] == "초안을 고침" and r["refs"] == [] and r["handed"] == sent["handed"] and r["sent"] == sent["sent"] and r["reviewed"]
    assert not hand_in(refs=[])["ok"] and c.get("/api/academy/report").json()["handed"] == sent["handed"]
    assert hand_in(saw="다시 냄")["ok"] and c.get("/api/academy/report").json()["reviewed"] is None  # nobody has read the new one


def test_two_windows_do_not_erase_what_the_other_one_wrote():
    """A window sends only the fields that were changed in it."""
    finish(*[u for u in READY if u < "u17"])
    c.post("/api/academy/report", json={"saw": "첫 창에서 씀"})
    c.post("/api/academy/report", json={"question": "둘째 창에서 씀"})
    assert {k: v for k, v in c.get("/api/academy/report").json()["texts"].items() if v} == {"saw": "첫 창에서 씀", "question": "둘째 창에서 씀"}
    place = lambda **b: c.post("/api/academy/units/u17/place", json=b).json()
    place(step=4, draft={"a1": {"usb": "k2"}}), place(step=2, draft={"b1": "k4"})
    assert unit("u17")["place"] == {"step": 4, "draft": {"a1": {"usb": "k2"}, "b1": "k4"}}


@pytest.mark.parametrize("uid,raw", [("u01", "{"), ("u01", "[]"), ("u01", '{"draft":42}'),
                                      ("report", '{"sent":1}'), ("report", '{"refs":[{}]}')])
def test_damaged_saved_work_stays_untouched(uid, raw):
    if uid == "report":
        finish(*[u for u in READY if u < "u17"])
    db.ex("INSERT INTO academy_place(who,course,unit,data,ts) VALUES(?,?,?,?,0)",
          (academy.WHO, academy.course()[0]["id"], uid, raw))
    path = "/api/academy/report" if uid == "report" else "/api/academy/units/u01/place"
    response = c.post(path, json={"say": "new", "saw": "new"})
    assert response.status_code == 409 and "left unchanged" in response.text
    assert db.one("SELECT data FROM academy_place WHERE unit=?", (uid,))["data"] == raw
    assert c.get("/api/cases").status_code == 200


def test_different_fields_from_simultaneous_tabs_are_merged():
    from concurrent.futures import ThreadPoolExecutor
    ready = threading.Barrier(6)

    def save(i):
        ready.wait(timeout=10)
        academy.save_place("u01", {"draft": {str(i): str(i)}})

    with ThreadPoolExecutor(6) as pool:
        list(pool.map(save, range(6)))
    assert unit("u01")["place"]["draft"] == {str(i): str(i) for i in range(6)}


def test_g06_the_first_guess_is_shown_beside_the_answer_of_today():
    c.post("/api/academy/units/u01/place", json={"predict": "p3"})
    finish(*[u for u in READY if u < "u18"])
    guess = next(o for o in academy.course()[1]["u01"]["predict"]["options"] if o["id"] == "p3")
    assert unit("u18")["first"]["answer"] == {k: guess[k] for k in ("ko", "en")}
    db.ex("DELETE FROM academy_place WHERE unit='u01'")
    assert unit("u18")["first"]["answer"] is None  # nothing is made up


def test_u16_the_order_of_two_records():
    """The hour of the photo depends on the zone; the modification on the stick comes first in every zone there is."""
    v = O["u16"]
    from datetime import datetime
    at = lambda s: datetime.fromisoformat(s)
    assert at(v["photo_utc"]) < at(v["visit"]) < at(v["photo"].replace(":", "-", 2)) and at(v["first"]) < at(v["usb_utc"]) < at(v["last"]) < at(v["ask"])
    assert [x["ts"] is None for x in v["case"]] == [False, False, True]


def test_the_clock_assumption_follows_the_claim_into_the_report():
    lessons = academy.course()[1]
    parts = next(b for b in lessons["u17"]["observe"] if b["id"] == "parts")
    retry = next(v for k in lessons["u18"]["checks"] for v in k["variants"] if v["id"] == "a2")
    for claim in (lessons["u16"]["compare"][1]["seen"], parts["rows"][1]["ex"], retry["fields"][0]):
        assert "두 시계" in claim["ko"] and "both clocks" in claim["en"]


def test_g05_the_last_check_of_the_stage_promotes_and_opens_one_unit():
    finish("u01", "u02")
    solve("u03", "a")
    assert c.get("/api/academy").json()["rank"]["ko"] == "이병" and states()["u04"] == "locked"
    r = solve("u03", "b")
    assert r["promoted"]["rank"]["ko"] == "일병" and r["promoted"]["next"]["id"] == "u04" and r["promoted"]["next"]["ready"]
    s = c.get("/api/academy").json()
    assert s["rank"]["ko"] == "일병" and s["stage"]["title"]["ko"] == "초급" and s["stage"]["done"] == 0 and s["now"]["id"] == "u04"
    assert states()["u04"] == "open" and "open" not in {k: v for k, v in states().items() if k != "u04"}.values()
    assert s["promoted"]["stage"] == "s1"  # until it was shown, once
    assert [c.post("/api/academy/seen", json={"stage": "s1"}).json()["first"] for _ in "12"] == [True, False]
    assert c.get("/api/academy").json()["promoted"] is None


@pytest.mark.parametrize("last, rank, after", [("u08", "상병", "u09"), ("u15", "병장", "u16")])
def test_g05_the_later_stages_promote_in_the_same_way(last, rank, after):
    if last not in READY:
        pytest.skip(f"{last} is not written yet")
    before = [u for u in READY if u < last]
    finish(*before)
    old = c.get("/api/academy").json()["rank"]["ko"]
    solve(last, "a")
    assert c.get("/api/academy").json()["rank"]["ko"] == old != rank and states()[after] in ("locked", "soon")
    r = solve(last, "b")
    assert r["promoted"]["rank"]["ko"] == rank and r["promoted"]["next"]["id"] == after and states()[after] in ("open", "soon")


def test_units_that_are_not_written_yet_never_finish_a_stage():
    finish(*READY)
    s = c.get("/api/academy").json()
    stages = academy.course()[0]["stages"]
    whole = [x for x in stages if all(u["id"] in READY for u in x["units"])]
    assert s["rank"]["ko"] == ["이병", "일병", "상병", "병장", "병장"][len(whole)] and s["badge"] == (len(whole) == 4)
    if len(READY) < 18:
        after = f"u{len(READY) + 1:02}"
        assert s["now"] is None and s["waiting"]["id"] == after and unit(after)["state"] == "soon"


def test_g07_going_over_a_finished_unit_changes_nothing():
    finish("u01")
    r = send("u01", "b", "k1")
    assert not r["ok"] and r["look"] and states()["u01"] == "done" and unit("u01")["checks"][1]["passed"] and c.get("/api/academy").json()["now"]["id"] == "u02"
    c.post("/api/academy/units/u01/place", json={"step": 1})
    assert c.get("/api/academy").json()["now"]["id"] == "u02"


def test_g08_a_locked_unit_shows_no_lesson_and_takes_no_answer():
    r = unit("u03")
    assert r["state"] == "locked" and r["now"]["id"] == "u01" and r["after"]["id"] == "u02"
    assert set(r) == {"unit", "state", "now", "after"}
    send("u03", "a", {"size": "512", "at": "1127936"}, "a1", status=409)
    for path, body in (("reveal", {"check": "a", "variant": "a1"}), ("place", {"step": 2}), ("lab", {})):
        assert c.post(f"/api/academy/units/u03/{path}", json=body).status_code == 409
    assert c.get("/api/academy/units/nothing").status_code == 404
    everywhere = json.dumps([c.get(p).json() for p in ("/api/edu/content", "/api/academy", "/api/academy/map")], ensure_ascii=False)
    for x in academy.course()[1].values():
        assert x["why"]["ko"] not in everywhere and x["checks"][0]["variants"][0]["q"]["ko"] not in everywhere


def test_no_answer_leaves_the_server_before_it_is_earned():
    for uid in READY:
        x, seen = academy.course()[1][uid], unit(uid)
        open_checks = [q for q in seen["checks"] if not q["passed"]]
        assert len(open_checks) == len(x["checks"])
        assert all("explain" not in q for q in open_checks)
        text = json.dumps(open_checks)
        assert not re.search(r'"(answer|traps|look|mark|wrong)":', text)
        for k in x["checks"]:
            hidden = [v for v in k["variants"] if v["id"] not in {q["id"] for q in seen["checks"]}]
            assert hidden and all(v["q"]["en"] not in json.dumps(seen, ensure_ascii=False) for v in hidden)
        finish(uid)


def test_looking_together_shows_values_and_no_lesson():
    """For a class: what was read, for every unit and whatever the progress, without explanations, questions or hints."""
    listed = c.get("/api/academy/together").json()["units"]
    assert [u["id"] for u in listed] == READY
    before = c.get("/api/academy").json()
    for uid in READY:
        x, text = academy.course()[1][uid], c.get(f"/api/academy/together?unit={uid}").text
        d = json.loads(text)
        assert (d["blocks"] or uid == "u17" and d["tools"]) and all(b["data"] if "data" in b else b["tabs"] for b in d["blocks"]) and "note" not in re.findall(r'"(\w+)":', text)
        for k in x["checks"]:
            for q in k["variants"]:
                assert json.dumps(q["q"]["en"])[1:-1] not in text and json.dumps(q["explain"]["en"])[1:-1] not in text
        assert json.dumps(x["why"]["en"])[1:-1] not in text
    assert c.get("/api/academy").json() == before and c.get("/api/academy/together?unit=u99").status_code == 404


def test_there_is_a_place_to_rest_after_unit_11():
    if "u11" not in READY:
        pytest.skip("not written yet")
    finish(*[u for u in READY if u <= "u11"])
    s = c.get("/api/academy").json()
    assert "쉬어도" in s["before"]["rest"]["ko"] and unit("u11")["rest"] and s["rank"]["ko"] == "상병" and not unit("u10")["rest"]
    parts = next(x for x in c.get("/api/academy/map").json()["stages"] if x["id"] == "s3")["parts"]
    assert [p["title"]["ko"] for p in parts] == ["복구 검증", "기록 판독"]


def test_g09_other_exercises_do_not_open_lessons():
    st = c.post("/api/edu/practice/p-partition/start").json()
    assert c.post("/api/edu/practice/p-partition/grade", json={"start_lba": 2048, "case_id": st["case_id"]}).json()["score"] == 1.0
    c.post("/api/edu/assessment/grade", json={"answers": {q["id"]: q.get("answer", 0) for q in edu.by_kind("assessment") if q["type"] == "mcq"}})
    assert Counter(states().values())["done"] == 0 and c.get("/api/academy").json()["rank"]["ko"] == "이병"
    finish("u01")
    assert not any(r["item"].startswith("u0") for r in c.get("/api/edu/progress").json()["items"])  # nor the other way round


def test_g10_g16_a_broken_course_stops_nothing_else(monkeypatch, tmp_path):
    monkeypatch.setattr(academy, "DIR", tmp_path)
    academy.course.cache_clear()
    try:
        assert c.get("/api/academy").status_code == 503 and c.get("/api/academy/units/u01").status_code == 503
        cid = c.post("/api/cases", json={"name": "진도 없이"}).json()["id"]
        st = c.post("/api/edu/practice/p-deleted-basic/start").json()
        assert c.get(f"/api/cases/{cid}").status_code == 200 and c.get(f"/api/evidence/{st['evidence_id']}/deleted?offset=1048576").json()
        assert c.get("/api/edu/content?kind=easy").json() and c.get("/api/edu/progress").status_code == 200
    finally:
        monkeypatch.undo()
        academy.course.cache_clear()


def test_the_tools_do_not_know_the_course():
    """Nothing outside the academy asks it for permission."""
    for p in (config.ROOT / "backend" / "dfc").rglob("*.py"):
        if p.name not in ("academy.py", "api.py", "__main__.py"):
            assert not re.search(r"^\s*(from|import) .*\bacademy\b", p.read_text(encoding="utf-8"), re.M), p.name
    text = (config.ROOT / "backend/dfc/api.py").read_text(encoding="utf-8")
    assert set(re.findall(r"academy\.(\w+)", text)) == {"Unknown", "Refused", "summary", "overview", "together", "seen", "view", "submit", "reveal", "save_place", "start_lab", "report", "save_report", "review", "question"}


def test_g11_two_windows_at_once_count_once():
    finish("u01", "u02")
    solve("u03", "a")
    v = unit("u03")["checks"][1]["id"]
    got = []
    go = threading.Barrier(6)

    def one():
        go.wait()
        got.append(academy.submit("u03", "b", v, right("u03", v)))
        db.conn().close()
        db._local.c = None
    many = [threading.Thread(target=one) for _ in range(6)]
    [t.start() for t in many]
    [t.join() for t in many]
    assert len(got) == 6 and all(r["ok"] for r in got) and sum(r["finished"] for r in got) == 1 == sum(r["promoted"] is not None for r in got)
    assert db.one("SELECT COUNT(*) n FROM academy_done")["n"] == 4  # three units and the stage
    again = send("u03", "b", right("u03", v), v)  # the answer got lost on the way and is sent once more
    assert again["ok"] and not again["finished"] and again["promoted"] is None


def test_g11_what_could_not_be_saved_does_not_count(monkeypatch):
    finish("u01", "u02")
    solve("u03", "a")
    db.conn().execute("CREATE TEMP TRIGGER full BEFORE INSERT ON main.academy_done WHEN NEW.item='s1' BEGIN SELECT RAISE(ABORT, 'disk full'); END")
    try:
        with pytest.raises(Exception, match="disk full"):
            academy.submit("u03", "b", "b1", right("u03", "b1"))
    finally:
        db.conn().execute("DROP TRIGGER full")
    assert not unit("u03")["checks"][1]["passed"] and states()["u03"] != "done" and states()["u04"] == "locked"
    assert solve("u03", "b")["promoted"]


def test_g12_the_training_case_is_found_by_its_id():
    r = c.post("/api/academy/units/u01/lab").json()
    assert c.post("/api/academy/units/u01/lab").json() == r and unit("u01")["case"] == r  # pressed twice: one case
    c.post("/api/cases", json={"name": "[아카데미] 01 조사와 복구"})  # the same name, somebody else's case
    assert unit("u01")["case"] == r
    case = c.get(f"/api/cases/{r['case_id']}").json()
    assert case["kind"] == "training" and json.loads(case["description"])["academy"] == "u01"


def test_g13_reading_the_example_is_enough_but_is_not_called_practice():
    finish("u01")
    assert unit("u02")["practice"]["done"] is False
    finish("u02")
    assert unit("u02")["practice"]["done"] is False and states()["u02"] == "done"
    r = c.post("/api/academy/units/u02/lab").json()
    for j in c.get(f"/api/cases/{r['case_id']}").json()["jobs"]:
        jobs.wait(j["id"])
    assert unit("u02")["practice"]["done"] is False  # hashing at registration is not the learner's work
    assert jobs.wait(c.post(f"/api/evidence/{r['evidence_id']}/verify").json()["job"])["status"] == "done"
    assert unit("u02")["practice"]["done"] is True


def test_opening_lessons_makes_no_case_and_no_job():
    n = lambda: [db.one(f"SELECT COUNT(*) n FROM {t}")["n"] for t in ("cases", "evidence", "jobs")]
    before = n()
    finish(*READY)
    [unit(u) for u in READY]
    c.get("/api/academy"), c.get("/api/academy/map")
    assert n() == before


def test_g14_a_unit_added_later_takes_no_rank_away(monkeypatch):
    finish("u01", "u02", "u03")
    c0, lessons = academy.course()
    more = copy.deepcopy(c0)
    more["stages"][0]["units"].insert(1, {**more["stages"][0]["units"][1], "id": "u99", "title": {"ko": "새 단원", "en": "New unit"}})
    for n, u in enumerate((u for s in more["stages"] for u in s["units"]), 1):
        u["no"] = n
    monkeypatch.setattr(academy, "course", lambda: (more, {**lessons, "u99": lessons["u02"]}))
    assert academy.summary()["rank"]["ko"] == "일병"
    now = {u["id"]: u["state"] for s in academy.overview()["stages"] for u in s["units"]}
    assert now["u99"] == "open" and now["u02"] == now["u03"] == "done" and now["u04"] == "open"


def test_g14_an_older_data_folder_gets_the_new_tables(tmp_path):
    """The tables of 0.6.0 with a result in them; opened by this version, twice."""
    import sqlite3
    import subprocess
    old = tmp_path / "dfc.sqlite3"
    with sqlite3.connect(old) as x:
        x.executescript(db.SCHEMA.partition("CREATE TABLE IF NOT EXISTS academy_checks")[0])
        x.execute("INSERT INTO progress(item, kind, score, max_score, detail, ts) VALUES('p-carving', 'practice', 1, 1, '{}', 5)")
    x.close()
    code = "from dfc import academy, edu; print(edu.progress_summary()['items'][0]['item'], academy.summary()['stage']['done'])"
    for _ in "12":
        r = subprocess.run([sys.executable, "-c", code], cwd=config.ROOT / "backend", env={**__import__("os").environ, "DFC_DATA_DIR": str(tmp_path)}, capture_output=True, text=True)
        assert r.stdout.split() == ["p-carving", "0"], r.stderr[-500:]


def test_g15_a_hundred_units_send_no_more_than_the_page_needs(tmp_path, monkeypatch):
    """The catalogue of scripts/bench/academy.py: valid, one step on the first screen, no lesson sent that was not opened."""
    import runpy
    small = len(c.get("/api/academy").content)
    grown = runpy.run_path(str(config.ROOT / "scripts/bench/academy.py"))["grow"](tmp_path / "content", 100)
    monkeypatch.setattr(academy, "DIR", grown / "academy")
    academy.course.cache_clear()
    try:
        assert academy.problems() == []
        first, whole = c.get("/api/academy"), c.get("/api/academy/map")
        assert len(first.content) <= small + 20 and first.json()["now"]["id"] == "u01"  # the first screen does not grow
        m = whole.json()
        assert m["total"] == 100 and [s["state"] for s in m["stages"]] == ["open", "locked", "locked", "locked"] and len(whole.content) < 60_000
        everything = first.text + whole.text
        assert not any(json.dumps(x["why"]["ko"], ensure_ascii=False)[1:-1] in everything for x in academy.course()[1].values())
        assert Counter(states().values()) == Counter(open=1, locked=99)
        n = [db.one(f"SELECT COUNT(*) n FROM {t}")["n"] for t in ("cases", "evidence", "jobs")]
        order = [u["id"] for s in m["stages"] for u in s["units"]]
        finish(*order)  # from the first unit to the badge
        assert [db.one(f"SELECT COUNT(*) n FROM {t}")["n"] for t in ("cases", "evidence", "jobs")] == n
        s = c.get("/api/academy").json()
        assert s["badge"] and s["finished"] and len(c.get("/api/academy").content) < 4_000
    finally:
        monkeypatch.undo()
        academy.course.cache_clear()
