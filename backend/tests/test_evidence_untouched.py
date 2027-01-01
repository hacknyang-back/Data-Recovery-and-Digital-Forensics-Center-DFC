"""Nothing DFC does may write to evidence, or to the disk it lies on: not the content, not its times, not through a tool that DFC starts."""
import gc
import hashlib
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import weakref
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from dfc import api, db, disk, engines, jobs, labfactory, safety, services, winplat
from dfc.artifacts import browser
from dfc.engines import adapters, readonly

c = TestClient(api.app, base_url="http://127.0.0.1", raise_server_exceptions=False)
LONG_AGO = 1_000_000_000 * 10**9  # an access time that any read would replace (relatime)
linux_only = pytest.mark.skipif(winplat.IS_WINDOWS, reason="Linux behaviour")


def landlock():
    import ctypes
    return not winplat.IS_WINDOWS and ctypes.CDLL(None, use_errno=True).syscall(444, None, 0, 1) >= 1


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def case(name="untouched"):
    return c.post("/api/cases", json={"name": name}).json()["id"]


def add(cid, path):
    r = c.post(f"/api/cases/{cid}/evidence", json={"path": str(path)}).json()
    return r["id"], jobs.wait(r["hash_job"])


def run(kind, cid, eid, **params):
    return jobs.wait(c.post("/api/jobs", json={"kind": kind, "case_id": cid, "params": {"evidence_id": eid, **params}}).json()["id"])


def forget_reading(p):
    os.utime(p, ns=(LONG_AGO, os.stat(p).st_mtime_ns))


def notes_reading(folder):
    """Whether this file system notes the time of access at all."""
    p = folder / "probe"
    p.write_bytes(b"x")
    forget_reading(p)
    p.read_bytes()
    return os.stat(p).st_atime_ns != LONG_AGO


def journal(entries):
    """A journal file with the given {field: value} entries, as systemd lays them out."""
    head, body, at = 208, b"", {}
    for e in entries:
        items = []
        for k, v in e.items():
            raw = f"{k}={v}".encode()
            if raw not in at:
                at[raw] = head + len(body)
                body += struct.pack("<BB6xQ48x", 1, 0, 64 + len(raw)) + raw
                body += b"\0" * (-len(body) % 8)
            items.append(at[raw])
        body += struct.pack("<BB6xQQQQ16xQ", 3, 0, 64 + 16 * len(items), 1, 1_700_000_000_000_000, 1, 0)
        body += b"".join(struct.pack("<QQ", i, 0) for i in items)
    h = bytearray(head)
    h[:8] = b"LPKSHHRH"
    struct.pack_into("<QQ", h, 88, head, len(body))
    return bytes(h) + body


# ---------------- DFC's own reading ----------------
@linux_only
def test_reading_evidence_does_not_change_its_access_time(tmp_path):
    """Every read used to leave the time of access on the disk of the evidence: a write to it, and a wrong time in a later examination."""
    if not notes_reading(tmp_path):
        pytest.skip("this file system does not note the time of access")
    img, m = labfactory.build(labfactory.load_recipe("lab-fat-basic"), tmp_path)
    log = tmp_path / "system.journal"
    log.write_bytes(journal([{"MESSAGE": "hello", "_COMM": "test"}]))
    cid, left = case(), []

    def look(what, p):
        if os.stat(p).st_atime_ns != LONG_AGO:
            left.append(what)
        forget_reading(p)
    for p in (img, log):
        forget_reading(p)
        eid, j = add(cid, p)
        assert j["status"] == "done", j
        look(f"registering {p.name}", p)
        if p is log:
            assert run("artifacts", cid, eid)["status"] == "done"
            look("reading the journal", p)
            continue
        off = next(f["offset"] for f in c.get(f"/api/evidence/{eid}/fs").json()["filesystems"] if f["fs"])
        look("file systems", p)
        for path in (f"files?offset={off}", f"deleted?offset={off}", "hex?start=0&length=512", "search_bytes?q=FAT", "triage"):
            assert c.get(f"/api/evidence/{eid}/{path}").status_code == 200, path
            look(path, p)
        for kind, params in (("recover_deleted", {"offset": off}), ("carve", {}), ("image", {}), ("timeline", {}), ("artifacts", {}), ("hash_evidence", {})):
            j = run(kind, cid, eid, **params)
            assert j["status"] == "done", (kind, j["message"])
            look(kind, p)
    assert left == []
    assert sha(img) == m["image_sha256"]


