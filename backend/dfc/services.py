"""Case workspace + evidence center + job kinds. Shared by professional UI, Easy Center and labs."""
import getpass
import itertools
import json
import os
import re
import shutil
import sqlite3
import tempfile
import threading
import time
from pathlib import Path

from . import carve, config, db, disk, engines, imaging, jobs, labfactory, safety, winplat
from .engines import adapters


def registered_files():
    """Every evidence file, with the further parts of an image (.E02, .002 ...)."""
    return [r["path"] for r in db.q("SELECT path FROM evidence WHERE is_device=0 UNION SELECT path FROM evidence_parts WHERE path<>''")]


safety.protected_files = registered_files
safety.protected_devices = lambda: [(r["path"], r["size"]) for r in db.q("SELECT DISTINCT path, size FROM evidence WHERE is_device=1")]


# ---------------- cases ----------------
def create_case(name, description="", kind="real"):
    cid = db.ex("INSERT INTO cases(name, description, kind, created) VALUES(?,?,?,?)",
                (name, description, kind, time.time()))
    case_dir(cid).mkdir(parents=True, exist_ok=True)
    db.audit(cid, "case.create", name=name, kind=kind)
    return cid


def case_dir(cid):
    return config.DATA_DIR / "cases" / str(int(cid))


# ---------------- evidence ----------------
def add_evidence(case_id, path, label=None):
    p = safety.source_path(path)
    if not p.exists():
        raise FileNotFoundError(p)
    is_dev = safety.is_block_device(p)
    if not is_dev and not p.is_file():
        raise ValueError(f"파일이나 장치가 아닙니다(폴더 등) / not a file or device: {p}")
    if not os.access(p, os.R_OK):
        raise PermissionError(p)
    kind = disk.image_kind(p)
    unsure = [] if in_own_folder(p) else safety.refuse_own_data(p, is_dev)  # what DFC took out of evidence itself cannot hold DFC's folder
    size = p.stat().st_size if not is_dev else disk.open_image(p).get_size()
    eid = db.ex("INSERT INTO evidence(case_id,label,path,kind,size,is_device,added) VALUES(?,?,?,?,?,?,?)",
                (case_id, label or p.name, str(p), kind, size, int(is_dev), time.time()))
    if kind in IN_PARTS:  # now, not with their hashes: until those are known a file could turn up and be taken for one of them
        _note_parts(eid, [(q, os.path.getsize(q), "") for q in disk.parts(str(p))[1:]])
    custody(eid, "acquire/register", f"registered {p} ({kind}, {size} bytes)")
    for n in [*unsure, *safety.surroundings(p, is_dev), *disk.not_unpacked(p, kind)]:
        custody(eid, "notice", f"{n['ko']} / {n['en']}")
    db.audit(case_id, "evidence.add", evidence=eid, path=str(p))
    jid = jobs.submit("hash_evidence", {"evidence_id": eid}, case_id)
    return eid, jid


def in_own_folder(path):
    return config.DATA_DIR in Path(winplat.strip_extended(str(path))).parents


def custody(eid, action, detail=""):
    db.ex("INSERT INTO custody(evidence_id, ts, actor, action, detail) VALUES(?,?,?,?,?)",
          (eid, time.time(), getpass.getuser(), action, detail))


def evidence(eid):
    e = db.one("SELECT * FROM evidence WHERE id=?", (eid,))
    if not e:
        raise KeyError(f"evidence {eid}")
    return e


IN_PARTS = ("e01", "raw", "memory")


def _note_parts(eid, parts):
    with db.conn() as c:  # "none" is noted too (size -1): a file that turns up later would be read as a part of this image
        c.execute("DELETE FROM evidence_parts WHERE evidence_id=?", (eid,))
        c.executemany("INSERT INTO evidence_parts(evidence_id, path, size, sha256) VALUES(?,?,?,?)", [(eid, *p) for p in parts or [("", -1, "")]])


def _parts(e):
    """The files of an image after the first (.E02, .002 ...). The hash of the evidence is the one of its first file, as `sha256sum` gives it."""
    return disk.parts(e["path"])[1:] if e["kind"] in IN_PARTS else []


def _known_parts(e):
    """The further files that this evidence was registered with, None when nobody looked for them. Up to v0.5.1 "none" was noted for a memory
    image without looking (with the size 0)."""
    known = db.q("SELECT path, size, sha256 FROM evidence_parts WHERE evidence_id=?", (e["id"],))
    if not known or e["kind"] == "memory" and any(not r["path"] and not r["size"] for r in known):
        return None
    return [r for r in known if r["path"]]


def as_registered(e):
    """The evidence, for reading. Every library and tool puts an image together from the files that lie there now. One that turned up beside it
    later would be read as a part of the disk, and without one of its files the disk would just be shorter: neither is analysed."""
    if not safety.IS_WINDOWS and not in_own_folder(e["path"]):  # registered by an older version that only gave notice. (Windows: asked once, when it is added)
        safety.refuse_own_data(e["path"], e["is_device"])
    known = _known_parts(e)
    if e["is_device"] or known is None:
        return e
    was, now = ({os.path.normcase(p): os.path.basename(p) for p in ps} for ps in ([r["path"] for r in known], _parts(e)))
    new, gone = ([names[p] for p in sorted(names.keys() - other.keys())][:20] for names, other in ((now, was), (was, now)))
    if new:
        raise safety.SafetyError(f"증거를 등록한 뒤에 생긴 파일이 같은 폴더에 있어, 이 이미지의 일부로 읽힙니다: {', '.join(new)}. 그 파일을 다른 폴더로 옮긴 뒤 다시 하세요 / a file that "
                                 "was not there when this evidence was registered would be read as a part of the image: move it to another folder and try again")
    if gone:
        raise safety.SafetyError(f"증거를 등록할 때 있던 파일이 없습니다: {', '.join(gone)}. 그 파일을 제자리에 두고 다시 하세요 / a file of this evidence is missing: put it "
                                 "back and try again")
    return e


