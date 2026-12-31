"""Education layer over the shared core: content store, Concept<->Feature<->Visual<->Practice<->Investigation<->
Assessment ID graph, manifest-based grading, progress & weakness-driven recommendations."""
import json
import time
from functools import lru_cache

import yaml

from . import config, db, jobs, observe, services

KINDS = ("concepts", "features", "visuals", "practice", "scenarios", "assessment", "glossary", "easy")


@lru_cache(maxsize=1)
def content():
    """All content items keyed by id. Each YAML file holds a list of items (or one item)."""
    items = {}
    for kind in KINDS:
        d = config.CONTENT_DIR / kind
        for p in sorted(d.glob("*.yaml")) if d.exists() else []:
            data = yaml.safe_load(p.read_text(encoding="utf-8"))
            for it in data if isinstance(data, list) else [data]:
                assert it["id"] not in items, f"duplicate content id {it['id']}"
                it["kind"] = kind
                items[it["id"]] = it
    # backlinks: every link is bidirectional so every screen can show "related learning / features"
    for it in items.values():
        it.setdefault("links", [])
        it["backlinks"] = []
    for it in items.values():
        for l in it["links"]:
            if l in items:
                items[l]["backlinks"].append(it["id"])
    return items


def by_kind(kind):
    return [v for v in content().values() if v["kind"] == kind]


def related(item_id):
    it = content()[item_id]
    ids = dict.fromkeys(it["links"] + it["backlinks"])
    return [{"id": i, "kind": content()[i]["kind"], "title": content()[i].get("title") or content()[i].get("q")} for i in ids if i in content()]


def broken_links():
    return [(i, l) for i, it in content().items() for l in it["links"] if l not in content()]


# ---------------- grading ----------------
def _submitted(task_id, sub):
    """The files a learner hands in: those of finished jobs in a training case of this task, and hashes given directly."""
    files = [{"name": h[:12], "sha256": h} for h in sub.get("sha256", [])]
    for jid in sub.get("job_ids", []):
        j = jobs.get(jid)
        if not j or j["status"] != "done":  # a job that failed or was stopped has nothing to show
            continue
        case = db.one("SELECT description FROM cases WHERE id=?", (j["case_id"],)) if j["case_id"] else None
        try:
            other = json.loads(case["description"]).get("practice") if case else None
        except (ValueError, AttributeError):  # cases of 0.6.0 and older hold plain text
            other = None
        if other and other != task_id:
            raise ValueError(f"다른 실습의 결과입니다 / this is the result of another task: {other}")
        files += [{"name": (f.get("path") or f.get("out") or "").replace("\\", "/").rsplit("/", 1)[-1], "sha256": f["sha256"], "how": j["kind"], "offset": f.get("offset")} for f in (j["result"] or {}).get("files", [])]
    return files


