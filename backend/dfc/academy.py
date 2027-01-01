"""The course of the academy: its order, what is open, and the only place where a unit or a stage is counted as finished.

It locks lessons and nothing else: no other module asks it anything, so every tool works the same when a file of the course is broken.
The lessons are not part of edu.content(), whose endpoints show everything they hold. This program is open source; the locks guide a
learner, they do not keep an answer secret."""
import json
import re
import threading
import time
from functools import lru_cache

import yaml

from . import config, db, edu, jobs, labfactory, observe, services

DIR = config.CONTENT_DIR / "academy"
WHO = "local"  # one learner per installation; the column is there for programs that know their users
OPTION = ("id", "ko", "en")
READ = getattr(yaml, "CSafeLoader", yaml.SafeLoader)  # the same rules, several times as fast: 100 lessons are read at once
DATA = ("hex", "tabs", "copies", "address", "table", "cells", "map", "chain", "clock")  # blocks that only show what was read


class Refused(Exception):
    """The request does not fit the learner's present state (a locked unit, an outdated page)."""


class Unknown(Exception):
    """No unit or check of that name."""


@lru_cache(maxsize=1)
def course():
    """(course, {unit id: lesson}); a unit without a file has no lesson yet."""
    c = yaml.load((DIR / "course.yaml").read_text(encoding="utf-8"), READ)
    n = 0
    for s in c["stages"]:
        for u in s["units"]:
            n += 1
            u.update(no=n, stage=s["id"])
    lessons = {p.stem: observe.fill(yaml.load(p.read_text(encoding="utf-8"), READ)) for p in sorted((DIR / "units").glob("*.yaml"))}
    return c, lessons


def _units():
    return [u for s in course()[0]["stages"] for u in s["units"]]


def _unit(uid):
    return next((u for u in _units() if u["id"] == uid), None)


# ---------------- what is finished, what is open ----------------
def _done():
    return {r["item"] for r in db.q("SELECT item FROM academy_done WHERE who=? AND course=?", (WHO, course()[0]["id"]))}


def _stage_done(s, done):
    """Recorded once and kept: a unit that is added to the stage later does not take a rank away."""
    return s["id"] in done or bool(s["units"]) and all(u["id"] in done for u in s["units"])


def _state(uid, done, begun=()):
    """done, soon (no lesson yet), locked, doing or open."""
    if uid in done:
        return "done"
    stages = course()[0]["stages"]
    i = next(i for i, s in enumerate(stages) if any(u["id"] == uid for u in s["units"]))
    ids = [u["id"] for u in stages[i]["units"]]
    k = ids.index(uid)
    before = ids[k - 1] in done if k else i == 0 or _stage_done(stages[i - 1], done)
    if uid not in course()[1]:
        return "soon"
    return "locked" if not before else "doing" if uid in begun else "open"


def _begun():
    return {r["unit"] for r in db.q("SELECT unit FROM academy_place WHERE who=? AND course=? AND unit!='report'", (WHO, course()[0]["id"]))}


def _current(done):
    """The first unit that is not finished. None when it has no lesson yet, or when everything is finished."""
    return next((u for u in _units() if _state(u["id"], done) in ("open", "doing")), None)


def _name(u):
    return {k: u[k] for k in ("id", "no", "title", "stage")} if u else None


def _rank(done):
    c = course()[0]
    n = 0
    while n < len(c["stages"]) and _stage_done(c["stages"][n], done):
        n += 1
    return c["ranks"][n], n