def _check_parts(e, hashes):
    """(all as registered, notes). The first time, the parts are registered with the hashes they have now."""
    known = _known_parts(e)
    if known is None or known and not any(r["sha256"] for r in known):
        _note_parts(e["id"], hashes)
        if not hashes:
            return True, []
        custody(e["id"], "hash parts", json.dumps({os.path.basename(p): h for p, _, h in hashes}))
        return True, [f"이 증거의 나머지 파일 {len(hashes)}개의 해시를 이번에 처음 적었습니다. 그전에 바뀌었는지는 알 수 없습니다 / the hashes of {len(hashes)} further files of this "
                      "evidence were recorded for the first time now: whether they changed before cannot be told"] * bool(e["sha256"])
    was, now = {os.path.normcase(r["path"]): r["sha256"] for r in known}, {os.path.normcase(p): h for p, _, h in hashes}
    # Compare normalized keys but show the spelling recorded with the evidence (e.g. ev.E02).
    names = {os.path.normcase(p): os.path.basename(p) for p, _, _ in hashes}
    names.update((os.path.normcase(r["path"]), os.path.basename(r["path"])) for r in known)
    wrong = sorted(names[p] for p in was.keys() | now.keys() if was.get(p) != now.get(p))
    return not wrong, [f"등록할 때와 다른 파일: {', '.join(wrong[:20])} / files that differ from when they were registered"] * bool(wrong)


def check_integrity(eid, current: dict, parts=True):
    """Compare fresh hashes against the registered ones; any change is recorded, never hidden."""
    e = evidence(eid)
    ok = parts and all(current[a] == e[a] for a in ("md5", "sha1", "sha256") if e[a])
    db.ex("UPDATE evidence SET last_verified=?, verify_ok=? WHERE id=?", (time.time(), int(ok), eid))
    custody(eid, "verify", "hash match" if ok else f"HASH MISMATCH {current}")
    return ok


# ---------------- job kinds ----------------
@jobs.kind("hash_evidence", cancellable=True)
def _hash(params, ctx):
    e = evidence(params["evidence_id"])
    try:
        if not e["sha256"]:  # the first time these files are what is registered; later a difference is the finding
            as_registered(e)
        files = [e["path"], *_parts(e)]
        sizes = [e["size"], *(os.path.getsize(p) for p in files[1:])]
        total, done, hashes = sum(sizes) or 1, 0, []
        for p, n in zip(files, sizes):
            hashes.append(disk.hash_file(p, progress=lambda x: ctx.progress((done + x * n) / total, "hashing"), should_stop=ctx.should_stop, size=n))
            done += n
        h, more = hashes[0], [(p, n, x["sha256"]) for p, n, x in zip(files[1:], sizes[1:], hashes[1:])]
    except jobs.Cancelled:
        raise  # stopped: nothing is recorded, the previous state stands
    except OSError as x:  # could not read: never leave an earlier "match" standing
        db.ex("UPDATE evidence SET last_verified=?, verify_ok=NULL WHERE id=?", (time.time(), e["id"]))
        custody(e["id"], "verify failed" if e["sha256"] else "hash failed", f"{type(x).__name__}: {x}")
        raise
    same, notes = _check_parts(e, more)
    if e["sha256"]:
        ok = check_integrity(e["id"], h, same)
        return {"verify": ok, **h, "limits": notes}, engines.provenance("sleuthkit", "hashlib md5/sha1/sha256", h["sha256"])
    db.ex("UPDATE evidence SET md5=?, sha1=?, sha256=?, last_verified=?, verify_ok=1 WHERE id=?",
          (h["md5"], h["sha1"], h["sha256"], time.time(), e["id"]))
    custody(e["id"], "hash", json.dumps(h))
    return h, {"engine": "python hashlib", "command": "md5+sha1+sha256 streaming", "input_sha256": h["sha256"]}


@jobs.kind("recover_deleted", cancellable=True)
def _recover(params, ctx):
    e = as_registered(evidence(params["evidence_id"]))
    img = disk.open_image(e["path"])
    off = params["offset"]
    inodes = params.get("inodes") or [d["inode"] for d in disk.deleted_with_recoverability(img, off)
                                      if d["inode"] and d["grade"] in params.get("grades", ["A", "B"])]
    ctx.progress(0.1, f"{len(inodes)} files")
    out = Path(params.get("out_dir") or case_dir(e["case_id"]) / "recovered" / f"job{ctx.id}")
    errors = Notes()
    res = disk.recover(img, off, inodes, out, e["path"], errors, ctx.progress)
    if errors and not res:
        raise OSError(errors[0])
    errors.close()
    for r in res:
        db.ex("INSERT INTO events(case_id, ts, source, type, description, evidence_id, ref) VALUES(?,?,?,?,?,?,?)",
              (e["case_id"], time.time(), "recovery", "file.partial" if r["partial"] else "file.recovered",
               f"saved {r['size']}/{r['expected_size']} bytes of {r['path']}", e["id"], r["out"]))
    return {"files": res, "out_dir": str(out), "limits": errors}, engines.provenance(
        "sleuthkit", f"pytsk3 FS_Info(offset={off}).open_meta(inode).read_random for inodes {inodes}", e["sha256"])


