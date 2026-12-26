"""The searches of v0.6.0: right against a written list of answers, honest about what was not read, and broken on purpose. Images and answers come
from scripts/bench/corpus.py, which knows what it put where and asks no search program."""
import hashlib
import json
import os
import random
import subprocess
import sys
import time
import tracemalloc

import pytest
from fastapi.testclient import TestClient

from dfc import api, carve, config, db, disk, jobs
from test_evidence_untouched import add, case, run, sha

sys.path.insert(0, str(config.ROOT / "scripts" / "bench"))
import contest  # noqa: E402
import corpus  # noqa: E402

c = TestClient(api.app, base_url="http://127.0.0.1", raise_server_exceptions=False)


def search(img, bad=(), chunk=contest.BLOCK):
    read, limits = contest.faulty(img, bad), []
    return contest.plain(carve.carve(read, len(img), chunk=chunk, limits=limits)), carve.scan_partitions(read, len(img), chunk=chunk, limits=limits), limits


# ---------------- right ----------------
@pytest.mark.parametrize("first", range(0, 400, 50))
def test_both_searches_find_what_was_put_there(first):
    """v0.5.2 found 49 of 100 files and half of the partitions of these images."""
    for seed in range(first, first + 50):
        img, truth = corpus.small(seed, contest.BLOCK)
        hits, parts, limits = search(img, truth["bad"])
        g = contest.grade_files(truth, hits)
        assert g["exact"] == g["answers"] and not g["extra_called_valid"], (seed, g)
        g = contest.grade_partitions(truth, parts)
        assert g["exact"] == g["answers"] and not g["extra"], (seed, g)
        assert bool(limits) == bool(truth["bad"]), seed  # says so when, and only when, something was not read


def test_the_size_of_the_blocks_does_not_change_the_answer():
    for seed in range(60):
        img, truth = corpus.small(seed, contest.BLOCK)
        assert search(img, truth["bad"], 4096) == search(img, truth["bad"], contest.BLOCK) == search(img, truth["bad"], 8 << 20), seed


def test_without_yara_the_answer_is_the_same(monkeypatch):
    images = [corpus.small(seed, contest.BLOCK) for seed in range(60)]
    with_yara = [search(img, truth["bad"]) for img, truth in images]
    monkeypatch.setitem(sys.modules, "yara", None)
    assert [search(img, truth["bad"]) for img, truth in images] == with_yara


def test_more_headers_in_a_block_than_yara_counts():
    n = 1_100_000
    img = b"PK\x03\x04" * n
    marks = [b"PK\x03\x04"]
    assert len(carve._finder(carve.Source(lambda o, k: img[o:o + k], len(img)), marks, len(img))(0, len(img))) == n


def test_the_same_file_in_several_places_is_named_in_each():
    b = corpus.jpg(random.Random(1), 5000)
    img = bytearray(1 << 20)
    for at in (4096, 70000, 900000):
        img[at:at + len(b)] = b
    hits, _, _ = search(bytes(img))
    assert [(h["offset"], h["copies"]) for h in hits] == [(4096, [70000, 900000])]


# ---------------- honest ----------------
def test_an_unreadable_sector_costs_only_what_lies_on_it():
    """One bad sector made the whole job fail."""
    b, img = corpus.png(random.Random(2), 9000), bytearray(1 << 20)
    img[8192:8192 + len(b)] = img[500000:500000 + len(b)] = b
    img[500100] ^= 1  # otherwise it is the same file twice
    hits, _, limits = search(bytes(img), [[8192 + 1024, 512]])
    assert [(h["offset"], bool(h["valid"]["ok"])) for h in hits] == [(8192, False), (500000, True)]
    assert limits and "512바이트" in limits[0]


def test_a_source_that_answers_with_less_is_asked_for_the_rest():
    img, truth = corpus.small(3, contest.BLOCK)
    short = lambda o, n: img[o:o + min(n, 1000)]  # noqa: E731
    assert contest.plain(carve.carve(short, len(img))) == search(img)[0]
    end, limits = len(img) // 2, []  # a source that ends before its size
    list(carve.carve(lambda o, n: img[o:min(end, o + n)], len(img), limits=limits))
    assert limits


def test_a_dying_disk_is_not_asked_a_million_times():
    asked = [0]

    def read(o, n):
        asked[0] += 1
        raise OSError(5, "Input/output error")
    limits = []
    assert carve.scan_partitions(read, 8 << 30, limits=limits) == [] and limits
    assert asked[0] < 20_000


# ---------------- in a case: the record says what did it, and how far it came ----------------
@pytest.fixture
def evidence(tmp_path):
    img, truth = corpus.small(21, contest.BLOCK)
    p = tmp_path / "증거 하나.dd"
    p.write_bytes(img)
    cid = case("v0.6.0")
    return cid, add(cid, p)[0], p, truth


