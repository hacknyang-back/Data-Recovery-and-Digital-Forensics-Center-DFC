import atexit
import gc
import os
import shutil
import sys
import tempfile

_tmp = tempfile.mkdtemp(prefix="dfc-test-")
os.environ["DFC_DATA_DIR"] = _tmp  # tests never touch the real data dir
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))


@atexit.register
def _remove_data():
    """One run writes several GB (a sample of 3 GiB is not sparse on Windows); left behind, a day of runs fills the disk."""
    db = sys.modules.get("dfc.db")
    if db and getattr(db._local, "c", None):
        db._local.c.close()
    gc.collect()  # connections of finished threads
    shutil.rmtree(_tmp, ignore_errors=True)