@jobs.kind("carve", cancellable=lambda p: p.get("engine") != "photorec")
def _carve(params, ctx):
    e = as_registered(evidence(params["evidence_id"]))
    out = Path(params.get("out_dir") or case_dir(e["case_id"]) / "carved" / f"job{ctx.id}")
    limits = []
    if params.get("engine") == "photorec":
        safety.check_output_dir(out, e["path"])
        ctx.progress(0.05, "PhotoRec running")
        res, cmd = adapters.photorec_carve(e["path"], out, params.get("types"))
        prov = engines.provenance("photorec", " ".join(cmd), e["sha256"])
    else:
        prov = ctx.works_with({"engine": "DFC carver", "version": config.VERSION, "search": carve.engine_name(),
                               "command": f"carve types={params.get('types') or 'all'}", "input_sha256": e["sha256"]})
        try:
            res = carve.carve_to_dir(e["path"], out, limits, record=prov, resumed=not params.get("out_dir"), types=params.get("types"), custom=params.get("custom"),
                                     progress=lambda p: ctx.progress(p, "carving"), should_stop=ctx.should_stop)
        except (safety.SafetyError, ValueError):  # refused before the first byte was read
            raise
        except Exception as x:
            why = f"끝까지 찾지 못했습니다. 그때까지 꺼낸 파일은 완성되지 않은 결과로 폴더에 남아 있습니다 / stopped on the way; what was carved so far is in the folder, marked as not complete: {type(x).__name__}: {x}"
            raise jobs.Incomplete(why, {"files": [], "stats": {}, "out_dir": str(out), "limits": [*limits, why]}) from x
    stats = {}
    for r in res:
        stats.setdefault(r["type"], {"count": 0, "valid": 0})
        stats[r["type"]]["count"] += 1
        stats[r["type"]]["valid"] += bool(r["valid"]["ok"])
    return {"files": res, "stats": stats, "out_dir": str(out), "limits": limits}, prov


@jobs.kind("image", cancellable=lambda p: bool(p.get("simulate_lab")) or p.get("engine") not in ("e01", "ddrescue"))
def _image(params, ctx):
    e = as_registered(evidence(params["evidence_id"]))
    engine = params.get("engine") if not params.get("simulate_lab") else None
    if params.get("dest"):
        if params.get("fresh"):
            raise safety.SafetyError("저장할 파일을 직접 정했으면 다른 이름을 적으세요 / the file name is yours, choose another name")
        return _copy_to(Path(params["dest"]), engine, e, params, ctx)
    if params.pop("fresh", None):  # not the file that is there: remember which, so that a resumed job goes on with the new one
        newest = next(_copy_names(e, engine))
        if _writing(newest, engine) in _being_written:  # pressed twice
            raise imaging.Busy(newest.name)
        params["leave"] = newest.name
        db.ex("UPDATE jobs SET params=? WHERE id=?", (json.dumps(params), ctx.id))
    kept = []

    def copy(dest):
        res, prov = _copy_to(dest, engine, e, params, ctx)
        return {**res, "kept": kept}, prov
    for dest in _copy_names(e, engine):
        if dest.name == params.get("leave"):
            continue
        try:
            return copy(dest)
        except imaging.NotContinued as x:  # that file stays as it is; a new copy is read from the source
            kept.append(f"{dest.name}: {x.why}")
        except imaging.NameTaken:  # the wrong disk was connected when "new file" was pressed? Then an older one is the copy of this
            for older in reversed(_copies(e, engine)[0] if engine != "e01" else []):
                if older.exists() and older.name not in (dest.name, params.get("leave")):
                    try:
                        return copy(older)
                    except safety.SafetyError:
                        pass
            raise


def _copies(e, engine):
    """The copies so far, oldest first, and the names that are still free. One file per engine: each keeps its own progress map, and
    neither may continue the other's copy. v0.3.1 gave both ev<N>.dd, which stays with the engine whose map lies beside it."""
    shared = case_dir(e["case_id"]) / "images" / f"ev{e['id']}.dd"
    dfc, dd = (Path(f"{shared}{x}").exists() for x in (".map.json", ".ddrescue.map"))
    mine = f"{shared.stem}.{'ddrescue' if engine == 'ddrescue' else 'dfc'}"
    taken = sorted(int(m[1] or 1) for f in shared.parent.glob("*.dd") if (m := re.fullmatch(re.escape(mine) + r"(\d*)\.dd", f.name)))
    own = lambda n: shared.with_name(f"{mine}{n if n > 1 else ''}.dd")  # noqa: E731
    return [shared] * (dd and not dfc if engine == "ddrescue" else not dd) + [own(n) for n in taken], \
        (own(n) for n in itertools.count(max(taken, default=0) + 1))


def _copy_names(e, engine):
    """Where a copy goes when the caller names no file, best first: the newest copy, and after one that cannot be continued the
    next number, which is the copy from then on."""
    if engine == "e01":  # never continued; only the stem counts
        first = case_dir(e["case_id"]) / "images" / f"ev{e['id']}.dd"
        names = [first, *(first.with_name(f"ev{e['id']}.{n}.dd") for n in range(2, 1000))]
        used = [x for x in names if x.with_suffix(".E01").exists()]
        yield from names[names.index(used[-1]) if used else 0:]
        return
    copies, free = _copies(e, engine)
    yield from copies[-1:]
    yield from free