@linux_only
def test_every_part_of_an_e01_is_read_without_a_trace(tmp_path):
    if not shutil.which("ewfacquire") or not notes_reading(tmp_path):
        pytest.skip("needs ewfacquire, and a file system that notes the time of access")
    first, second = e01(tmp_path)
    for p in (first, second):
        forget_reading(p)
    img = disk.open_image(str(first))
    assert len(img.read(0, img.get_size())) == img.get_size()
    img.close()
    assert [os.stat(p).st_atime_ns for p in (first, second)] == [LONG_AGO] * 2


@linux_only
def test_evidence_of_another_account_can_still_be_read(tmp_path, monkeypatch):
    """Reading without a trace is only allowed to the owner of the file. DFC then reads as before."""
    p, real = tmp_path / "ev.dd", os.open
    p.write_bytes(b"abc")

    def only_the_owner(path, flags, *a, **k):
        if flags & os.O_NOATIME:
            raise PermissionError(1, "Operation not permitted")
        return real(path, flags, *a, **k)
    monkeypatch.setattr(safety.os, "open", only_the_owner)
    assert disk.hash_file(p)["sha256"] == hashlib.sha256(b"abc").hexdigest()


# ---------------- the tools that DFC starts ----------------
@pytest.mark.skipif(not landlock(), reason="this kernel has no Landlock")
def test_no_tool_can_write_to_the_evidence(tmp_path):
    """The tools read files that somebody else made. Whatever a hole in one of them lets happen, the evidence stays as it is."""
    ev, out = tmp_path / "ev.dd", tmp_path / "out"
    ev.write_bytes(b"evidence")
    out.mkdir()
    r = engines.run_on(ev, ["/bin/sh", "-c", 'echo changed > "$0"; echo x > "$1/result"; echo x > "$2/elsewhere"; true', str(ev), str(out), str(tmp_path)],
                       timeout=20, writes=out)
    assert ev.read_bytes() == b"evidence" and len(re.findall("Permission denied|Read-only file system", r.stderr)) == 2
    assert (out / "result").exists() and not (tmp_path / "elsewhere").exists()
    engines.run_on(ev, ["/bin/sh", "-c", 'echo changed > "$0"; rm -f "$0"; true', str(ev)], timeout=20)
    assert ev.read_bytes() == b"evidence"


def own_view():
    """Whether this system lets DFC mount the evidence read-only for a tool."""
    if winplat.IS_WINDOWS:
        return False
    with tempfile.NamedTemporaryFile() as f:
        r = subprocess.run([sys.executable, "-I", "-S", readonly.__file__, json.dumps({"writes": [], "evidence": [f.name]}), "/bin/sh", "-c", 'grep -c "$0" /proc/self/mountinfo', f.name],
                           capture_output=True, text=True)
    return r.stdout.strip() == "1"


@pytest.mark.skipif(not own_view(), reason="this system does not allow it")
def test_a_tool_cannot_write_to_evidence_beside_its_results(tmp_path):
    """Copies of a case lie in one folder: the registered first one beside the next, and the tool may write in that folder. All parts count."""
    parts = [tmp_path / "ev.001", tmp_path / "ev.002"]
    for p in parts:
        p.write_bytes(b"evidence")
        forget_reading(p)
    engines.run_on(parts[0], ["/bin/sh", "-c", 'cat "$0" ev.002 > /dev/null; for f in "$0" ev.002; do echo changed > $f; rm -f $f; mv result $f; done; echo x > result; true', str(parts[0])],
                   timeout=20, writes=tmp_path, cwd=tmp_path)
    assert (tmp_path / "result").exists()
    assert [(p.read_bytes() if os.stat(p).st_atime_ns == LONG_AGO else "read") for p in parts] == [b"evidence"] * 2 or not notes_reading(tmp_path)
    assert "result" in engines.run_on(parts[0], ["/bin/sh", "-c", "ls /proc/$$/ns/mnt >/dev/null; ls", str(parts[0])], timeout=20, cwd=tmp_path).stdout
    mounts = Path("/proc/self/mountinfo").read_text()
    assert str(tmp_path) not in mounts  # nothing of it is seen outside the tool