def test_a_job_records_its_engine_and_that_it_reached_the_end(evidence):
    cid, eid, p, _ = evidence
    before = sha(p)
    for kind in ("carve", "partition_scan"):
        j = run(kind, cid, eid)
        assert j["status"] == "done", j
        assert j["provenance"]["completed"] is True and j["provenance"]["version"] == config.VERSION and j["provenance"]["search"]
        assert "completed" in c.get(f"/api/cases/{cid}/report.html").text
    assert sha(p) == before


def test_the_case_names_its_files_by_number_and_lists_them_at_their_own_address(evidence):
    """The case is read by every screen: with 5,000 carved files it carried all of them each time."""
    cid, eid, _, _ = evidence
    found = [run("carve", cid, eid, types=[t]) for t in ("jpg", "zip")]
    whole = {j["id"]: j["result"]["files"] for j in found}
    jobs = {j["id"]: j for j in c.get(f"/api/cases/{cid}").json()["jobs"] if j["kind"] == "carve"}
    assert {i: j["result"]["n_files"] for i, j in jobs.items()} == {i: len(f) for i, f in whole.items()} and not any("files" in j["result"] for j in jobs.values())
    listed = c.get(f"/api/cases/{cid}/files").json()
    assert len(listed) == sum(map(len, whole.values())) > 0 and listed[0]["job"] == max(whole)
    assert sorted((f["job"], f["out"]) for f in listed) == sorted((i, f["out"]) for i, fs in whole.items() for f in fs)


def files_in(folder):
    return sorted(f.name for f in folder.iterdir() if f.is_file())


def test_what_a_failed_job_carved_is_marked_and_kept_apart(evidence, monkeypatch):
    """The files of a job that failed looked like results, and those of the next one were added to them."""
    cid, eid, _, _ = evidence
    real, calls = disk.validate_bytes, [0]

    def fails(name, data):
        calls[0] += 1
        if calls[0] == 3:
            raise RuntimeError("made to fail")
        return real(name, data)
    monkeypatch.setattr(disk, "validate_bytes", fails)
    j = run("carve", cid, eid)
    assert j["status"] == "failed" and j["provenance"]["completed"] is False and j["result"]["files"] == [] and j["gaps"]
    assert calls[0] == 3, "it was not started again by itself"
    out = config.DATA_DIR.joinpath(j["result"]["out_dir"])
    assert carve.UNFINISHED in files_in(out) and len(files_in(out)) == 3
    monkeypatch.setattr(disk, "validate_bytes", real)
    jobs.resume(j["id"])
    j = jobs.wait(j["id"])
    assert j["status"] == "done" and files_in(out) == sorted(os.path.basename(f["out"]) for f in j["result"]["files"])
    [old] = [d for d in out.iterdir() if d.is_dir()]
    assert carve.UNFINISHED in files_in(old) and len(files_in(old)) == 3


def test_a_cancelled_job_stays_cancelled_and_says_so_in_the_folder(evidence, monkeypatch):
    cid, eid, _, _ = evidence
    real = disk.validate_bytes

    def slow(name, data):
        time.sleep(.3)
        return real(name, data)
    monkeypatch.setattr(disk, "validate_bytes", slow)
    jid = c.post("/api/jobs", json={"kind": "carve", "case_id": cid, "params": {"evidence_id": eid}}).json()["id"]
    time.sleep(.5)
    assert c.post(f"/api/jobs/{jid}/cancel").status_code == 200
    j = jobs.wait(jid)
    assert j["status"] == "cancelled" and j["provenance"]["completed"] is False
    assert carve.UNFINISHED in files_in(config.DATA_DIR.joinpath(j["result"]["out_dir"]))
    time.sleep(1)
    assert jobs.get(jid)["status"] == "cancelled"


def test_two_jobs_do_not_write_into_one_folder(evidence, tmp_path):
    _, _, p, _ = evidence
    out = tmp_path / "out"
    seen = []

    def second(_):
        if not seen:
            seen.append(1)
            with pytest.raises(Exception, match="another job"):
                carve.carve_to_dir(p, out)
    carve.carve_to_dir(p, out, progress=second)
    assert seen and not (out / carve.UNFINISHED).exists()


KILLED = """
import sys, time
sys.path.insert(0, sys.argv[1])
from dfc import db, disk, jobs, services
real = disk.validate_bytes
def slow(name, data):
    print("one", flush=True)
    time.sleep(.5)
    return real(name, data)
disk.validate_bytes = slow
jid = jobs.submit("carve", {"evidence_id": int(sys.argv[2])}, int(sys.argv[3]))
print("job", jid, flush=True)
time.sleep(600)
"""