_being_written, _writing_lock = set(), threading.Lock()


def _writing(dest, engine):
    return os.path.normcase((dest.with_suffix(".E01") if engine == "e01" else dest).resolve())


def _copy_to(dest, engine, e, params, ctx):
    """One job per file: two at once would mix two sources in it."""
    key = _writing(dest, engine)
    with _writing_lock:
        if key in _being_written:
            raise imaging.Busy(dest.name)
        _being_written.add(key)
    try:
        return _copy_with(dest, engine, e, params, ctx)
    finally:
        with _writing_lock:
            _being_written.discard(key)


def _copy_with(dest, engine, e, params, ctx):
    dest = safety.check_output_file(dest, e["path"])
    if not e["is_device"] and disk.is_container(e["path"]):
        # Copied byte for byte it is a container under the name of a raw image, without its .E02: "same hash", and nothing opens it.
        raise safety.SafetyError("E01은 이미 복제본이라 다시 복제하지 않습니다. 이 증거로 바로 분석하세요 / "
                                 "an E01 is a copy already and is not copied again: analyse this evidence as it is")
    if not e["is_device"] and _parts(e):
        # Every engine would copy the first file alone and call it the same as the source.
        raise safety.SafetyError("여러 파일로 나뉜 이미지는 이미 복제본이라 다시 복제하지 않습니다. 이 증거로 바로 분석하세요 / "
                                 "an image in several files is a copy already and is not copied again: analyse this evidence as it is")
    dest.parent.mkdir(parents=True, exist_ok=True)
    if engine == "e01":
        ctx.progress(0.05, "ewfacquire running (E01, deflate, MD5+SHA-1 embedded)")
        e01, out, cmd = adapters.ewf_acquire(e["path"], dest.with_suffix(""), case_number=str(e["case_id"]),
                                             description=e["label"])
        ctx.progress(0.7, "ewfverify")
        v, vcmd = adapters.ewf_verify(e01)
        md5_src = disk.hash_file(e["path"])["md5"] if not e["is_device"] else e.get("md5")
        lost = adapters.ewf_unread(out)
        limits = [f"읽지 못해 비워 둔 섹터 {sum(n for _, n in lost):,}개 (LBA × 개수: {', '.join(f'{a}×{n}' for a, n in lost[:20])}"
                  f"{' …' if len(lost) > 20 else ''}) / {sum(n for _, n in lost):,} sectors could not be read and are empty in the image"] * bool(lost)
        if not v["ok"]:
            limits.append("ewfverify가 이 E01을 확인하지 못했습니다 / ewfverify could not verify this E01")
        want = evidence(e["id"])["md5"]
        if want and not lost and v["md5_stored"] not in (None, want):
            limits.append(_other_hash("MD5"))
        return {"status": "done", "e01": e01, "verify": v, "source_md5": md5_src, "limits": limits,
                "md5_match": bool(v["md5_stored"] and v["md5_stored"] == md5_src),
                "size": os.path.getsize(e01)}, \
            engines.provenance("ewf_tools", " ".join(cmd) + " && " + " ".join(vcmd), e["sha256"])
    if engine == "ddrescue":
        ctx.progress(0.05, "GNU ddrescue running")
        rmap, cmds, mapf = adapters.ddrescue_image(e["path"], dest, tick=lambda p: ctx.progress(0.05 + 0.4 * p))
        h = disk.hash_file(dest)
        st = {"size": os.path.getsize(dest), "map": rmap, "partly_compared": adapters.partly_compared(dest)}
        res = {"status": "done", "sha256": h["sha256"], "map_file": mapf, **imaging.summary(st)}
        return {**res, "dest": winplat.strip_extended(str(dest)), **_against_registered(res, e)}, \
            engines.provenance("ddrescue", " && ".join(" ".join(c) for c in cmds) or f"finished before: {dest}", e["sha256"])
    if not params.get("simulate_lab"):
        reader = imaging.FileReader(e["path"])
    else:  # lab images may carry simulated bad sectors from their manifest
        m = json.loads(Path(e["path"]).with_suffix("").with_suffix(".manifest.json").read_text(encoding="utf-8")) \
            if Path(e["path"]).suffix == ".img" else {}
        reader = imaging.SimulatedBadReader(e["path"], m.get("bad_sectors", []))
    try:
        res = imaging.image(reader, dest, e["path"], progress=lambda p: ctx.progress(p, "imaging"),
                            should_stop=ctx.should_stop)
    finally:
        reader.close()
    return {**res, "dest": winplat.strip_extended(str(dest)), **_against_registered(res, e)}, {"engine": "DFC imager (ddrescue-style)", "version": config.VERSION,
                 "command": f"image {e['path']} -> {dest} (map {dest}.map.json)", "input_sha256": e["sha256"]}


def _other_hash(kind):
    return (f"복제본의 {kind} 값이 증거를 등록할 때와 다릅니다. 그 뒤에 원본이 바뀌었거나, 다른 디스크가 연결됐거나, 저장 디스크가 데이터를 잃었을 수 있습니다. "
            "원본의 해시와 저장 디스크를 확인하고 새 파일로 처음부터 복제하세요 / "
            f"the copy does not have the {kind} that the evidence was registered with: the source changed since, another disk is connected, or the "
            "output disk lost data. Check the hash of the source and the output disk, then copy anew to a new file")