def summary():
    """The first screen: the rank, the stage and one thing to do."""
    c, lessons = course()
    done, begun = _done(), _begun()
    rank, n = _rank(done)
    now = _current(done)
    stage = c["stages"][min(n, len(c["stages"]) - 1)]
    finished = [u for u in _units() if u["id"] in done]
    before = next((u for u in reversed(finished) if u["id"] in lessons and (not now or u["no"] < now["no"])), None)
    out = {"title": c["title"], "rank": rank, "badge": n == len(c["stages"]), "finished": n == len(c["stages"]),
           "stage": {"id": stage["id"], "title": stage["title"], "units": len(stage["units"]), "done": sum(u["id"] in done for u in stage["units"])},
           "now": None, "waiting": None, "before": {**_name(before), "bridge": lessons[before["id"]]["bridge"], "rest": before.get("rest")} if before else None, "promoted": _news()}
    if now:
        out["now"] = {**_name(now), "goal": now["goal"], "question": lessons[now["id"]]["question"], "state": _state(now["id"], done, begun), "step": _place(now["id"]).get("step", 0)}
    out["report"] = bool(_report().get("sent"))
    if not now and not out["finished"]:
        out["waiting"] = _name(next(u for u in _units() if u["id"] not in done))
    return out


def _news():
    """A finished stage that has not been shown yet."""
    c = course()[0]
    r = db.one("SELECT item FROM academy_done WHERE who=? AND course=? AND seen=0 AND item IN (%s) ORDER BY ts DESC LIMIT 1" % ",".join("?" * len(c["stages"])),
               (WHO, c["id"], *[s["id"] for s in c["stages"]]))
    if not r:
        return None
    i = next(i for i, s in enumerate(c["stages"]) if s["id"] == r["item"])
    after = c["stages"][i + 1]["units"][0] if i + 1 < len(c["stages"]) else None
    return {"stage": r["item"], "title": c["stages"][i]["title"], "reward": c["stages"][i]["reward"], "rank": c["ranks"][i + 1], "badge": i + 1 == len(c["stages"]),
            "next": {**_name(after), "ready": after["id"] in course()[1]} if after else None}


def seen(stage):
    """The promotion was shown. True only for the first one who says so."""
    with db.conn() as c:
        return {"first": c.execute("UPDATE academy_done SET seen=1 WHERE who=? AND course=? AND item=? AND seen=0", (WHO, course()[0]["id"], stage)).rowcount == 1}


def overview():
    """The map: every stage with the titles of its units, no lesson text."""
    c = course()[0]
    done, begun = _done(), _begun()
    out = []
    for i, s in enumerate(c["stages"]):
        units = [{**_name(u), "part": u["part"], "goal": u["goal"], "state": _state(u["id"], done, begun), "practice": _practised(u["id"])} for u in s["units"]]
        opened = i == 0 or _stage_done(c["stages"][i - 1], done)
        out.append({"id": s["id"], "title": s["title"], "can": s["can"], "rank": c["ranks"][i], "state": "done" if _stage_done(s, done) else "open" if opened else "locked",
                    "after": None if opened else _name(c["stages"][i - 1]["units"][-1]), "units": units, "done": sum(u["state"] == "done" for u in units),
                    "parts": [{"part": p, "title": c["parts"][p]} for p in dict.fromkeys(u["part"] for u in s["units"])]})
    return {"title": c["title"], "stages": out, "now": _name(_current(done)), "total": sum(len(s["units"]) for s in out), "done": sum(s["done"] for s in out)}


# ---------------- one unit ----------------
def _rows(uid):
    return {r["item"]: r for r in db.q("SELECT * FROM academy_checks WHERE who=? AND course=? AND unit=?", (WHO, course()[0]["id"], uid))}


def _variant(check, row):
    """The question to answer now. Once its answer was shown, the next one has to be solved; the last one never shows its answer, so
    no question counts whose answer the learner has seen."""
    if row and row["passed"]:
        v = next((v for v in check["variants"] if v["id"] == row["variant"]), None)
        if v:
            return v
    if check.get("pick"):  # the learner chooses the sample; one whose answer was shown is no longer a choice
        return next(v for v in check["variants"] if not (row and row["reveals"] and v["id"] == row["variant"]))
    return check["variants"][min(row["reveals"] if row else 0, len(check["variants"]) - 1)]


def _allowed(check, row, v):
    """Whether this question can be answered now."""
    if check.get("pick"):
        return not (row and row["reveals"] and v["id"] == row["variant"])
    return v is _variant(check, row)


