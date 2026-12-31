import atexit
import gc
import os
import shutil
import sys
import tempfile

_tmp = tempfile.mkdtemp(prefix="dfc-test-")
os.environ["DFC_DATA_DIR"] = _tmp  # tests never touch the real data dir
# The application normally shares public samples across data directories.
os.environ["DFC_DATASETS_DIR"] = os.path.abspath(os.environ.get("DFC_TEST_DATASETS_DIR") or os.path.join(_tmp, "datasets"))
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