@linux_only
@pytest.mark.skipif(not landlock(), reason="this kernel has no Landlock")
@pytest.mark.parametrize("tool", ["photorec", "ddrescue", "ewf_tools"])
def test_without_a_view_of_its_own_a_tool_still_cannot_reach_other_evidence(tmp_path, monkeypatch, tool):
    """Also without the view of its own. The tools work in an empty folder, or may write to exactly two files."""
    src, other, fake = tmp_path / "src.dd", tmp_path / "other.dd", tmp_path / "tool"
    src.write_bytes(b"x" * 5120)
    other.write_bytes(b"other evidence")
    fake.write_text(f"""#!/bin/sh
echo changed > {other}; echo changed > {src}; rm -f {other} {src}; echo x > {tmp_path}/new
case {tool} in
  photorec) mkdir recup.1; echo log > photorec.log; echo good > recup.1/f0.txt; echo "<dfxml><fileobject><filename>f0.txt</filename><filesize>5</filesize></fileobject></dfxml>" > recup.1/report.xml;;
  ddrescue) while [ $# -gt 3 ]; do shift; done; cat "$1" > "$2"; printf '0x0 + 1\n0x0 0x1400 +\n' > "$3";;
  ewf_tools) while [ "$1" != -t ]; do shift; done; echo one > "$2.E01"; echo two > "$2.E02";;
esac
""")
    fake.chmod(0o755)
    monkeypatch.setattr(adapters, "require", lambda name: {"path": str(fake), "version": "0"})
    monkeypatch.setattr(engines, "_files_of", lambda e: [])  # no view of its own
    for n in ("photorec.log", "photorec.1.log"):  # left by a run that found nothing
        (tmp_path / n).write_text("old")
    for _ in range(2 if tool == "photorec" else 1):
        if tool == "photorec":
            files, _ = adapters.photorec_carve(str(src), tmp_path)
            assert [Path(f["out"]).read_text() for f in files] == ["good\n"]
        elif tool == "ddrescue":
            adapters.ddrescue_image(str(src), tmp_path / "copy.dd")
            assert (tmp_path / "copy.dd").read_bytes() == src.read_bytes()
        else:
            adapters.ewf_acquire(str(src), tmp_path / "copy")
            assert (tmp_path / "copy.E02").read_text() == "two\n"
    assert other.read_bytes() == b"other evidence" and src.read_bytes() == b"x" * 5120 and not (tmp_path / "new").exists()
    assert not list(tmp_path.glob(".dfc-*"))
    if tool == "photorec":
        assert {p.name for p in tmp_path.glob("recup.*")} == {"recup.1", "recup.2"}  # the results of a run before stay
        assert [(tmp_path / f"photorec{n}.log").read_text() for n in ("", ".1", ".2", ".3")] == ["old", "old", "log\n", "log\n"]


@pytest.mark.skipif(not winplat.IS_WINDOWS, reason="Win32 behaviour")
def test_nobody_writes_to_the_evidence_while_a_tool_reads_it(tmp_path):
    ev = tmp_path / "ev.dd"
    ev.write_bytes(b"evidence")
    code = "import sys\ntry: open(sys.argv[1], 'r+b').write(b'changed')\nexcept OSError as x: print(type(x).__name__)"
    r = engines.run_on(ev, [sys.executable, "-c", code, str(ev)], timeout=60)
    assert ev.read_bytes() == b"evidence" and "PermissionError" in r.stdout


@linux_only
def test_testdisk_does_not_run_when_it_could_write(tmp_path, monkeypatch):
    """It opens the evidence for writing even to list partitions. Without Landlock nothing would stop it."""
    ev, started = tmp_path / "ev.dd", []
    ev.write_bytes(bytes(1 << 20))
    monkeypatch.setattr(readonly, "possible", lambda: False, raising=False)
    monkeypatch.setattr(adapters, "require", lambda name: {"path": "/bin/true", "version": "0"})
    monkeypatch.setattr(adapters, "run", lambda a, **k: started.append(a))
    with pytest.raises(RuntimeError, match="Landlock"):
        adapters.testdisk_analyze(str(ev))
    assert not started
    ev.chmod(0o400)
    if os.geteuid():  # nobody can write to it now, TestDisk neither
        with pytest.raises(RuntimeError, match="could not read"):
            adapters.testdisk_analyze(str(ev))
        assert started


@linux_only
def test_photorec_results_are_only_taken_from_its_own_folder(tmp_path, monkeypatch):
    """The names in its report can come from inside the evidence: "../../secret" would be shown as a recovered file."""
    fake, ev, secret = tmp_path / "photorec", tmp_path / "ev.dd", tmp_path / "secret.txt"
    ev.write_bytes(b"x" * 512)
    secret.write_text("not a recovered file")
    fake.write_text(f"""#!/bin/sh
mkdir recup.1 && cd recup.1 && echo good > f0.txt && ln -s {secret} f1.txt
row() {{ echo "<fileobject><filename>$1</filename><filesize>4</filesize><byte_runs><byte_run offset='0' img_offset='0' len='4'/></byte_runs></fileobject>"; }}
(echo "<dfxml>"; row f0.txt; row f1.txt; row ../../secret.txt; row {secret}; echo "</dfxml>") > report.xml
""")
    fake.chmod(0o755)
    monkeypatch.setattr(adapters, "require", lambda name: {"path": str(fake), "version": "0"})
    files, _ = adapters.photorec_carve(str(ev), tmp_path / "out")
    assert [Path(f["out"]).name for f in files] == ["f0.txt"]