def _block(b):
    """A block of a lesson with the observed values it names, instead of their name."""
    out = {k: v for k, v in b.items() if k not in ("src", "rows") or b.get("type") in ("lines", "chain")}
    if b.get("type") == "table" and "rows" in b:  # a summary written by the author, not a reading
        out.update(data=b["rows"], written=True)
    if "src" in b:
        out["data"] = observe.value(b["src"])
    if "tabs" in b:
        out["tabs"] = [_block(t) for t in b["tabs"]]
    return out


def _question(check, row, v=None):
    """What the browser may know of a question: neither the answer nor the hints that would give it away."""
    v = v or _variant(check, row)
    out = {"check": check["id"], "id": v["id"], "type": v["type"], "q": v["q"], "passed": bool(row and row["passed"]), "attempts": row["attempts"] if row else 0,
           "again": bool(row and row["reveals"] and not row["passed"]), "last": bool(row and row["reveals"]) if check.get("pick") else v is check["variants"][-1]}
    if check.get("pick") and not out["passed"]:
        out["choices"] = [{"id": x["id"], "name": x["name"]} for x in check["variants"] if _allowed(check, row, x)]
    if "material" in v:
        out["material"] = _block(v["material"])
    if "options" in v:
        out["options"] = [{k: o[k] for k in OPTION} for o in v["options"]]
    if "fields" in v:
        out["fields"] = [{k: f[k] for k in (*OPTION, "unit") if k in f} | ({"options": [{k: o[k] for k in OPTION} for o in f["options"]]} if "options" in f else {}) for f in v["fields"]]
    if out["passed"]:
        out["explain"] = v["explain"]
    return out


SHOWN = ("id", "rev", "question", "task", "outcome", "why", "predict", "compare", "mistake", "say", "bridge", "sources", "lab")


def view(uid):
    """A unit. A locked one comes without its lesson, but says what opens it."""
    u = _unit(uid)
    if not u:
        raise Unknown(uid)
    done = _done()
    state = _state(uid, done, _begun())
    order = _units()
    out = {"unit": _name(u), "state": state, "now": _name(_current(done)), "after": _name(order[u["no"] - 2]) if u["no"] > 1 else None}
    if state in ("locked", "soon"):
        return out
    x = course()[1][uid]
    follow = order[u["no"]] if u["no"] < len(order) else None
    known = edu.content()
    out.update({k: x[k] for k in SHOWN if k in x})
    out.update(observe=[_block(b) for b in x["observe"]], place=_place(uid),
               report=x.get("report"), first=_first(x),
               tools=[{**{k: t[k] for k in ("route", "ko", "en", "does")}} for t in x.get("tools", [])],
               checks=[_question(c, _rows(uid).get(c["id"])) for c in x["checks"]],
               links=[{"id": i, "kind": known[i]["kind"], "title": known[i].get("title")} for i in x.get("links", [])],
               practice={**x["practice"], "done": _practised(uid)} if "practice" in x else None, case=_case(uid),
               next={**_name(follow), "state": _state(follow["id"], done)} if follow else None, rest=u.get("rest"))
    return out


# ---------------- looking together in class ----------------
def together(uid=None):
    """For a class whose learners are at different units: what was read in the samples and the tools to look with, for every unit. The
    lesson, its questions and its hints stay where they are, and nothing here counts."""
    c, lessons = course()
    if uid is None:
        return {"units": [{**_name(u), "question": lessons[u["id"]]["question"]} for u in _units() if u["id"] in lessons]}
    if uid not in lessons:
        raise Unknown(uid)
    x = lessons[uid]
    bare = lambda b: {k: v for k, v in b.items() if k not in ("note", "does")} | ({"tabs": [bare(t) for t in b["tabs"]]} if "tabs" in b else {})  # noqa: E731
    return {"unit": _name(_unit(uid)), "question": x["question"], "blocks": [bare(_block(b)) for b in x["observe"] if b["type"] in DATA and "rows" not in b],
            "tools": [{k: t[k] for k in ("route", "ko", "en")} for t in x.get("tools", [])]}


