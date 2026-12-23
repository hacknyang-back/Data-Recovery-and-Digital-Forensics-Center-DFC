"""DFC settings. Everything overridable by env so DFC never collides with other HackNyang products."""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = Path(os.environ.get("DFC_DATA_DIR", ROOT / "data")).resolve()
HOST = os.environ.get("DFC_HOST", "127.0.0.1")  # localhost-only by default (security requirement)
PORT = int(os.environ.get("DFC_PORT", "8760"))
CONTENT_DIR = Path(os.environ.get("DFC_CONTENT_DIR", ROOT / "content")).resolve()
DB_PATH = DATA_DIR / "dfc.sqlite3"
VERSION = "0.3.2"


def ensure_dirs():
    for sub in ("cases", "labs", "uploads"):
        (DATA_DIR / sub).mkdir(parents=True, exist_ok=True)