# ---------------- files that DFC makes itself and that become evidence ----------------
def test_a_lab_image_that_is_evidence_is_not_built_again(monkeypatch):
    """A new version of DFC with a changed recipe wrote over the registered image: its hash no longer matched, and nobody had done anything wrong."""
    recipe = json.loads(json.dumps(labfactory.load_recipe("lab-fat-basic")))
    path, _ = labfactory.build(recipe)
    eid, _ = add(case(), path)
    before = sha(path), os.stat(path).st_mtime_ns
    changed = {**recipe, "seed": 4711}
    monkeypatch.setattr(labfactory, "load_recipe", lambda rid: changed)
    j = jobs.wait(c.post("/api/jobs", json={"kind": "build_lab", "case_id": services.evidence(eid)["case_id"], "params": {"recipe": "lab-fat-basic"}}).json()["id"])
    assert (sha(path), os.stat(path).st_mtime_ns) == before, j
    assert j["status"] == "done" and j["result"]["sha256"] == before[0]


def test_a_lab_image_appears_complete_or_not_at_all(tmp_path, monkeypatch):
    recipe = labfactory.load_recipe("lab-fat-basic")
    path, m = labfactory.build(recipe, tmp_path)
    real = Path.write_text

    def full_disk(self, *a, **k):
        if "manifest" in self.name or self.name.endswith(".json"):
            raise OSError(28, "No space left on device")
        return real(self, *a, **k)
    monkeypatch.setattr(Path, "write_text", full_disk)
    with pytest.raises(OSError):
        labfactory.build({**recipe, "seed": 4711}, tmp_path)
    assert sha(path) == m["image_sha256"]  # the image and its answers still belong together
    assert sorted(p.name for p in tmp_path.iterdir()) == [path.name, path.with_suffix(".manifest.json").name]


@pytest.mark.parametrize("bad", ["../evil", "..\\evil", "/etc/passwd", "", "a/b", "x" * 200])
def test_the_name_of_a_lab_is_not_a_path(bad):
    with pytest.raises(ValueError):
        labfactory.load_recipe(bad)


# ---------------- an image in several files ----------------
NAMES = [["a.001", "a.002", "a.003"], ["b.000", "b.001"], ["c_001", "c_002"], ["d_000", "d_001"], ["e.aa", "e.ab"], ["f.AAA", "f.AAB"], ["xaa", "xab"], ["h.01", "h.02"],
         ["k.dmg", "k.002.dmgpart"], ["l.bin", "l(2).bin"], ["i.1", "i.2"], ["n.0001", "n.0002"], ["paaa", "paab"], ["s.dd", "s.002"], ["one.001"], ["one.bin"]]


@pytest.mark.parametrize("names", NAMES, ids=lambda n: n[0])
def test_an_image_in_parts_is_read_whole(tmp_path, names):
    """DFC reads the parts itself, so that no trace stays on their disk. It must find the same ones as The Sleuth Kit."""
    content = [os.urandom(70_000 + i) for i in range(len(names))]
    for n, b in zip(names, content):
        (tmp_path / n).write_bytes(b)
        forget_reading(tmp_path / n)
    img, tsk = disk.open_image(str(tmp_path / names[0])), disk.pytsk3.Img_Info(str(tmp_path / names[0]))
    size = tsk.get_size()
    assert img.get_size() == size
    if not winplat.IS_WINDOWS and notes_reading(tmp_path):
        img.read(0, size)
        assert all(os.stat(tmp_path / n).st_atime_ns == LONG_AGO for n in names)
    for off, n in ((0, size), (69_990, 20), (size - 5, 5), (size - 5, 50), (size - 1, 1)):
        assert img.read(off, n) == b"".join(content)[:size][off:off + n], (off, n)


def test_an_image_in_many_parts(tmp_path, monkeypatch):
    """A process may have 1,024 files open, and an argument may be 128 KB long."""
    monkeypatch.setattr(disk, "OPEN_FILES", 3)
    deep = tmp_path / ("d" * (20 if winplat.IS_WINDOWS else 200))  # a Windows path ends at 260 characters
    deep.mkdir()
    for i in range(700):
        (deep / f"ev.{i + 1:03d}").write_bytes(bytes([i % 251]) * 10)
    first = deep / "ev.001"
    img = disk.open_image(str(first))
    want = b"".join(bytes([i % 251]) * 10 for i in range(700))
    assert img.read(0, 7000) == want and img.read(3995, 20) == want[3995:4015] and img.read(5, 1) == b"\0"
    if not winplat.IS_WINDOWS:
        assert len(img._files._open) == 3
        assert engines.run_on(first, ["/bin/sh", "-c", "echo ran", str(first)], timeout=20).stdout == "ran\n"
    img.close()


