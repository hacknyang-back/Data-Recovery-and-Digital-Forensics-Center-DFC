"""DFC settings. Everything overridable by env so DFC never collides with other HackNyang products."""
import os
import sys
from pathlib import Path

WINDOWS = sys.platform == "win32"
ROOT = Path(__file__).resolve().parents[2]


def _default_data_dir():
    """Linux: ./data as before. Windows: the user's own data folder, never beside the program files, unless the
    portable package was told to keep everything together (a file named portable.txt next to the program)."""
    if not WINDOWS:
        return ROOT / "data"
    base = Path(os.environ.get("DFC_APP_DIR", ROOT))
    if (base / "portable.txt").exists():
        return base / "DFC-Data"
    local = os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local"
    return Path(local) / "HackNyang" / "DFC"


DATA_DIR = Path(os.environ.get("DFC_DATA_DIR") or _default_data_dir()).resolve()
HOST = os.environ.get("DFC_HOST", "127.0.0.1")  # localhost-only by default (security requirement)
PORT = int(os.environ.get("DFC_PORT", "8760"))
CONTENT_DIR = Path(os.environ.get("DFC_CONTENT_DIR", ROOT / "content")).resolve()
PORTABLE = WINDOWS and not os.environ.get("DFC_DATA_DIR") and DATA_DIR.name == "DFC-Data"  # beside the program (portable.txt)
DB_PATH = DATA_DIR / "dfc.sqlite3"
VERSION = "0.5.1"  # the same for Linux and Windows; tests/test_status_sync.py compares every place that names it
EDITION = f"DFC 루페 {VERSION} (Windows)" if WINDOWS else None  # the name of the Windows edition, on the screen and in the package


def ensure_dirs():
    for sub in ("cases", "labs", "uploads"):
        (DATA_DIR / sub).mkdir(parents=True, exist_ok=True)
