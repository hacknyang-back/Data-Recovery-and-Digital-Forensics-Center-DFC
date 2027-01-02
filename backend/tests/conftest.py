import atexit
import gc
import os
import shutil
import sys
import tempfile
from pathlib import Path

import pytest


def samples_dir(data, selected):
    """Trust only this run's own child, or an explicitly selected local directory."""
    if selected is None:
        parent = Path(data).resolve(strict=True)
        folder = parent / "datasets"
        folder.mkdir(exist_ok=True)
    else:
        folder = Path(selected)
        if (not selected.strip() or not folder.is_absolute() or ".." in folder.parts
                or folder == Path(folder.anchor) or folder.drive.startswith("\\")):
            raise ValueError("DFC_TEST_DATASETS_DIR must name an absolute local sample directory")
    resolved = folder.resolve(strict=True)
    if not resolved.is_dir() or resolved != folder.parent.resolve(strict=True) / resolved.name:
        raise ValueError("dataset directory outside the selected parent")
    # A direct child of a redirected parent still passes samefile and the resolved-parent comparison.
    # Stop at the private temporary root for a default run. Explicit input selects its entire path.
    for component in (folder, *folder.parents) if selected is not None else (folder,):
        if component.is_symlink() or getattr(component, "is_junction", lambda: False)():
            raise ValueError("dataset directory cannot be reached through a link")
    return resolved


_tmp = tempfile.mkdtemp(prefix="dfc-test-")
os.environ["DFC_DATA_DIR"] = _tmp  # tests never touch the real data dir
# The application normally shares public samples across data directories.
try:
    os.environ["DFC_DATASETS_DIR"] = str(samples_dir(_tmp, os.environ.get("DFC_TEST_DATASETS_DIR")))
except (OSError, ValueError, RuntimeError) as exc:
    os.rmdir(_tmp)
    raise pytest.UsageError(f"Invalid DFC_TEST_DATASETS_DIR: {exc}") from exc
os.environ.pop("DFC_CONTENT_DIR", None)  # use this checkout's lessons
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))


def pytest_addoption(parser):
    parser.addoption("--host-journal", metavar="FILE", help="Compare one explicitly selected archived system@*.journal")


@atexit.register
def _remove_data():
    """One run writes several GB (a sample of 3 GiB is not sparse on Windows); left behind, a day of runs fills the disk."""
    db = sys.modules.get("dfc.db")
    if db and getattr(db._local, "c", None):
        db._local.c.close()
    gc.collect()  # connections of finished threads
    shutil.rmtree(_tmp, ignore_errors=True)