@linux_only
@pytest.mark.skipif(not engines.detect("ewf_tools")["available"], reason="ewf-tools not installed")
def test_an_e01_in_many_segments(tmp_path, monkeypatch):
    """With more segments than may be open at once libewf opened them by itself, and noted it in each of them."""
    monkeypatch.setattr(disk, "OPEN_FILES", 2)
    raw = tmp_path / "raw.dd"
    raw.write_bytes(os.urandom(5 << 20))
    subprocess.run(["ewfacquire", "-u", "-q", "-S", "1048576", "-c", "none", "-t", str(tmp_path / "ev"), str(raw)], check=True, capture_output=True, stdin=subprocess.DEVNULL)
    segments = sorted(tmp_path.glob("ev.E*"))
    assert len(segments) >= 5
    for p in segments:
        forget_reading(p)
    img = disk.open_image(str(segments[0]))
    assert img.read(0, 5 << 20) == raw.read_bytes() and len(img._files._open) == 2
    img.close()
    assert not notes_reading(tmp_path) or all(os.stat(p).st_atime_ns == LONG_AGO for p in segments)


def open_after(monkeypatch, use):
    """How many evidence files are still open when `use` is over, without the help of the garbage collector."""
    real, seen = safety.evidence_file, []

    def counted(p):
        f = real(p)
        seen.append(weakref.ref(f))
        return f
    monkeypatch.setattr(safety, "evidence_file", counted)
    gc.collect()
    gc.disable()
    try:
        use()
        return len(seen), sum((f := r()) is not None and not f.closed for r in seen)
    finally:
        gc.enable()