def grade_practice(task_id, sub):
    t = content()[task_id]
    m = services.lab_manifest(t["lab"])
    g = t["grading"]
    found, missed, notes, sorted_files = [], [], [], {}
    if g["type"] in ("recover_deleted", "carve"):
        targets = [f for f in m["files"] if f["deleted"] and f["expected"] in g.get("expected", ["recoverable"])]
        if not targets:  # nothing to find would be a full score for nothing
            raise ValueError(f"정답이 되는 파일이 없는 실습입니다 / no file of this image counts for the task: {task_id}")
        files = _submitted(task_id, sub)
        hashes = {f["sha256"] for f in files}
        known = {f["sha256"]: f for f in m["files"]}
        for f in targets:
            (found if f["sha256"] in hashes else missed).append(
                {"path": f["path"], "expected": f["expected"], "why": WHY.get(f["expected"], "")})
        bonus = [f["path"] for f in m["files"] if f["deleted"] and f not in targets and f["sha256"] in hashes]
        wrong = len(hashes - known.keys())
        if wrong:
            notes.append({"ko": f"정답 매니페스트와 해시가 다른 결과 {wrong}개: 덮어쓰기·조각화로 내용이 섞인 복구물",
                          "en": f"{wrong} outputs whose hash matches no original (mixed or damaged by overwriting/fragmentation)"})
        score = len(found) / len(targets)
        if bonus:
            notes.append({"ko": f"보너스: 어려운 대상도 복구함 {bonus}", "en": f"Bonus: also recovered hard targets {bonus}"})
        # every file handed in, once: the same content found in two ways is one file
        once = {f["sha256"]: f for f in files}.values()
        show = lambda f: {"name": f["name"], "original": known[f["sha256"]]["path"], "why": WHY.get(known[f["sha256"]]["expected"], "")} if f["sha256"] in known else {"name": f["name"], "why": DIFFERENT}  # noqa: E731
        sorted_files = {"same": [show(f) for f in once if f["sha256"] in known and known[f["sha256"]]["deleted"]],
                        "live": [show(f) for f in once if f["sha256"] in known and not known[f["sha256"]]["deleted"]],
                        "different": [show(f) for f in once if f["sha256"] not in known], "handed_in": len(once), "targets": len(targets)}
        if g.get("partition"):
            truth = m["partition_lba"]
            ok = str(sub.get("start_lba", "")).strip() == str(truth)
            (found if ok else missed).append({"path": "partition start LBA", "expected": str(truth), "why": {
                "ko": "GPT의 첫 항목에서 ‘시작 LBA’를 읽는다. 보호 MBR의 1은 GPT 헤더의 자리다", "en": "Read “Start LBA” in the first GPT entry. The 1 in the protective MBR is the place of the GPT header"}})
            score = len(found) / (len(targets) + 1)
    elif g["type"] == "partition":
        truth = m["partition_damage"]["true_start_lba"]
        ok = int(sub.get("start_lba", -1)) == truth
        score = 1.0 if ok else 0.0
        (found if ok else missed).append({"path": "partition start LBA", "expected": str(truth),
                                          "why": {"ko": "부트 섹터의 hidden sectors 필드와 위치를 대조하라",
                                                   "en": "Compare the boot sector's hidden sectors field with its position"}})
    elif g["type"] == "imaging":
        truth = {(b["lba"], b["count"]) for b in m["bad_sectors"]}
        got = {(int(a), int(b)) for a, b in sub.get("bad_sectors", [])}
        hit = truth & got
        score = len(hit) / len(truth)
        found = [{"path": f"LBA {a} x{n}"} for a, n in sorted(hit)]
        missed = [{"path": f"LBA {a} x{n}", "why": {"ko": "2단계(섹터 단위 재시도)까지 진행해야 범위가 정확해진다",
                                              "en": "The range is only exact after pass 2 (sector-level retries)"}}
                  for a, n in sorted(truth - got)]
    else:
        raise ValueError(g["type"])
    return record(task_id, "practice", score, {"found": found, "missed": missed, "notes": notes, **({"files": sorted_files} if sorted_files else {})})


DIFFERENT = {"ko": "어느 원본과도 해시가 다르다. 다시 쓰였거나 조각나서 다른 내용이 섞였다. 이런 파일은 틀린 것이 아니라, 원본이라고 말할 수 없는 결과다",
             "en": "Its hash equals no original: overwritten, or in pieces with other content in between. It is not a mistake, but it cannot be called the original"}
