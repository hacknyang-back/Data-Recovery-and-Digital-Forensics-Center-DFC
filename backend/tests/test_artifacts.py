"""Artifact parsers checked against real public samples (skipped if not fetched) and generated labs with known truth."""
import json
import os
import shutil
import sys
import time
import subprocess
from pathlib import Path

import pytest
import pytsk3

from dfc import config, datasets, disk, engines, labfactory, winplat
from dfc.artifacts import browser, linux, memory, windows

OFF = 1 << 20


def test_dataset_directory_is_isolated():
    samples = os.environ.get("DFC_TEST_DATASETS_DIR")
    allowed = Path(samples).resolve(strict=True) if samples else config.DATA_DIR / "datasets"
    assert datasets.root() == allowed
    assert datasets.root().samefile(allowed)
    if not samples:
        assert datasets.root().resolve(strict=True).parent == config.DATA_DIR


def need(name):
    if not datasets.available(name):
        pytest.skip(f"dataset {name} not fetched")
    return datasets.path(name)


@pytest.fixture(scope="module")
def labs(tmp_path_factory):
    d = tmp_path_factory.mktemp("labs")
    return {r: disk.open_image(labfactory.build(labfactory.load_recipe(r), d)[0])
            for r in ("lab-windows-user", "lab-linux-server", "lab-linux-desktop")}


def test_evtx_says_when_it_stopped_early():
    r = windows.evtx(need("security.evtx"), limit=100)
    assert r["cut"] and r["count"] + r["parse_errors"] == 100
    assert not windows.evtx(need("security.evtx"), limit=2261)["cut"]


def test_evtx_real_samples():
    assert len(windows.evtx(need("security.evtx"))["records"]) == 2261
    assert len(windows.evtx(need("system.evtx"))["records"]) == 1601


def test_registry_real_hive():
    r = windows.registry(need("NTUSER.DAT"))
    assert r["plugins"], "regipy plugins produced nothing"


def test_recycle_i_roundtrip():
    for v in (1, 2):
        raw = windows.make_recycle_i("C:\\Users\\a\\x.pdf", 1234, 1735779800, v)
        r = windows.recycle_i(raw)
        assert (r["version"], r["original_size"], r["deleted"], r["original_path"]) == \
               (v, 1234, 1735779800.0, "C:\\Users\\a\\x.pdf")


def test_windows_lab(labs):
    img = labs["lab-windows-user"]
    flagged = {t["path"] for t in windows.si_fn_times(img, OFF) if t["flags"]}
    assert flagged == {"/INVOICE.PDF"}  # only the timestomped file; no NTFS system files
    h = browser.find_browser_dbs(img, OFF)[0]
    assert h["browser"] == "Chromium" and [v["typed"] for v in h["visits"]] == [False, True, False]
    assert h["downloads"][0]["url"].endswith("sdelete64.zip")
    meta = {m["path"]: m for m in browser.scan_metadata(img, OFF)}
    assert meta["/SITE.JPG"]["exif"]["gps"] == {"lat": 37.5665, "lon": 126.978}
    assert meta["/PLAN.DOCX"]["ooxml"]["last_modified_by"] == "kim"


def test_linux_server_lab(labs):
    r = linux.analyze(labs["lab-linux-server"], OFF)  # year inferred from auth.log mtime, no hint
    assert r["auth"][0]["ts"] == 1735787401 and "mtime" in r["assumptions"][0]["en"]
    acc = {a["user"]: a["flags"] for a in r["accounts"]}
    assert {"ko": "UID 0 백도어 계정 의심", "en": "Possible UID 0 backdoor account"} in acc["sysupd"] and acc["root"] == []
    bf = r["brute_force"][0]
    assert (bf["ip"], bf["failures"], bf["then_success"]) == ("198.51.100.23", 6, ["deploy"])
    sus = {p["file"] for p in r["persistence"] if p["suspicious"]}
    assert sus == {"/etc/cron.d/sysupd", "/etc/systemd/system/sysupdate.service"}
    sus_cmds = [h["command"] for h in r["history"] if h["suspicious"]]
    assert any("wget" in c for c in sus_cmds) and "history -c" in sus_cmds and any("-u 0" in c for c in sus_cmds)