def test_evidence_is_closed_when_nobody_reads_it_any_more(tmp_path, monkeypatch):
    """The parts of an image pointed to each other in a circle. They stayed open until Python happened to look for circles: the disk with the evidence
    could not be unmounted, and every page of an image in 100 parts left 100 files open."""
    lab = labfactory.build(labfactory.load_recipe("lab-fat-basic"), tmp_path)[0].read_bytes()
    n = -(-len(lab) // 5)
    paths = [tmp_path / f"ev.{i + 1:03d}" for i in range(5)]
    for i, p in enumerate(paths):
        p.write_bytes(lab[i * n:(i + 1) * n])

    def look():
        for _ in range(3):
            img = disk.FileImg(*map(str, paths))
            assert disk.volumes(img)["partitions"] and disk.list_files(img, disk.filesystems(img)["filesystems"][0]["offset"])
    opened, still = open_after(monkeypatch, look)
    assert opened == 15 and still == 0


@pytest.mark.skipif(not engines.detect("ewf_tools")["available"], reason="ewf-tools not installed")
def test_an_e01_is_closed_when_nobody_reads_it_any_more(tmp_path, monkeypatch):
    raw = tmp_path / "raw.dd"
    raw.write_bytes(os.urandom(3 << 20))
    first, _, _ = adapters.ewf_acquire(str(raw), tmp_path / "ev", case_number="1", description="d")
    monkeypatch.setattr(safety, "IS_WINDOWS", False)  # there libewf opens the files itself

    def look():
        for _ in range(3):
            assert disk.EwfImg(str(first)).read(0, 3 << 20) == raw.read_bytes()
    opened, still = open_after(monkeypatch, look)
    assert opened == 3 and still == 0


@pytest.mark.skipif(not winplat.IS_WINDOWS, reason="Win32 behaviour")
def test_an_image_in_parts_on_a_very_long_path(tmp_path):
    """Beyond 260 characters only the first file was read, and its copy was called the same as the source."""
    deep = Path(winplat.extended(tmp_path / ("a" * 120) / ("b" * 120)))
    os.makedirs(deep)
    content = [os.urandom(1 << 20) for _ in range(3)]
    for i, b in enumerate(content):
        (deep / f"split.{i + 1:03d}").write_bytes(b)
    cid = case("long")
    eid, j = add(cid, deep / "split.001")
    assert j["status"] == "done"
    img = disk.open_image(services.evidence(eid)["path"])
    assert img.read(0, img.get_size()) == b"".join(content)
    img.close()
    assert run("image", cid, eid)["status"] == "failed"  # a copy already
    b = bytearray(content[2])
    b[5] ^= 1
    (deep / "split.003").write_bytes(b)
    j = jobs.wait(c.post(f"/api/evidence/{eid}/verify").json()["job"])
    assert j["result"]["verify"] is False and "split.003" in json.dumps(j["result"])


def test_many_threads_read_one_image(tmp_path, monkeypatch):
    monkeypatch.setattr(disk, "OPEN_FILES", 2)
    for i in range(12):
        (tmp_path / f"ev.{i + 1:03d}").write_bytes(bytes([i]) * 1000)
    paths = [str(tmp_path / f"ev.{i + 1:03d}") for i in range(12)]
    img, whole = disk.FileImg(*paths), b"".join(bytes([i]) * 1000 for i in range(12))
    with ThreadPoolExecutor(8) as pool:
        assert all(pool.map(lambda at: img.read(at, 700) == whole[at:at + 700], [i * 37 % 12000 for i in range(4000)]))
    img.close()


@linux_only
def test_a_part_that_cannot_be_read_is_said_at_once(tmp_path):
    for n in "12":
        (tmp_path / f"ev.00{n}").write_bytes(bytes(1000))
    (tmp_path / "ev.002").chmod(0)
    if os.geteuid():
        with pytest.raises(PermissionError):
            disk.open_image(str(tmp_path / "ev.001"))


def test_a_file_that_turns_up_later_is_no_part_of_the_evidence(tmp_path):
    """Another disk's .002 beside a single .001: the image is suddenly twice as long, and the check said "match"."""
    first, stranger = tmp_path / "disk.001", tmp_path / "disk.002"
    first.write_bytes(bytes(1 << 20))
    cid = case()
    eid, _ = add(cid, first)
    stranger.write_bytes(b"y" * (1 << 20))
    j = run("hash_evidence", cid, eid)
    assert j["result"]["verify"] is False and "disk.002" in j["result"]["limits"][0]
    stranger.unlink()
    assert run("hash_evidence", cid, eid)["result"]["verify"] is True


@pytest.mark.parametrize("engine", ["", "ddrescue", "e01"])
def test_a_split_image_is_not_copied_as_its_first_part(tmp_path, engine):
    """All three engines copied ev.001 alone and said that the copy was the same as the source."""
    for n in ("ev.001", "ev.002"):
        (tmp_path / n).write_bytes(os.urandom(1 << 20))
    cid = case()
    eid, _ = add(cid, tmp_path / "ev.001")
    j = run("image", cid, eid, engine=engine)
    assert j["status"] == "failed" and "copy already" in j["message"]


@pytest.mark.parametrize("kind", ["raw", "vmdk"])
def test_a_change_in_a_later_file_is_found(tmp_path, kind):
    """Only ev.001 was hashed: a change in ev.002 passed the check."""
    if kind == "raw":
        first, second = tmp_path / "ev.001", tmp_path / "ev.002"
        first.write_bytes(bytes(1 << 20))
    else:
        first, second = tmp_path / "ev.vmdk", tmp_path / "ev-flat.vmdk"
        first.write_text('# Disk DescriptorFile\nversion=1\ncreateType="monolithicFlat"\nRW 2048 FLAT "ev-flat.vmdk" 0\nRW 1 FLAT "../elsewhere" 0\n')
    second.write_bytes(bytes(1 << 20))
    cid = case()
    eid, _ = add(cid, first)
    assert run("hash_evidence", cid, eid)["result"]["verify"] is True
    assert str(second) in services.registered_files()
    second.write_bytes(bytes((1 << 20) - 1) + b"x")
    j = run("hash_evidence", cid, eid)
    assert j["result"]["verify"] is False and second.name in json.dumps(j["result"])


def e01(folder):
    raw = folder / "raw.dd"
    raw.write_bytes(os.urandom(3 << 20))
    r = engines.run([engines.which("ewfacquire"), "-u", "-c", "none", "-S", "1500000", "-t", "ev", raw.name], cwd=folder)
    parts = sorted(folder.glob("ev.E*"))
    assert len(parts) >= 2, r.stdout + r.stderr
    return parts[:2]


@pytest.mark.skipif(not engines.which("ewfacquire"), reason="ewfacquire not installed")
@pytest.mark.parametrize("registered_before", [False, True], ids=["new evidence", "evidence of an older version"])
def test_a_change_in_the_second_file_of_an_e01_is_found(tmp_path, registered_before):
    """Only ev.E01 was hashed: a change in ev.E02, where most of the disk is, passed the check."""
    first, second = e01(tmp_path)
    cid = case()
    eid, j = add(cid, first)
    assert j["status"] == "done"
    assert services.evidence(eid)["sha256"] == sha(first)  # what `sha256sum ev.E01` says, as before
    if registered_before:
        db.ex("DELETE FROM evidence_parts")
        j = run("hash_evidence", cid, eid)
        assert j["result"]["verify"] is True and "ev.E02" in json.dumps(c.get(f"/api/evidence/{eid}").json(), ensure_ascii=False)
        assert j["result"]["limits"]  # says that an earlier change cannot be told
    assert run("hash_evidence", cid, eid)["result"]["verify"] is True
    b = bytearray(second.read_bytes())
    b[len(b) // 2] ^= 1
    second.write_bytes(b)
    j = run("hash_evidence", cid, eid)
    assert j["result"]["verify"] is False and "ev.E02" in json.dumps(j["result"])


# ---------------- what is saved ----------------
def test_a_result_that_does_not_fit_leaves_nothing_behind(tmp_path, monkeypatch):
    """A file system in the evidence can claim any size for a file. It was collected in memory first, and then filled the disk."""
    src = tmp_path / "ev.dd"
    src.write_bytes(b"x")
    out = tmp_path / "out"
    out.mkdir()
    monkeypatch.setattr(safety.shutil, "disk_usage", lambda p: type("Usage", (), {"free": (5 << 20) - sum(x.stat().st_size for x in out.iterdir())}))
    asked = []

    def endless():
        while True:
            asked.append(1)
            yield bytes(1 << 20)
    with pytest.raises(OSError, match="No space"):
        safety.save_result(out / "big.bin", endless(), src)
    assert len(asked) <= 6 and list(out.iterdir()) == []


def _make_ext4(image, *args):
    # Windows ships mke2fs.exe. Explicitly select ext4 and use relative names for Cygwin.
    flags = ["-t", "ext4"] if winplat.IS_WINDOWS else []
    engines.run([engines.which("mkfs.ext4"), *flags, "-q", "-F", *args], cwd=image.parent, check=True)


def test_a_recovered_file_is_not_collected_in_memory(tmp_path):
    if not engines.which("mkfs.ext4"):
        pytest.skip("needs mkfs.ext4")
    import tracemalloc
    folder, img = tmp_path / "in", tmp_path / "ev.img"
    folder.mkdir()
    with open(folder / "sparse.bin", "wb") as f:
        f.truncate(96 << 20)
    _make_ext4(img, "-d", folder.name, img.name, "32M")
    i = disk.open_image(str(img))
    ino = next(f.info.meta.addr for p, f in disk.walk(disk.pytsk3.FS_Info(i)) if p.endswith("sparse.bin"))
    tracemalloc.start()
    r = disk.recover(i, 0, [ino], tmp_path / "out", str(img))
    peak = tracemalloc.get_traced_memory()[1]
    tracemalloc.stop()
    assert r[0]["size"] == 96 << 20 and Path(r[0]["out"]).stat().st_size == 96 << 20
    assert peak < 24 << 20, f"{peak >> 20} MiB"


@linux_only
@pytest.mark.skipif(not engines.detect("photorec")["available"], reason="PhotoRec not installed")
def test_photorec_finds_more_than_one_folder_holds(tmp_path):
    """It starts a new folder after 500 files, and its report names those with their folder."""
    import zlib

    def png():
        part = lambda t, d: struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d))
        return b"\x89PNG\r\n\x1a\n" + part(b"IHDR", struct.pack(">IIBBBBB", 10, 10, 8, 2, 0, 0, 0)) + part(b"IDAT", zlib.compress(b"".join(
            b"\0" + os.urandom(30) for _ in range(10)))) + part(b"IEND", b"")
    pics = [png() for _ in range(700)]
    src = tmp_path / "ev.dd"
    src.write_bytes(b"".join(p + bytes(-len(p) % 512 + 512) for p in pics))
    for again in range(2):
        files, _ = adapters.photorec_carve(str(src), tmp_path / "out", ["png"])
        assert {f["sha256"] for f in files} == {hashlib.sha256(p).hexdigest() for p in pics}
        assert all(Path(f["out"]).stat().st_size == f["size"] for f in files)
    assert {p.name for p in (tmp_path / "out").iterdir()} == {"recup.1", "recup.2", "recup.3", "recup.4", "photorec.log", "photorec.3.log"}