def _against_registered(res, e):
    """A complete copy must have the hash that the evidence was registered with. The last net under everything before it:
    another disk under the same name, a changed source. None: not comparable (unfinished, bad sectors, never hashed)."""
    if res["status"] != "done":
        return {"source_match": None}
    want = evidence(e["id"])["sha256"]  # asked again: the first hash may have been finished in the meantime
    end = res["unread_end"]
    if res["bad_bytes"] or res["rescued"] != res["size"] or not want:
        return {"source_match": None, "limits": [
            f"원본의 끝부분 {end:,}바이트가 하나도 읽히지 않았습니다. 복제하는 동안 원본의 연결이 끊겼을 때도 이렇게 됩니다. 원본을 뺐다가 다시 연결하고 "
            "복제를 다시 시작하면, 읽히는 곳을 이어서 복제합니다 / "
            f"nothing of the last {end:,} bytes of the source could be read. A source that was disconnected during the copy looks like this too: "
            "connect it anew and start again, what can be read is then added"] * bool(end) + [
            f"멈췄다가 이어서 한 복제본입니다. 앞서 복사한 부분은 앞쪽 8 MiB와 고르게 고른 최대 약 {imaging.PLACES:,}곳만 지금의 원본과 비교했고, 읽지 못한 섹터가 있거나 "
            "등록한 해시가 없어 전체를 확인하지 못했습니다. 그 사이에 원본을 바꿔 끼웠거나 저장 디스크에 오류가 있었다면 처음부터 다시 복제하세요 / "
            f"this copy was stopped and continued. Of what was copied before, only the start and at most about {imaging.PLACES:,} places were compared with the "
            "source, and there is no hash to check all of it: if the source was exchanged or the output disk had errors in between, make a new copy"] * res["partly_compared"]}
    ok = res["sha256"] == want
    return {"source_match": ok, "limits": [] if ok else [_other_hash("SHA-256")]}


@jobs.kind("partition_scan", cancellable=True)
def _pscan(params, ctx):
    e = as_registered(evidence(params["evidence_id"]))
    img = disk.open_image(e["path"])
    limits = []
    prov = ctx.works_with({"engine": "DFC partition scanner", "version": config.VERSION, "search": "Python",
                           "command": "boot-sector/superblock scan per sector", "input_sha256": e["sha256"]})
    src = carve.source(e["path"])
    try:
        found = carve.scan_partitions(src, src.size, limits=limits, progress=lambda p: ctx.progress(p / 2, "scanning"), should_stop=ctx.should_stop)
    finally:
        src.close()
    if ctx.stopped:
        raise jobs.Cancelled()
    for c in found:  # verify each candidate by actually opening it through an overlay (nothing written)
        # an MBR entry holds 32-bit numbers: a larger partition is read in place, its offset is all the preview needs
        fits = max(c["start_lba"], c["sectors"]) <= 0xFFFFFFFF
        try:
            fix = disk.PatchedImg(img, {0: disk.mbr_with_partition(img, c["start_lba"], c["sectors"])}) if fits else img
        except disk.UNREADABLE:  # the first sector cannot be read
            fix = img
        try:
            c["preview_files"] = len(disk.list_files(fix, c["offset"]))
            c["opens"] = True
        except disk.UNREADABLE:
            c["opens"] = False
    cross, cmd = None, None
    if engines.detect("testdisk")["available"]:  # independent second opinion from TestDisk (analyze only, no write)
        ctx.progress(0.5, "TestDisk cross-check")
        try:
            cross, cmd, _ = adapters.testdisk_analyze(e["path"])
            for c in found:
                c["testdisk_agrees"] = any(t["start_lba"] == c["start_lba"] and t["sectors"] == c["sectors"]
                                           for t in cross)
        except Exception as x:  # cross-check failure must not hide our own result
            cross = [{"error": str(x)}]
    if cmd:
        prov.update(engine=prov["engine"] + " + TestDisk", command=f"{prov['command']}; {' '.join(cmd)}")
    return {"candidates": found, "testdisk": cross, "limits": limits}, {**prov, "completed": not src.stopped}


@jobs.kind("build_lab")
def _build_lab(params, ctx):
    path, m = labfactory.build(labfactory.load_recipe(params["recipe"]))
    return {"image": str(path), "sha256": m["image_sha256"]}, {"engine": "DFC Lab Image Factory",
                                                                 "version": config.VERSION,
                                                                 "command": f"build {params['recipe']} seed={m['seed']}"}


def lab_image(recipe_id):
    """Path of a lab image, building it on first use (deterministic, so caching is safe)."""
    recipe = labfactory.load_recipe(recipe_id)
    p = config.DATA_DIR / "labs" / labfactory.image_name(recipe)
    if not p.exists():
        labfactory.build(recipe)
    return p


def lab_manifest(recipe_id):
    return json.loads(lab_image(recipe_id).with_suffix(".manifest.json").read_text(encoding="utf-8"))


def disk_free():
    u = shutil.disk_usage(config.DATA_DIR)  # "free" is what this user may still write (quotas, reserved blocks)
    return {"free": u.free, "total": u.total}