def test_linux_desktop_firefox(labs):
    h = browser.find_browser_dbs(labs["lab-linux-desktop"], OFF)[0]
    assert h["browser"] == "Firefox" and h["visits"][1]["url"].startswith("https://paste.example.net")


def matches_journalctl(data, path):
    mine = linux.journal_entries(data)
    out = subprocess.run(["journalctl", "--file", str(path), "-o", "json", "--no-pager"],
                         capture_output=True, text=True, check=True).stdout.splitlines()
    ref = sorted(int(json.loads(l)["__REALTIME_TIMESTAMP"]) for l in out)
    assert sorted(m["ts_us"] for m in mine) == ref  # every entry, exact µs timestamps
    return mine


def test_journal_matches_journalctl(pytestconfig):
    selected = pytestconfig.getoption("--host-journal")
    if not selected:
        pytest.skip("host journal requires explicit --host-journal=FILE")
    # journalctl --file accepts globs. Compare only one immutable archive.
    archive = Path(selected)
    if (not archive.match("system@*.journal") or any(c in selected for c in "*?[")
            or archive.is_symlink() or not archive.is_file()):
        pytest.fail("--host-journal requires one archived system@*.journal file")
    assert matches_journalctl(archive.read_bytes(), archive)


def test_no_host_journal_by_default(pytestconfig, monkeypatch):
    def unexpected_access(*args, **kwargs):
        pytest.fail("default journal test attempted filesystem or subprocess access")

    monkeypatch.setattr(pytestconfig.option, "host_journal", None)
    monkeypatch.setattr(sys.modules[__name__], "Path", unexpected_access)
    monkeypatch.setattr(subprocess, "run", unexpected_access)
    with pytest.raises(pytest.skip.Exception, match="host journal requires explicit"):
        test_journal_matches_journalctl(pytestconfig)


def test_journal_made_by_this_systemd_matches_journalctl(tmp_path):
    """Needs no log of this computer: systemd writes a file with known messages (compact and compressed since 252)."""
    remote = shutil.which("systemd-journal-remote") or "/usr/lib/systemd/systemd-journal-remote"
    if not Path(remote).exists() or not shutil.which("journalctl"):
        pytest.skip("systemd-journal-remote not installed")
    p, start = tmp_path / "a.journal", 1_735_700_000_000_000
    text = [f"line {i} " + "가나다 long message " * (i % 60) for i in range(700)]
    feed = "".join(f"__REALTIME_TIMESTAMP={start + i * 1_000_003}\n__MONOTONIC_TIMESTAMP={i + 1}\n_BOOT_ID={'ab' * 16}\nPRIORITY=6\n"
                   f"SYSLOG_IDENTIFIER=sshd\nMESSAGE={t}\n\n" for i, t in enumerate(text))
    subprocess.run([remote, "-o", str(p), "-"], input=feed.encode(), check=True, capture_output=True)
    mine = matches_journalctl(p.read_bytes(), p)
    assert len(mine) == 700
    said = {m["ts_us"]: m["fields"]["MESSAGE"] for m in mine}
    assert [said[start + i * 1_000_003].strip() for i in range(700)] == [t.strip() for t in text]