def _first(x):
    """What the learner expected in an earlier unit, to be shown next to the answer of today."""
    if "first" not in x:
        return None
    then = course()[1][x["first"]]["predict"]
    return {"q": then["q"], "answer": next(({k: o[k] for k in ("ko", "en")} for o in then["options"] if o["id"] == _place(x["first"]).get("predict")), None)}


def _open(uid):
    if not _unit(uid):
        raise Unknown(uid)
    if _state(uid, _done()) in ("locked", "soon"):
        raise Refused("아직 열리지 않은 단원입니다 / this unit is not open yet")
    return course()[1][uid]


# ---------------- the two questions of a unit ----------------
def number(text):
    """1048576, 1,048,576 and 0x100000 are the same number; anything else is None."""
    t = re.sub(r"[\s,_]", "", str(text)).lower()
    return int(t, 16) if re.fullmatch(r"0x[0-9a-f]{1,16}", t) else int(t) if re.fullmatch(r"[0-9]{1,20}", t) else None


def grade(v, answer):
    """{"ok", "parts"}: parts names what is right already and what a wrong value most likely is."""
    if v["type"] == "choice":
        return {"ok": answer == v["answer"], "parts": {}}
    if v["type"] == "multi":
        given = answer if isinstance(answer, list) else []
        return {"ok": sorted(map(str, given)) == sorted(v["answer"]), "parts": {}}  # one wrong line among the right ones is wrong
    parts = {}
    if v["type"] == "pair":  # two choices that belong together: what is right stays, the other one says where to look
        for f in v["fields"]:
            ok = isinstance(answer, dict) and answer.get(f["id"]) == f["answer"]
            parts[f["id"]] = {"ok": ok} if ok else {"ok": False, "say": f["look"]}
        return {"ok": all(p["ok"] for p in parts.values()), "parts": parts}
    for f in v["fields"]:
        n = number((answer if isinstance(answer, dict) else {}).get(f["id"], ""))
        say = {"ko": "십진수나 0x로 시작하는 16진수로 적으세요.", "en": "Write a decimal number, or a hexadecimal one starting with 0x."} if n is None else \
            next((t["say"] for t in f.get("traps", []) if int(t["value"]) == n), None)
        parts[f["id"]] = {"ok": n == int(f["answer"]), **({"say": say} if say and n != int(f["answer"]) else {})}
    return {"ok": all(p["ok"] for p in parts.values()), "parts": parts}


def _check_of(uid, item):
    c = next((c for c in _open(uid)["checks"] if c["id"] == item), None)
    if not c:
        raise Unknown(item)
    return c


STALE = "문제가 바뀌었습니다. 화면을 새로 읽습니다 / the question has changed, reading the page again"


def _touch(c, uid, item, **new):
    """Write one check of the learner inside the running transaction."""
    key = (WHO, course()[0]["id"], uid, item)
    c.execute("INSERT OR IGNORE INTO academy_checks(who, course, unit, item) VALUES(?,?,?,?)", key)
    c.execute(f"UPDATE academy_checks SET {', '.join(f'{k}=?' for k in new)} WHERE who=? AND course=? AND unit=? AND item=?", (*new.values(), *key))


def question(uid, item, variant):
    """Another sample of a check that lets the learner choose one."""
    check, row = _check_of(uid, item), _rows(uid).get(item)
    v = next((v for v in check["variants"] if v["id"] == variant), None)
    if not check.get("pick") or not v or not _allowed(check, row, v):
        raise Refused(STALE)
    return _question(check, row, v)