WHY = {"allocated": {"ko": "지워지지 않은 파일이다. 카빙은 지운 파일과 있는 파일을 가리지 않고 찾는다", "en": "This file was never deleted. Carving finds deleted and existing files alike"},
       "resident": {"ko": "내용이 MFT 레코드 안에 있다. 레코드가 다시 쓰이지 않아 내용도 함께 남았다", "en": "The content is inside the MFT record. The record was not used again, so the content stayed with it"},
       "metadata_reused": {"ko": "MFT 레코드를 다른 파일이 다시 써서 삭제 목록에 나오지 않는다. 내용은 디스크에 남아 카빙으로만 찾는다",
                           "en": "Another file uses its MFT record, so it is not in the list of deleted files. The content is still on the disk and only carving finds it"},
       "carve_only": {"ko": "inode에 위치가 남지 않아 이름으로는 되살릴 수 없다. 내용은 이어진 채 남아 카빙으로 찾는다. 원래 이름과 경로는 내용에 없다",
                      "en": "The inode no longer holds the location, so the name does not lead there. The content is still in one piece and carving finds it. Its name and path are not in the content"},
       "lost_fragmented": {"ko": "위치가 남지 않았고 내용도 조각나 있어, 이 방법들로는 원본과 같게 되살리지 못한다", "en": "The location is gone and the content is in pieces, so these methods do not bring back the original"},
       "empty": {"ko": "내용이 없는 파일이다. 되살릴 바이트가 없다", "en": "An empty file: there are no bytes to recover"},
       "recoverable": {"ko": "메타데이터와 데이터가 모두 남아 있어 완전 복구 가능",
                       "en": "Metadata and data both survive, so it is fully recoverable"},
       "fragmented": {"ko": "FAT 체인이 지워져 연속 할당 가정이 깨짐 → 조각 순서를 알아야 함",
                      "en": "The FAT chain is gone, so the contiguity assumption fails → the fragment order is needed"},
       "partially_overwritten": {"ko": "일부 클러스터가 새 파일로 덮어써짐 → 부분 복구만 가능",
                                 "en": "Some clusters were overwritten by a new file → only partial recovery"},
       "overwritten": {"ko": "모든 클러스터가 덮어써짐 → 원본 복구 불가", "en": "Every cluster was overwritten → the original cannot be recovered"}}


def item_key(s):
    """The name a scenario's results are kept under. Corrected questions get another one: an older result answers other questions."""
    return s["id"] if s.get("rev", 1) == 1 else f"{s['id']}@{s['rev']}"


def grade_investigation(sid, answers):
    """answers: {question_id: {"answer": str, "evidence": [refs]}}. Conclusions without evidence earn half. Whether the cited evidence
    is the one that holds the answer is said, but does not change the points."""
    s = content()[sid]
    per, total = [], 0.0
    for q in observe.fill(s["questions"]):
        a = answers.get(q["id"], {})
        given = str(a.get("answer", "")).strip().lower()
        ok = bool(given) and (given == q.get("answer") or any(acc.lower() in given for acc in q.get("accept", [])))
        cited = list(a.get("evidence") or [])
        pts = (1.0 if cited else 0.5) if ok else 0.0
        total += pts
        per.append({"id": q["id"], "correct": ok, "evidence_cited": bool(cited), "points": pts,
                    "evidence_fits": set(q["needs"]) <= set(cited) if cited and "needs" in q else None,
                    "feedback": q.get("explain") if not ok or not cited else {"ko": "정답. 근거를 제출함", "en": "Correct, evidence handed in"}})
    out = record(item_key(s), "investigation", total / len(s["questions"]), {"questions": per})
    return {**out, "report": observe.fill(s["report"])} if "report" in s else out


def grade_assessment(answers):
    """MCQ auto-graded; 'explain' items use a keyword rubric (flagged: human review recommended)."""
    per, by_area = [], {}
    for q in by_kind("assessment"):
        if q["id"] not in answers:
            continue
        a = answers[q["id"]]
        if q["type"] == "mcq":
            score = 1.0 if int(a) == q["answer"] else 0.0
        else:
            score, _ = rubric_score(q["rubric"], a)
        area = q.get("area", "general")
        by_area.setdefault(area, []).append(score)
        per.append({"id": q["id"], "score": score, "explain": q.get("explain"), "type": q["type"],
                    "review": q["links"] if score < 1 else []})
    overall = sum(p["score"] for p in per) / len(per) if per else 0
    areas = {k: sum(v) / len(v) for k, v in by_area.items()}
    return record("assessment", "assessment", overall, {"items": per, "areas": areas,
                                                         "note": {"ko": "서술형은 키워드 루브릭 자동 채점(사람 검토 권장)",
                                                                  "en": "Written answers are auto-graded by keyword rubric (human review recommended)"}})