@pytest.mark.skipif(winplat.IS_WINDOWS or not engines.detect("volatility3")["available"], reason="Volatility 3 on Linux")
def test_volatility_works_for_an_account_that_never_ran_it(tmp_path, monkeypatch):
    """It makes a folder in the profile before anything else. DFC did not let it, and every memory analysis ended there."""
    dump, home, data = tmp_path / "a.mem", tmp_path / "home", tmp_path / "data"
    dump.write_bytes(bytes(4096))
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.delenv("XDG_CACHE_HOME", raising=False)
    monkeypatch.setattr(engines.config, "DATA_DIR", data)
    rows, cmd, err = memory.vol(dump, "frameworkinfo.FrameworkInfo")
    assert rows and err is None, err
    assert not list(home.iterdir()) and (data / "cache" / "volatility3").is_dir()
    (home / ".cache" / "volatility3" / "symbols").mkdir(parents=True)
    assert str(home / ".cache") in " ".join(memory.vol(dump, "frameworkinfo.FrameworkInfo")[1])  # symbols downloaded before are still found


def test_memory_volatility_real_sample():
    d = need("m57-pat-2009-12-05.mem")
    r = memory.analyze(d, plugins=["windows.pslist", "windows.psscan"])
    if "symbol server" in str(r["errors"]) and not reachable("msdl.microsoft.com"):
        pytest.skip("Volatility needs Microsoft's symbol server the first time, and this network does not reach it")
    assert not r["errors"], r["errors"]
    names = {p["ImageFileName"] for p in r["results"]["windows.pslist"]}
    assert {"explorer.exe", "lsass.exe", "win32dd2.exe"} <= names
    assert len(r["results"]["windows.pslist"]) == 33


def reachable(host):
    from urllib import error, request
    try:
        request.urlopen(f"https://{host}/download/symbols/", timeout=10)
    except error.HTTPError:
        return True  # it answered
    except OSError:
        return False
    return True


def test_ioc_scan_window_boundary(tmp_path):
    p = tmp_path / "m.bin"
    url = b"http://evil.example/payload"
    p.write_bytes(b"\0" * (1024 - 10) + url + b"\0" * 100)
    r = memory.ioc_scan(p, chunk=1024)  # URL straddles the 1 KiB chunk boundary
    assert r["urls"] == [(url.decode(), 1)]


def test_ioc_ip_confidence(tmp_path):
    p = tmp_path / "m.bin"
    p.write_bytes(b" 6.0.0.0 2.5.29.17 1.3.6.1 198.51.100.7 10.20.0.0 ")
    r = memory.ioc_scan(p)
    assert [x["ip"] for x in r["ipv4"]] == ["198.51.100.7", "10.20.0.0"]  # real network address kept
    assert {x["ip"] for x in r["ipv4_low"]} == {"6.0.0.0", "2.5.29.17", "1.3.6.1"}


def test_syslog_year_rollover():
    import calendar
    text = ("Dec 31 23:59:58 h sshd[1]: Accepted password for a from 10.0.0.1 port 1 ssh2\n"
            "Jan  1 00:00:02 h sshd[2]: Accepted password for b from 10.0.0.1 port 2 ssh2\n")
    ev, how = linux.auth_events(text, anchor_ts=calendar.timegm((2026, 1, 3, 0, 0, 0)))
    assert [time.gmtime(e["ts"]).tm_year for e in ev] == [2025, 2026] and "mtime" in how["en"]
    ev, _ = linux.auth_events(text, year=2030)  # analyst override, no anchor
    assert [time.gmtime(e["ts"]).tm_year for e in ev] == [2029, 2030]


PLASO_PF = {  # expected values from plaso tests/parsers/winprefetch.py (independent implementation)
    "CMD.EXE-087B4001.pf": ("CMD.EXE", "087B4001", "24CB074B", 1362910309.28125),
    "PING.EXE-B29F6629.pf": ("PING.EXE", "B29F6629", "AC036525", 1333738855.9329556, 14),
    "WUAUCLT.EXE-830BCC14.pf": ("WUAUCLT.EXE", "830BCC14", "AC036525", 1331846259.8079963, 25),
    "NOTEPAD.EXE-D8414F97.pf": ("NOTEPAD.EXE", "D8414F97", None, None, 2),  # Win10 MAM-compressed
}