def start_scenario(sid):
    """Investigation Lab: a scenario becomes a normal (training) case with real evidence files."""
    from . import edu
    from .labfactory.pcaps import PCAPS
    s = edu.content()[sid]
    cid = create_case(f"[훈련] {s['title']['ko']}", s["briefing"]["ko"], kind="training")
    out = []
    for ev in s["evidence"]:
        if ev["kind"] == "disk":
            p = lab_image(ev["lab"])
        else:
            p = config.DATA_DIR / "labs" / f"{ev['generator']}.pcap"
            if not p.exists():  # complete or absent: it becomes evidence
                with tempfile.TemporaryDirectory(prefix=".build-", dir=p.parent) as td:
                    PCAPS[ev["generator"]](Path(td) / p.name)
                    os.replace(Path(td) / p.name, p)
        eid, _ = add_evidence(cid, p, label=ev["id"])
        out.append(eid)
    db.ex("UPDATE cases SET description=? WHERE id=?", (json.dumps({"scenario": sid, "rev": s.get("rev", 1), "briefing": s["briefing"]},
                                                                   ensure_ascii=False), cid))
    return cid, out


@jobs.kind("import_dataset")
def _import_dataset(params, ctx):
    from . import datasets
    ctx.progress(0.1, f"fetch {params['name']}")
    p = datasets.fetch(params["name"])
    src = datasets.DATASETS[params["name"]][2]
    eid, jid = add_evidence(params["case_id"], p, label=params["name"])
    custody(eid, "provenance", f"public dataset: {src[0]} ({src[1]}) {src[2]}")
    jobs.wait(jid)
    return {"evidence_id": eid}, {"engine": "DFC datasets", "version": config.VERSION,
                                  "command": f"fetch {params['name']} (sha256 pinned)"}


# ---------------- artifact analysis (Windows / Linux / browser / memory) ----------------
def replace_events(case_id, evidence_id, sources, rows):
    """Put `rows` (ts, source, type, description, ref) into the shared timeline in place of what these sources gave before.
    One transaction: when it fails (disk full) the old events are still there."""
    with db.conn() as c:
        c.execute(f"DELETE FROM events WHERE evidence_id=? AND source IN ({','.join('?' * len(sources))})", (evidence_id, *sources))
        c.executemany("INSERT INTO events(case_id, ts, source, type, description, evidence_id, ref) VALUES(?,?,?,?,?,?,?)",
                      [(case_id, ts, src, typ, desc, evidence_id, ref) for ts, src, typ, desc, ref in rows])


def derive_evidence(parent, img, offset, inode, path, out_dir):
    """Extract a file from evidence as new (derived) evidence, linked in chain of custody."""
    safety.check_output_dir(out_dir, parent["path"])
    out_dir.mkdir(parents=True, exist_ok=True)
    dst = safety.safe_join(out_dir, f"ev{parent['id']}_o{offset}_{inode}_{path.rsplit('/', 1)[-1]}")
    try:
        # Verify even a pre-existing copy before associating it with this partition.
        safety.save_result(dst, disk.pieces(img, offset, inode), parent["path"])
    except disk.Unread:
        raise
    except OSError as x:
        raise StorageError(f"결과를 저장할 수 없습니다 / could not save results: {x}") from x
    existing = db.one("SELECT id FROM evidence WHERE case_id=? AND path=?", (parent["case_id"], str(dst)))
    if existing:
        return existing["id"]
    eid, _ = add_evidence(parent["case_id"], dst, label=f"{parent['label']}:{path}")
    custody(eid, "derived", f"extracted from evidence #{parent['id']} offset {offset} inode {inode} path {path}")
    custody(parent["id"], "derive", f"file {path} (offset {offset}, inode {inode}) extracted as evidence #{eid}")
    return eid


class StorageError(Exception):
    """Our own side failed (disk full, folder gone). Says nothing about the evidence, so it ends the job."""


class Notes(list):
    """What could not be read. Bounded: thousands of damaged files must not flood the result; the rest is counted."""
    MAX = 200

    def __init__(self):
        super().__init__()
        self.more = 0

    def append(self, text):
        if len(self) < self.MAX:
            super().append(text[:300])
        else:
            self.more += 1

    def close(self):
        if self.more:
            super().append(f"… 외 {self.more}개 / and {self.more} more")
            self.more = 0


def attempt(errors, what, fn):
    """One damaged file or structure must not end the whole analysis: record it, carry on. None = this part failed."""
    try:
        return fn()
    except (jobs.Cancelled, StorageError):
        raise
    except Exception as x:  # parsers of hostile input raise anything
        errors.append(f"{what}: {str(x) or type(x).__name__}"[:300])
        return None


def walk_noted(fs, errors, limits):
    """disk.walk() for an analysis with other parts: a folder tree that cannot be opened at all is an entry in `errors`."""
    try:
        yield from disk.walk(fs, limits=limits)
    except disk.UNREADABLE as x:
        errors.append(f"폴더 목록 / folder tree: {x}")


def pc_zone():
    """This PC's time zone as an offset (Windows' own zone names are localized)."""
    z = time.strftime("%z")
    return f"UTC{z[:3]}:{z[3:5]}" if len(z) >= 5 else "UTC"


def fat_time_note(label):
    """FAT stores bare local time. The Sleuth Kit converts it with the zone of the PC that runs the analysis."""
    z = pc_zone()
    return {"ko": f"{label}: FAT에는 시간대가 기록되지 않습니다. 이 PC의 시간대({z}) 시각으로 보고 UTC로 바꿨습니다. 기록한 기기의 시간대가 다르면 그만큼 어긋납니다",
            "en": f"{label}: FAT records no time zone. Times were read as this PC's zone ({z}) and converted to UTC; they are off by "
                  "the difference if the recording device used another zone"}