def test_a_job_that_was_killed_is_not_shown_as_finished(evidence):
    cid, eid, p, _ = evidence
    before = sha(p)
    q = subprocess.Popen([sys.executable, "-c", KILLED, str(config.ROOT / "backend"), str(eid), str(cid)], stdout=subprocess.PIPE, text=True,
                         env={**os.environ, "DFC_DATA_DIR": str(config.DATA_DIR)})
    try:
        lines = [q.stdout.readline() for _ in range(4)]  # the job, and three files
        jid = int(next(x for x in lines if x.startswith("job")).split()[1])
    finally:
        q.kill()
        q.wait()
    jobs.recover_after_restart()
    j = jobs.get(jid)
    assert j["status"] == "interrupted" and j["result"] is None and j["provenance"]["completed"] is False
    out = config.DATA_DIR / "cases" / str(cid) / "carved" / f"job{jid}"
    out = out if out.exists() else next(config.DATA_DIR.rglob(f"carved/job{jid}"))
    assert carve.UNFINISHED in files_in(out)
    jobs.resume(jid)
    j = jobs.wait(jid)
    assert j["status"] == "done" and j["provenance"]["completed"] is True
    assert files_in(out) == sorted(os.path.basename(f["out"]) for f in j["result"]["files"])
    assert sha(p) == before


# ---------------- broken at random ----------------
def broken(seed):
    """An image that was damaged in a way nobody chose: bytes, stretches, sizes and pointers."""
    rng = random.Random(seed)
    img = bytearray(corpus.small(seed, contest.BLOCK)[0])
    for _ in range(rng.randrange(1, 60)):
        at = rng.randrange(len(img))
        how = rng.randrange(5)
        if how == 0:
            img[at] = rng.randrange(256)
        elif how == 1:
            img[at:at + 4] = rng.choice((b"\xff\xff\xff\xff", b"\0\0\0\0", b"\xff\xff\xff\x7f", b"\1\0\0\0"))
        elif how == 2:
            n = rng.randrange(1, 5000)
            img[at:at + n] = rng.randbytes(len(img[at:at + n]))
        elif how == 3:
            b, n = rng.randrange(len(img)), rng.randrange(1, 5000)
            img[at:at + n] = img[b:b + n]
        else:
            what = rng.choice([h for h, *_ in carve.SIGNATURES.values()] + [b"\x53\xef", b"\x55\xaa", b"NTFS    ", b"PK\x05\x06"])
            for k in range(at, min(len(img), at + 4000), len(what) + rng.randrange(1, 40)):
                img[k:k + len(what)] = what
    return bytes(img[:rng.randrange(1, len(img))] if rng.random() < .3 else img)


@pytest.mark.parametrize("first", range(10_000, 10_400, 100))
def test_a_damaged_image_neither_stops_nor_fills_the_search(first):
    for seed in range(first, first + 100):
        img = broken(seed)
        size, limits = len(img), []
        tracemalloc.start()
        t = time.perf_counter()
        hits = 0
        for h in carve.carve(lambda o, n: img[o:o + n], size, limits=limits):
            assert img[h["offset"]:h["offset"] + h["size"]] == h["data"] and h["sha256"] == hashlib.sha256(h["data"]).hexdigest(), seed
            hits += 1
            if hits > 3000:
                break
        for p in carve.scan_partitions(lambda o, n: img[o:o + n], size, limits=limits):
            assert p["start_lba"] * 512 == p["offset"] >= 0 and p["sectors"] > 0, seed
        assert time.perf_counter() - t < 30, seed
        assert tracemalloc.get_traced_memory()[1] < 200 << 20, seed
        tracemalloc.stop()


@pytest.mark.parametrize("seed", range(20_000, 20_012))
def test_no_job_changes_a_damaged_image_or_hangs_on_it(tmp_path, seed):
    p = tmp_path / "broken.dd"
    p.write_bytes(broken(seed))
    before, cid = sha(p), case(f"broken {seed}")
    eid, _ = add(cid, p)
    for kind, more in (("carve", {}), ("partition_scan", {}), ("artifacts", {}), ("timeline", {}), ("recover_deleted", {"offset": 0}), ("image", {})):
        j = run(kind, cid, eid, **more)
        assert j["status"] in ("done", "failed") and (j["status"] == "done" or j["message"]), (kind, j)
        assert sha(p) == before, kind


def test_structures_made_to_be_expensive():
    """Each header starts a walk over everything behind it: without an allowance hours for a few megabytes."""
    n = 4 << 20
    gif = (b"GIF89a\1\0\1\0\0\0\0\x21\xfe" + b"\1a" * 20) * (n // 55)
    jpg = b"\xff\xd8\xff\xe0\0\2" * (n // 6)
    zips = b"PK\3\4" * (n // 8) + b"PK\5\6" * (n // 8)
    png = (b"\x89PNG\r\n\x1a\n" + b"\0\0\0\0abcd\0\0\0\0" * 3) * (n // 44)
    for img in (gif, jpg, zips, png):
        limits, t = [], time.perf_counter()
        for i, _ in enumerate(carve.carve(lambda o, k, img=img: img[o:o + k], len(img), limits=limits)):
            if i > 200:
                break
        assert time.perf_counter() - t < 120