@linux_only
def test_what_photorec_found_until_it_was_stopped_stays(tmp_path, monkeypatch):
    fake, src = tmp_path / "photorec", tmp_path / "ev.dd"
    src.write_bytes(b"x")
    fake.write_text("#!/bin/sh\nmkdir recup.1; echo found > recup.1/f0.txt; exec sleep 30\n")
    fake.chmod(0o755)
    monkeypatch.setattr(adapters, "require", lambda name: {"path": str(fake), "version": "0"})
    with pytest.raises(subprocess.TimeoutExpired):
        adapters.photorec_carve(str(src), tmp_path / "out", timeout=2)
    assert (tmp_path / "out" / "recup.1" / "f0.txt").read_text() == "found\n"


def test_an_unreadable_entry_does_not_end_the_recovery(tmp_path):
    img, m = labfactory.build(labfactory.load_recipe("lab-fat-basic"), tmp_path)
    i, errors = disk.open_image(str(img)), []
    off = next(f["offset"] for f in disk.filesystems(i)["filesystems"] if f["fs"])
    good = next(f["inode"] for f in disk.list_files(i, off) if f.get("size"))
    assert [x["inode"] for x in disk.recover(i, off, [10**9, good], tmp_path / "out", str(img), errors)] == [good]
    assert len(errors) == 1