def rubric_score(rubric, text):
    """Keyword rubric: each entry is 'alt1|alt2'; returns (share of entries hit, hit entries)."""
    txt = str(text).lower()
    hits = [k for k in rubric if any(alt.lower() in txt for alt in k.split("|"))]
    return len(hits) / len(rubric), hits


def grade_explain(tid, text):
    """Self-explanation after a practice task, graded with the task's keyword rubric (human review recommended)."""
    t = content()[tid]
    rub = t["explain"]["rubric"]
    score, hits = rubric_score(rub, text)
    return record(f"{tid}:explain", "explain", score, {
        "covered": [_kw(k) for k in hits], "missing": [_kw(k) for k in rub if k not in hits],
        "model": t["explanation"], "note": {"ko": "키워드 루브릭 자동 채점 — 표현이 달라도 맞을 수 있으니 모범 설명과 직접 비교하세요",
                                            "en": "Auto-graded by keyword rubric. Different wording can still be right, so compare with the model explanation."}})


def _kw(entry):
    """Rubric entry 'ko|en|…' → display label per language (first Hangul alternative, first Latin one)."""
    alts = entry.split("|")
    ko = next((a for a in alts if any("가" <= ch <= "힣" for ch in a)), alts[0])
    en = next((a for a in alts if a.isascii()), alts[0])
    return {"ko": ko, "en": en}


def public(it):
    """An item as the browser may see it: no answers, accepted strings or rubrics."""
    it = {k: v for k, v in it.items() if k != "grading"}
    if it["kind"] == "scenarios":
        it.pop("report", None)  # shown after the answers were handed in
        it["questions"] = [{k: v for k, v in q.items() if k not in ("accept", "answer", "needs", "explain")} for q in observe.fill(it["questions"])]
        if "excerpt" in it:
            it["excerpt"] = observe.value(it["excerpt"])
    if it["kind"] == "assessment":
        it = {k: v for k, v in it.items() if k not in ("answer", "rubric", "explain")}
    if isinstance(it.get("explain"), dict):
        it["explain"] = {"q": it["explain"]["q"]}
    return it


def record(item, kind, score, detail):
    db.ex("INSERT INTO progress(item, kind, score, max_score, detail, ts) VALUES(?,?,?,?,?,?)",
          (item, kind, round(score, 4), 1.0, json.dumps(detail, ensure_ascii=False), time.time()))
    return {"item": item, "score": round(score, 4), **detail}


def progress_summary():
    rows = db.q("SELECT item, kind, MAX(score) best, COUNT(*) attempts, MAX(ts) last FROM progress GROUP BY item")
    now = {item_key(s) for s in by_kind("scenarios")}
    for r in rows:
        r["old"] = r["kind"] == "investigation" and r["item"] not in now  # it answered the questions of an older version
    weak = [r["item"] for r in rows if r["best"] < 0.7 and not r["old"]]
    recs = []
    for w in (w.partition("@")[0] for w in weak):
        if w in content():
            recs += [x for x in related(w) if x["kind"] in ("concepts", "visuals", "practice")]
    last_assess = db.one("SELECT detail FROM progress WHERE kind='assessment' ORDER BY ts DESC LIMIT 1")
    if last_assess:
        for it in json.loads(last_assess["detail"])["items"]:
            for l in it["review"]:
                if l in content():
                    recs.append({"id": l, "kind": content()[l]["kind"], "title": content()[l].get("title")})
    uniq = list({r["id"]: r for r in recs}.values())
    return {"items": rows, "weak": weak, "recommend": uniq[:10],
            "areas": json.loads(last_assess["detail"])["areas"] if last_assess else {}}