def _finish(c, uid, done):
    """Inside the running transaction: the unit is finished when all its checks are solved and, where it asks for one, the report was handed
    in. The stage is written with its last unit."""
    x, cid, now = course()[1][uid], course()[0]["id"], time.time()
    if not all(r and r["passed"] for r in map(_rows(uid).get, (k["id"] for k in x["checks"]))) or x.get("report") == "submit" and not _report().get("sent"):
        return False
    stage = next(s for s in course()[0]["stages"] if s["id"] == _unit(uid)["stage"])
    c.execute("INSERT OR IGNORE INTO academy_done(who, course, item, rev, ts) VALUES(?,?,?,?,?)", (WHO, cid, uid, x["rev"], now))
    if all(u["id"] in done | {uid} for u in stage["units"]):
        c.execute("INSERT OR IGNORE INTO academy_done(who, course, item, rev, ts) VALUES(?,?,?,?,?)", (WHO, cid, stage["id"], course()[0]["rev"], now))
    return True


def submit(uid, item, variant, answer):
    """Grade an answer. The last check, the unit and the stage are written together or not at all; sent again, nothing changes."""
    check = _check_of(uid, item)
    v = next((v for v in check["variants"] if v["id"] == variant), None)
    if not v:
        raise Refused(STALE)
    result = grade(v, answer)
    rev, now = course()[1][uid]["rev"], time.time()
    finished = False
    with db.conn() as c:
        c.execute("BEGIN IMMEDIATE")  # two windows, one after the other
        row, done = _rows(uid).get(item), _done()
        if not (row and row["passed"]) and uid not in done:
            if not _allowed(check, row, v):
                raise Refused(STALE)
            if result["ok"]:
                _touch(c, uid, item, passed=now, variant=variant, rev=rev)
                finished = _finish(c, uid, done)
            else:
                _touch(c, uid, item, attempts=(row["attempts"] if row else 0) + 1)
    out = {"ok": result["ok"], "parts": result["parts"], "finished": finished, "promoted": _news() if finished else None}
    if result["ok"]:
        out["explain"] = v["explain"]
    else:
        tries = (row["attempts"] if row else 0) + 1
        out.update(look=v["look"], attempts=tries, mark=v["mark"] if tries > 1 else None)  # the second hint shows the very line
    return out


def reveal(uid, item, variant):
    """Show the answer. The question that was given away no longer counts; the next one asks for something else."""
    check = _check_of(uid, item)
    v = next((v for v in check["variants"] if v["id"] == variant), None)
    if not v:
        raise Refused(STALE)
    with db.conn() as c:
        c.execute("BEGIN IMMEDIATE")
        row = _rows(uid).get(item)
        if not (row and row["passed"]) and uid not in _done():
            if not _allowed(check, row, v):
                raise Refused(STALE)
            if row and row["reveals"] if check.get("pick") else v is check["variants"][-1]:
                raise Refused("이 문제의 답은 보여 주지 않습니다. 도움말의 자리를 다시 보세요 / the answer of this question is not shown, look at the place of the hint again")
            _touch(c, uid, item, reveals=(row["reveals"] if row else 0) + 1, **({"variant": variant} if check.get("pick") else {}))
    names = {o["id"]: {"ko": o["ko"], "en": o["en"]} for o in v.get("options", [])}
    if v["type"] == "pair":
        right = [{k: f"{f[k]}: {next(o[k] for o in f['options'] if o['id'] == f['answer'])}" for k in ("ko", "en")} for f in v["fields"]]
        return {"answer": right, "explain": v["explain"]}
    right = [names[i] for i in ([v["answer"]] if v["type"] == "choice" else v["answer"])] if names else \
        [{"ko": f"{f['ko']}: {int(f['answer']):,}", "en": f"{f['en']}: {int(f['answer']):,}"} for f in v["fields"]]
    return {"answer": right, "explain": v["explain"]}


# ---------------- the report ----------------
TEXTS = ("question", "tool", "saw", "means", "other", "unknown", "next")  # what the learner writes; nobody but a person can judge it
NEEDED = ("saw", "unknown")


def _report():
    return _place("report")