@pytest.mark.skipif(not (engines.which("mkfs.ext4") and engines.which("debugfs")), reason="e2fsprogs not installed")
def test_a_bad_place_of_the_image_does_not_end_the_recovery(tmp_path):
    """An image on a failing disk: the files that can be read are still recovered."""
    img, errors, content = tmp_path / "ev.dd", [], [os.urandom(3 << 20) for _ in range(3)]
    img.write_bytes(bytes(32 << 20))
    _make_ext4(img, img.name)
    for n, b in enumerate(content):
        (tmp_path / f"f{n}").write_bytes(b)
        engines.run([engines.which("debugfs"), "-w", "-R", f"write f{n} f{n}", img.name], cwd=tmp_path, check=True)
    # Only the Python-backed image reader exposes a replaceable read method for fault injection.
    i = disk.FileImg(str(img)) if winplat.IS_WINDOWS else disk.open_image(str(img))
    bad = img.read_bytes().index(content[1][2 << 20:][:4096])
    files, read = [f["inode"] for f in disk.list_files(i, 0) if f.get("size") == 3 << 20], i.read

    def failing(at, size):
        if at <= bad < at + size:
            raise OSError(5, "Input/output error")
        return read(at, size)
    i.read = failing
    assert [x["inode"] for x in disk.recover(i, 0, files, tmp_path / "out", str(img), errors)] == [files[0], files[2]]
    assert len(errors) == 1 and len(list((tmp_path / "out").iterdir())) == 2


def test_a_file_that_cannot_fit_is_left_out_and_named(tmp_path, monkeypatch):
    img, m = labfactory.build(labfactory.load_recipe("lab-fat-basic"), tmp_path)
    i = disk.open_image(str(img))
    off = next(f["offset"] for f in disk.filesystems(i)["filesystems"] if f["fs"])
    files = sorted((f for f in disk.list_files(i, off) if f.get("size")), key=lambda f: f["size"])
    small, big, errors = files[0], files[-1], []
    monkeypatch.setattr(disk.shutil, "disk_usage", lambda p: type("Usage", (), {"free": big["size"] - 1}))
    r = disk.recover(i, off, [big["inode"], small["inode"]], tmp_path / "out", str(img), errors)
    assert [x["inode"] for x in r] == [small["inode"]] and len(errors) == 1 and f"{big['size']:,}" in errors[0]


def test_a_copy_that_was_only_partly_written_is_an_error(monkeypatch):
    """os.write() may store a part and say so only in its answer: the browser history was then read as if it had ended there."""
    real = os.write
    monkeypatch.setattr(browser.os, "write", lambda fd, b: real(fd, bytes(b)[:len(b) // 2 or 1]))
    data = bytes(range(256)) * 40
    p = browser._temp_copy(data, ".sqlite")
    try:
        assert Path(p).read_bytes() == data
    finally:
        os.unlink(p)


def test_the_block_map_of_a_file_without_a_time(monkeypatch):
    """The map answered with "internal error" for images whose deleted entries have no times left."""
    try:
        engines.run([engines.which("blkls") or sys.executable, "-V"])
    except OSError:  # Wine cannot start it; the map is then made from the files alone, as without the tool
        monkeypatch.setattr(engines, "which", lambda name: None)
    img, _ = labfactory.build(labfactory.load_recipe("lab-fat-basic"))
    eid, _ = add(case(), img)
    off = next(f["offset"] for f in c.get(f"/api/evidence/{eid}/fs").json()["filesystems"] if f["fs"])
    real = disk.deleted_with_recoverability

    def no_times(*a, **k):
        return [{x: v for x, v in d.items() if x != "mtime"} for d in real(*a, **k)]
    monkeypatch.setattr(disk, "deleted_with_recoverability", no_times)
    r = c.get(f"/api/evidence/{eid}/blockmap?offset={off}")
    assert r.status_code == 200, r.text