@pytest.mark.parametrize("name", list(PLASO_PF))
def test_prefetch_matches_plaso(name):
    exp = PLASO_PF[name]
    r = windows.prefetch(need(name))
    assert (r["executable"], r["hash"]) == exp[:2]
    if exp[2]:
        assert r["volumes"][0]["serial"] == exp[2] and abs(r["last_runs"][0] - exp[3]) < 1e-5
    if len(exp) > 4:
        assert r["run_count"] == exp[4]


def test_lnk_matches_plaso():
    r = windows.lnk(need("NeroInfoTool.lnk"))
    assert r["local_path"] == "C:\\Program Files (x86)\\Nero\\Nero 9\\Nero InfoTool\\InfoTool.exe"
    assert (r["target_size"], r["drive_serial"], r["target_created"]) == (4635160, 0x70ECFA33, 1244232800.0)


def test_e01_external_matches_tsk_cli():
    from dfc import engines
    p = need("plaso-image.E01")
    if not engines.detect("tsk_cli")["available"]:
        pytest.skip("fls not available")
    img = disk.open_image(p)
    fs = pytsk3.FS_Info(img, offset=0)
    mine = sorted(path.lstrip("/") for path, f in disk.walk(fs) if f.info.meta)
    out = engines.run([engines.which("fls"), "-r", "-p", "-u", str(p)], timeout=60).stdout
    theirs = sorted(l.split("\t", 1)[1] for l in out.splitlines() if "\t" in l and "$OrphanFiles" not in l)
    assert set(theirs) <= set(mine) and len(theirs) > 3


def test_e01_roundtrip_identical(tmp_path, labs):
    from dfc import engines
    from dfc.engines import adapters
    if not engines.detect("ewf_tools")["available"]:
        pytest.skip("ewf-tools not available")
    raw = next(tmp_path.parent.glob("labs*/lab-windows-user.img"))
    e01, _, _ = adapters.ewf_acquire(raw, tmp_path / "w")
    v, _ = adapters.ewf_verify(e01)
    assert v["ok"] and v["md5_stored"] == v["md5_calculated"] == disk.hash_file(raw)["md5"]
    damaged = tmp_path / "damaged.E01"
    b = bytearray(Path(e01).read_bytes())
    b[len(b) // 2] ^= 0xFF
    damaged.write_bytes(b)
    assert not adapters.ewf_verify(damaged)[0]["ok"]  # one flipped byte is noticed
    a, b = disk.open_image(raw), disk.open_image(e01)
    g = lambda i: [(d["path"], d["grade"]) for d in disk.deleted_with_recoverability(i, OFF)]
    assert g(a) == g(b) and disk.read_file(a, OFF, g(a) and disk.deleted_with_recoverability(a, OFF)[0]["inode"]) == \
        disk.read_file(b, OFF, disk.deleted_with_recoverability(b, OFF)[0]["inode"])


@pytest.mark.parametrize("name,kind", [("NeroInfoTool.lnk", "lnk"), ("CMD.EXE-087B4001.pf", "prefetch")])
def test_standalone_windows_artifact_evidence(name, kind):
    """A bare LNK / Prefetch file registered as evidence is recognised and parsed by the artifacts job."""
    from dfc import jobs, services
    p = need(name)
    assert disk.image_kind(p) == kind
    cid = services.create_case("standalone " + name, "")
    eid, _ = services.add_evidence(cid, p, label=name)
    j = jobs.wait(jobs.submit("artifacts", {"evidence_id": eid}, case_id=cid), timeout=120)
    assert j["status"] == "done", j
    w = j["result"]["partitions"][0]["windows"]
    assert len(w[kind]) == 1
    if kind == "lnk":
        assert w["lnk"][0]["target_size"] == 4635160
    else:
        assert w["prefetch"][0]["executable"] == "CMD.EXE" and w["prefetch"][0]["last_runs"]