def _keep_report(c, data):
    c.execute("INSERT INTO academy_place(who, course, unit, data, ts) VALUES(?,?,'report',?,?) ON CONFLICT(who, course, unit) DO UPDATE SET data=excluded.data, ts=excluded.ts",
              (WHO, course()[0]["id"], json.dumps(data, ensure_ascii=False), time.time()))


def report():
    """The learner's own report with the evidence it can point at. What was checked by the program and what only a person can judge are kept apart."""
    x = course()[1].get("u18", {})
    r = _report()
    return {"fields": course()[0].get("report", []), "evidence": [{k: e[k] for k in OPTION} for e in x.get("evidence", [])], "texts": {k: r.get(k, "") for k in TEXTS}, "refs": r.get("refs", []),
            "handed": r.get("handed"), "sent": r.get("sent"), "reviewed": r.get("reviewed"), "open": _state("u17", _done()) in ("open", "doing", "done")}


def save_report(body, send=False):
    """Keep the draft of unit 17, or hand it in with unit 18. Handing in checks only what can be checked: the two sources of this case are
    cited, nothing of another case is, and the observation and the limit are written. Whether the reasoning holds is for a person."""
    lesson = _open("u18" if send else "u17")
    known = {e["id"]: e for e in course()[1].get("u18", {}).get("evidence", [])}
    with db.conn() as c:
        c.execute("BEGIN IMMEDIATE")
        r, done = _report(), _done()
        r.update({k: str(body[k])[:3000] for k in TEXTS if isinstance(body.get(k), str)})
        if isinstance(body.get("refs"), list):
            r["refs"] = [i for i in known if i in body["refs"]]
        wrong = {}
        if send:
            cited = [known[i]["source"] for i in r.get("refs", [])]
            for source, say in lesson["need"].items():
                if source not in cited:
                    wrong[source] = say
            if "other" in cited:
                wrong["foreign"] = lesson["foreign"]
            for k in NEEDED:
                if not r.get(k, "").strip():
                    wrong[k] = {"ko": "이 칸을 적어 주세요.", "en": "Please fill in this field."}
            now = {**{k: r.get(k, "") for k in TEXTS}, "refs": r.get("refs", [])}
            if not wrong and now != r.get("handed"):  # what was handed in stays as it was checked; the draft can go on changing
                r.update(handed=now, sent=time.time(), reviewed=None)
        _keep_report(c, r)
        finished = send and not wrong and "u18" not in done and _finish(c, "u18", done)
    return {"ok": not wrong, "parts": wrong, "finished": bool(finished), "promoted": _news() if finished else None}


def review(on):
    """A teacher has read the report. Set by hand on this computer; it is not a mark and changes no progress."""
    with db.conn() as c:
        c.execute("BEGIN IMMEDIATE")
        r = _report()
        if not r.get("sent"):
            raise Refused("아직 제출하지 않은 보고서입니다 / this report has not been handed in yet")
        r["reviewed"] = time.time() if on else None
        _keep_report(c, r)
    return {"reviewed": r["reviewed"]}


# ---------------- where the learner was ----------------
def _place(uid):
    r = db.one("SELECT data FROM academy_place WHERE who=? AND course=? AND unit=?", (WHO, course()[0]["id"], uid))
    if not r:
        return {}
    try:
        value = json.loads(r["data"])
        if not isinstance(value, dict):
            raise ValueError
        if uid == "report":
            for part in (value, value.get("handed", {"refs": []})):
                if (not isinstance(part, dict) or any(not isinstance(part.get(k, ""), str) for k in TEXTS)
                        or not isinstance(part.get("refs", []), list) or not all(isinstance(i, str) for i in part.get("refs", []))):
                    raise ValueError
            if bool(value.get("sent")) != ("handed" in value) or ("handed" in value and "refs" not in value["handed"]):
                raise ValueError
        elif (type(value.get("step", 0)) is not int or not 0 <= value.get("step", 0) <= 9
              or not isinstance(value.get("draft", {}), dict)
              or any(not isinstance(value.get(k, ""), str) for k in ("say", "predict"))):
            raise ValueError
        return value
    except (ValueError, TypeError, RecursionError) as exc:
        raise Refused(f"{uid} 저장 기록을 읽을 수 없어 그대로 보존했습니다 / saved record unreadable, left unchanged") from exc


