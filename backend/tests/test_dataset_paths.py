"""No shared examples, real journals or system settings needed."""
import ctypes
import os
import subprocess
from pathlib import Path

import pytest

from conftest import samples_dir
from dfc import datasets


def test_default_and_explicit_samples_do_not_mix(tmp_path, monkeypatch):
    default = samples_dir(tmp_path, None)
    other = tmp_path / "한글 synthetic samples"
    other.mkdir()
    (other / "system.evtx").write_bytes(b"synthetic")
    assert not default.samefile(other)
    monkeypatch.setenv("DFC_DATASETS_DIR", str(default))
    assert not datasets.available("system.evtx")
    monkeypatch.setenv("DFC_DATASETS_DIR", str(samples_dir(tmp_path, str(other))))
    assert datasets.path("system.evtx").read_bytes() == b"synthetic"
    with pytest.raises(ValueError):
        datasets.path("../system.evtx")


@pytest.mark.parametrize("bad", ["", "  ", "relative", ".", ".."])
def test_bad_dataset_override(tmp_path, bad):
    with pytest.raises(ValueError):
        samples_dir(tmp_path, bad)


def test_missing_or_file_override_never_falls_back(tmp_path):
    target = tmp_path / "not a directory"
    with pytest.raises(FileNotFoundError):
        samples_dir(tmp_path, str(target))
    target.touch()
    with pytest.raises(ValueError):
        samples_dir(tmp_path, str(target))


def test_alias_does_not_authorize_a_redirect(tmp_path):
    target = tmp_path / "other"
    target.mkdir()
    link = tmp_path / "datasets"
    if os.name == "nt":
        subprocess.run(["cmd", "/d", "/c", "mklink", "/J", str(link), str(target)], check=True)
    else:
        link.symlink_to(target, target_is_directory=True)
    assert link.samefile(target)
    for selected in (None, str(link)):
        with pytest.raises(ValueError):
            samples_dir(tmp_path, selected)
    (target / "nested").mkdir()
    with pytest.raises(ValueError):
        samples_dir(tmp_path, str(link / "nested"))


def test_simulated_short_parent(tmp_path, monkeypatch):
    short = tmp_path / "SAMPLE~1"
    long = tmp_path / "sample directory"
    long.mkdir()
    resolve = Path.resolve
    monkeypatch.setattr(Path, "resolve", lambda p, strict=False: resolve(long if p == short else p, strict=strict))
    assert samples_dir(short, None) == long / "datasets"


@pytest.mark.skipif(os.name != "nt", reason="Windows 8.3 names")
def test_real_short_dataset_name(tmp_path):
    long = tmp_path / "합성 samples for regression"
    long.mkdir()
    short = ctypes.create_unicode_buffer(32768)
    n = ctypes.windll.kernel32.GetShortPathNameW(str(long), short, len(short))
    assert 0 < n < len(short)
    if Path(short.value) == long:
        pytest.skip("no separate short name on this volume")
    assert samples_dir(tmp_path, short.value) == long.resolve()
    assert samples_dir(short.value, None) == long.resolve() / "datasets"