def _whole(path):
    with safety.evidence_file(path) as f:
        return f.read()


def _stoppable(params, evidence_kinds=None):
    n = params.get("evidence_id")  # none, or no number that the database can hold: that job fails, and stays in the list
    if not isinstance(n, int) or abs(n) >= 1 << 63:
        return False
    if evidence_kinds is not None and n in evidence_kinds:
        kind = evidence_kinds[n]
    else:
        e = db.one("SELECT kind FROM evidence WHERE id=?", (n,))
        kind = e and e["kind"]
    return kind in ("evtx", "registry", "raw", "e01", "device")


@jobs.kind("artifacts", cancellable=_stoppable)
def _artifacts(params, ctx):
    from .artifacts import apart, browser, linux, memory, windows
    e = as_registered(evidence(params["evidence_id"]))
    kind, res, ev = e["kind"], {}, []
    src = f"ev{e['id']}"
    if kind == "evtx":
        r = apart.parse("evtx", e["path"])
        res["evtx"] = r
        res["limits"] = [f"처음 {r['count'] + r['parse_errors']:,}개 레코드까지만 읽었습니다 / only the first {r['count'] + r['parse_errors']:,} "
                         "records were read"] * r["cut"] + \
            [f"읽지 못한 레코드 {r['parse_errors']:,}개 / {r['parse_errors']:,} unreadable records"] * bool(r["parse_errors"]) + \
            [f"로그 파일이 잘렸거나 손상되어 64 KB 묶음 {r['lost_chunks']:,}개를 읽지 못했습니다 / the log file is cut off or damaged: "
             f"{r['lost_chunks']:,} blocks of 64 KB could not be read"] * bool(r["lost_chunks"])
        ev += [(x["ts"], "windows", f"evtx.{x['event_id']}", f"{x['event_id']} {both(x['meaning'])} "
                f"{x['user'] or ''} {x['ip'] or ''} {x['process'] or ''}".strip(), src) for x in r["records"]]
        prov = engines.provenance("evtx", f"python-evtx parse {e['path']}", e["sha256"])
    elif kind == "registry":
        res["registry"] = apart.parse("registry", e["path"])
        prov = engines.provenance("regipy", f"regipy run_relevant_plugins {e['path']}", e["sha256"])
    elif kind == "memory":
        files = [e["path"], *_parts(e)]
        if engines.detect("volatility3")["available"]:
            with memory.one_file(files) as (dump, joined):
                r = memory.analyze(dump, params.get("os", "windows"), params.get("plugins"),
                                   progress=lambda p, m: ctx.progress(0.8 * p, m))
            r["commands"][:0] = joined
        else:
            r = memory.without_volatility()
            r["provenance"]["input_sha256"] = e["sha256"]
            res["limits"] = [f"프로세스 분석은 {r['missing']}가 준비되지 않아 하지 않았습니다. 받는 방법: {r['install']} / "
                             f"processes were not analysed, {r['missing']} is not set up. How to get it: {r['install']}"]
        ctx.progress(0.8, "IOC scan")
        r["ioc"] = memory.ioc_scan(*files, progress=lambda p: ctx.progress(0.8 + 0.2 * p, "IOC scan"))
        res["memory"] = r
        for p in r["results"].get("windows.pslist", []):
            if p.get("CreateTime"):
                import datetime as dt
                at = dt.datetime.fromisoformat(p["CreateTime"])  # Volatility reports UTC; never read it as this PC's local time
                ev.append(((at if at.tzinfo else at.replace(tzinfo=dt.timezone.utc)).timestamp(), "memory", "process.start",
                           f"{p['ImageFileName']} pid={p['PID']} ppid={p['PPID']} {p.get('Args') or ''}", src))
        prov = r.pop("provenance")
    elif kind == "journal":
        res["limits"] = []
        ents = linux.journal_entries(_whole(e["path"]), limits=res["limits"])
        res["journal"] = linux.shown(ents[:20000], res["limits"])
        if len(ents) >= 100_000:
            res["limits"].append("저널은 처음 100,000개까지만 읽습니다 / only the first 100,000 journal entries were read")
        if len(ents) > 20000:
            res["limits"] += [f"저널 {len(ents):,}개 중 처음 20,000개만 표에 표시(타임라인에는 모두) / table shows the first 20,000 of "
                             f"{len(ents):,} journal entries, the timeline has all of them"]
        ev += [(x["ts"], "linux", "journal", f"{x['fields'].get('SYSLOG_IDENTIFIER', '')}: "
                f"{x['fields'].get('MESSAGE', '')}"[:300], src) for x in ents]
        prov = {"engine": "DFC journal parser", "version": config.VERSION, "command": "parse journal objects",
                "input_sha256": e["sha256"]}
    elif kind in ("lnk", "prefetch"):  # a standalone Windows artifact file, same result shape as a disk image
        r = {"path": e["label"], **(windows.lnk(e["path"]) if kind == "lnk" else windows.prefetch(e["path"]))}
        w = {"hives": [], "evtx": [], "lnk": [], "prefetch": [], "recycle": []}
        w[kind].append(r)
        res["partitions"] = [{"fs": kind, "offset": 0, "windows": w, "timestomp": []}]
        if kind == "prefetch":
            ev += [(ts, "windows", "prefetch.run", f"{r['executable']} (run count {r['run_count']})", src) for ts in r["last_runs"]]
        prov = engines.provenance("pylnk" if kind == "lnk" else "pyscca", f"{'pylnk' if kind == 'lnk' else 'pyscca'} open {e['path']}",
                                  e["sha256"])
    elif kind == "sqlite":
        h = browser.parse_history(_whole(e["path"]), e["path"])
        res["browser"] = [h] if h else []  # an SQLite file that is not a browser history (cookies, chat apps…)
        prov = {"engine": "DFC browser parser (sqlite3)", "version": config.VERSION, "command": "read-only immutable",
                "input_sha256": e["sha256"]}
    else:  # disk image: dispatch by file system
        img = disk.open_image(e["path"])
        fss = [f for f in disk.filesystems(img)["filesystems"] if f["fs"]]
        derived_dir = case_dir(e["case_id"]) / "derived"
        room = linux.SHOWN_LIMIT // max(1, sum("EXT" in f["fs"] for f in fss))  # all their journals are stored in one result
        for i, f in enumerate(fss):
            off = f["offset"]
            ctx.progress(i / max(1, len(fss)), f"{f['fs']} @ {off}")
            errors, limits = Notes(), Notes()
            part = {"fs": f["fs"], "offset": off, "errors": errors, "limits": limits}
            if "EXT" in f["fs"]:
                L = attempt(errors, "Linux", lambda: linux.analyze(img, off, params.get("year"), errors, limits, room))
                if L:
                    part["linux"] = L
                    ev += [(a["ts"], "linux", a["type"], a["raw"][:300], src) for a in L["auth"]]
                    ev += [(p["ts"], "linux", f"dpkg.{p['action']}", f"{p['package']} {p['version']}", src)
                           for p in L["packages"]]
            if "NTFS" in f["fs"]:
                part["timestomp"] = [t for t in attempt(errors, "$MFT", lambda: windows.si_fn_times(img, off)) or []
                                     if t["flags"]]
                found = {"hives": [], "evtx": [], "lnk": [], "prefetch": [], "recycle": []}
                import pytsk3
                fs = pytsk3.FS_Info(img, offset=off)
                for path, fo in walk_noted(fs, errors, limits):
                    m = fo.info.meta
                    if not m or m.type != pytsk3.TSK_FS_META_TYPE_REG or not m.size:
                        continue
                    name = path.rsplit("/", 1)[-1]
                    low = name.lower()
                    try:
                        if low in ("ntuser.dat", "usrclass.dat", "system", "software", "sam", "security",
                                   "amcache.hve") and fo.read_random(0, 4) == b"regf":
                            found["hives"].append({"path": path, "evidence_id": derive_evidence(
                                e, img, off, m.addr, path, derived_dir)})
                        elif low.endswith(".evtx") and fo.read_random(0, 8) == b"ElfFile\0":
                            found["evtx"].append({"path": path, "evidence_id": derive_evidence(
                                e, img, off, m.addr, path, derived_dir)})
                        elif low.startswith("$i") and m.size < 4096:
                            r = windows.recycle_i(fo.read_random(0, m.size))
                            found["recycle"].append({"path": path, **r})
                            ev.append((r["deleted"], "windows", "recyclebin.delete", r["original_path"], src))
                        elif low.endswith(".lnk") and m.size < (1 << 20):
                            p = derive_evidence(e, img, off, m.addr, path, derived_dir)
                            found["lnk"].append({"path": path, **windows.lnk(evidence(p)["path"])})
                        elif low.endswith(".pf") and m.size < (4 << 20):
                            p = derive_evidence(e, img, off, m.addr, path, derived_dir)
                            found["prefetch"].append({"path": path, **windows.prefetch(evidence(p)["path"])})
                    except (jobs.Cancelled, StorageError, safety.SafetyError, sqlite3.Error):  # not about this file
                        raise
                    except Exception as x:  # one damaged artifact file: reported, the others still count
                        errors.append(f"{path}: {str(x) or type(x).__name__}")
                part["windows"] = found
                ev += [(t["si"]["created"], "windows", "timestomp.suspect", f"{t['path']}: {'; '.join(map(both, t['flags']))}", src)
                       for t in part["timestomp"]]
            noted = Notes() if "NTFS" in f["fs"] else limits  # every part walks the same folders: name an unreadable one once
            part["browser"] = attempt(errors, "Browser", lambda: browser.find_browser_dbs(img, off, errors, noted)) or []
            for b in part["browser"]:
                ev += [(v["ts"], "browser", "visit", f"{v['browser']} {v['url']}", src) for v in b["visits"]]
                ev += [(d["ts"], "browser", "download", f"{d['url']} → {d['target']}", src) for d in b["downloads"]]
            part["metadata"] = attempt(errors, "Metadata", lambda: browser.scan_metadata(img, off, errors=errors, limits=limits)) or []
            errors.close()
            limits.close()
            res.setdefault("partitions", []).append(part)
        prov = engines.provenance("sleuthkit", "pytsk3 walk + DFC artifact parsers (linux/windows/browser/metadata)",
                                  e["sha256"])
    ev = [x for x in ev if x[0]]
    replace_events(e["case_id"], e["id"], ("linux", "windows", "browser", "memory"), ev)
    res["events_added"] = len(ev)
    return res, prov


def both(d):
    """Stored text (timeline, CSV, search) carries both languages: 'English (한국어)'."""
    return f"{d['en']} ({d['ko']})" if isinstance(d, dict) else (d or "")
