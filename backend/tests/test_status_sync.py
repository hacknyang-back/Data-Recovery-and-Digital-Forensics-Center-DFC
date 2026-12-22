"""The status chip on every screen (frontend/src/areas.ts) must say what docs/PROJECT_STATUS.md says."""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WORD = {"검증": "verified", "구현": "impl", "시뮬레이션": "sim"}


def test_screen_status_matches_project_status():
    areas = {en: st for en, st in re.findall(r'en: "([^"]+)".*?status: "(\w+)"', (ROOT / "frontend/src/areas.ts").read_text(encoding="utf-8"))}
    rows = re.findall(r"^\| (?:\d\d \| )?([^|]+?) \| ([^|]+?) \|", (ROOT / "docs/PROJECT_STATUS.md").read_text(encoding="utf-8"), re.M)
    checked, wrong = 0, []
    for name, status in rows:
        word = next((v for k, v in WORD.items() if status.strip().startswith(k)), None)
        area = name if name in areas else next((a for a in areas if a.split()[0] == name.split()[0]), None)
        if word and area:
            checked += 1
            if areas[area] != word:
                wrong.append(f"{name}: docs {status.strip()} / screen {areas[area]}")
    assert checked >= 20, checked  # 16 areas + 6 centers, minus names that differ on purpose
    assert not wrong, wrong