def save_place(uid, body):
    """The step, what was expected before looking, the learner's own sentence and answers not yet sent. Nothing here counts as progress."""
    x = _open(uid)
    # Read and merge inside the same write transaction. Concurrent tabs can change different fields.
    with db.conn() as c:
        c.execute("BEGIN IMMEDIATE")
        return _merge_place(c, uid, x, body)


def _merge_place(c, uid, x, body):
    old = _place(uid)
    if isinstance(body.get("step"), int):
        old["step"] = max(old.get("step", 0), min(body["step"], 9))  # an older window does not lead back
    if "predict" not in old and body.get("predict") in {o["id"] for o in x["predict"]["options"]}:
        old["predict"] = body["predict"]  # the first one stays: the last unit shows it again
    if isinstance(body.get("say"), str):
        old["say"] = body["say"][:2000]
    if isinstance(body.get("draft"), dict):
        draft = {**old.get("draft", {}), **body["draft"]}
        if len(json.dumps(draft)) < 4000:
            old["draft"] = draft
    c.execute("INSERT INTO academy_place(who, course, unit, data, ts) VALUES(?,?,?,?,?) ON CONFLICT(who, course, unit) DO UPDATE SET data=excluded.data, ts=excluded.ts",
          (WHO, course()[0]["id"], uid, json.dumps(old, ensure_ascii=False), time.time()))
    return old


# ---------------- hands-on practice: an ordinary training case ----------------
_one_at_a_time = threading.Lock()


def _case(uid):
    """The training case that was made for this unit, found by the id it carries."""
    for r in db.q("SELECT id, description FROM cases WHERE kind='training' AND description LIKE ? ORDER BY id DESC", (f'%"academy": "{uid}"%',)):
        try:
            if json.loads(r["description"]).get("academy") == uid:
                return {"case_id": r["id"], "evidence_id": db.one("SELECT id FROM evidence WHERE case_id=? ORDER BY id LIMIT 1", (r["id"],))["id"]}
        except (ValueError, AttributeError, TypeError):  # text that somebody typed, or a case without its evidence
            continue
    return None


def start_lab(uid):
    """Make the training case of a unit, or give back the one that is there. Only called when the learner presses the button."""
    x = _open(uid)
    if "lab" not in x:
        raise Unknown(uid)
    with _one_at_a_time:  # a double click makes one case
        old = _case(uid)
        if old:
            return old
        u = _unit(uid)
        path = services.lab_image(x["lab"])
        about = {"academy": uid, "briefing": {k: f"{u['no']:02} {u['title'][k]}: {x['task'][k]}" for k in ("ko", "en")}}
        cid = services.create_case(f"[아카데미] {u['no']:02} {u['title']['ko']}", json.dumps(about, ensure_ascii=False), kind="training")
        eid, _ = services.add_evidence(cid, path, label=x["lab"])
        return {"case_id": cid, "evidence_id": eid}


def _practised(uid):
    """Whether the work a unit names was really done in its training case. Read from the jobs, never written down as "done"."""
    want, case = course()[1].get(uid, {}).get("practice"), _case(uid)
    if not want or not case:
        return False
    found = (jobs.get(r["id"]) for r in db.q("SELECT id FROM jobs WHERE case_id=? AND kind=? AND status='done'", (case["case_id"], want["job"])))
    return any(want["job"] != "hash_evidence" or (j["result"] or {}).get("verify") is True for j in found)


# ---------------- is the course whole? ----------------
def problems():
    """Everything that would leave a learner stuck or show something untrue. Empty when the course can be used."""
    out = []
    try:
        c, lessons = course()
    except Exception as x:  # a file that cannot be read, or a value that no sample holds
        return [f"course: {type(x).__name__}: {x}"]
    ids = [u["id"] for u in _units()]
    say = lambda where, what: out.append(f"{where}: {what}")
    if len(set(ids + [s["id"] for s in c["stages"]])) != len(ids) + len(c["stages"]):
        say("course", "an id is used twice")
    if len(c["ranks"]) != len(c["stages"]) + 1:
        say("course", "one rank more than there are stages is needed")
    for s in c["stages"]:
        if not s["units"]:
            say(s["id"], "a stage without units would be finished at once")
    for uid in lessons.keys() - set(ids):
        say(uid, "not in course.yaml")

    def texts(x, at):
        if isinstance(x, dict):
            if "ko" in x or "en" in x:
                if not all(isinstance(x.get(k), str) for k in ("ko", "en")) or re.search("[가-힣]", x["en"]) or bool(x["ko"]) != bool(x["en"]):
                    say(at, "needs both languages")
            for k, v in x.items():
                texts(v, f"{at}.{k}")
        elif isinstance(x, list):
            for i, v in enumerate(x):
                texts(v, f"{at}[{i}]")
        elif isinstance(x, str) and "{{" in x:
            say(at, f"no value for {x[:40]}")
    texts({"report": c["report"], "stages": c["stages"], "ranks": c["ranks"], "title": c["title"]}, "course")
    for uid, x in lessons.items():
        texts(x, uid)
        if x["id"] != uid:
            say(uid, "file name and id differ")
        blocks = {b["id"]: b for b in x["observe"]}
        for i in x.get("links", []):
            if i not in edu.content():
                say(uid, f"link to {i} leads nowhere")
        if "lab" in x and x["lab"] not in {r["id"] for r in labfactory.list_recipes()}:
            say(uid, f"no lab {x['lab']}")
        if len(x["checks"]) != (3 if x.get("report") == "submit" else 2):
            say(uid, "a unit has two checks, the one that ends with the report three")
        if x.get("report") == "submit" and {e["source"] for e in x["evidence"]} != {*x["need"], "other"}:
            say(uid, "the evidence of the report does not fit what it asks for")
        for k in x["checks"]:
            if len({json.dumps([v["q"], v.get("material"), v["answer"] if "answer" in v else v["fields"]], sort_keys=True) for v in k["variants"]}) < 2:
                say(f"{uid}.{k['id']}", "needs a second question for those who looked at the answer")
            for v in k["variants"]:
                at = f"{uid}.{v['id']}"
                names = [o["id"] for o in v.get("options", v.get("fields", []))]
                right = [v["answer"]] if v["type"] == "choice" else v["answer"] if v["type"] == "multi" else names
                if len(set(names)) != len(names) or not right or not set(right) <= set(names) or v["type"] == "multi" and len(right) == len(names):
                    say(at, "options and answer do not fit")
                if v["type"] == "pair" and not all(f["answer"] in [o["id"] for o in f["options"]] and len(f["options"]) == len({o["id"] for o in f["options"]}) for f in v["fields"]):
                    say(at, "options and answer do not fit")
                if v["type"] == "numbers":
                    for f in v["fields"]:
                        if number(f["answer"]) is None or any(number(t["value"]) in (None, number(f["answer"])) for t in f.get("traps", [])):
                            say(at, f"the values of {f['id']} do not fit")
                mat, m = v.get("material"), v["mark"]
                seen_in = {**blocks, **({mat["block"]: mat} if mat else {}), "mistake": {}, "compare": {}}
                if m["block"] not in seen_in:
                    say(at, f"the hint points at {m['block']}, which is not there")
                elif "field" in m:
                    where = seen_in[m["block"]]
                    d = where["rows"] if "rows" in where else observe.value(where["src"])
                    if str(m["field"]) not in [str(f.get("id", f.get("n", f.get("name")))) for f in (d if isinstance(d, list) else d.get("fields", d.get("copies", [])))]:
                        say(at, f"the hint points at {m['field']}, which is not there")
    return out
