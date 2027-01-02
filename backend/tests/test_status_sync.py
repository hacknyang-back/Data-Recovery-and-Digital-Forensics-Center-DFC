"""The status chip on every screen (frontend/src/areas.ts) must say what docs/PROJECT_STATUS.md says."""
import re
from pathlib import Path

from dfc import config

ROOT = Path(__file__).resolve().parents[2]
WORD = {"검증": "verified", "구현": "impl", "시뮬레이션": "sim"}


def test_the_version_is_the_same_everywhere():
    """One number for both editions, typed in several places."""
    read = lambda p: (ROOT / p).read_text(encoding="utf-8")
    v = re.search(r'^VERSION = "([\d.]+)"', read("backend/dfc/config.py"), re.M)[1]
    name = f"DFC 루페 {v} (Windows)"
    program = read("packaging/windows/shell/Program.cs")
    assert not re.search(r"\bv?\d+\.\d+\.\d+\b", read("frontend/src/App.tsx"))  # the side menu asks /api/system
    assert config.EDITION == (name if config.WINDOWS else None)
    assert f'AssemblyVersion("{v}.0")' in program and f'AssemblyInformationalVersion("{name}")' in program
    assert f'version="{v}.0" name="HackNyang.DFC"' in read("packaging/windows/shell/app.manifest")
    assert re.search(r"^## (\S+)", read("CHANGELOG.md"), re.M)[1] == v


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


def test_the_merge_table_names_real_code_and_tests():
    """docs/MERGE_0.4.0.md says where each fix of the two editions went. A name that is gone means a fix that nobody keeps."""
    code, seen = {}, 0
    for p in (ROOT / "backend/dfc").rglob("*.py"):
        code.setdefault(p.parent.name if p.stem == "__init__" else p.stem, "")
        code[p.parent.name if p.stem == "__init__" else p.stem] += p.read_text(encoding="utf-8")
    tests = "".join(p.read_text(encoding="utf-8") for p in (ROOT / "backend/tests").glob("test_*.py"))
    for name in set(re.findall(r"`([^`]+)`", (ROOT / "docs/MERGE_0.4.0.md").read_text(encoding="utf-8"))):
        if name.startswith("test_"):
            assert f"def {name}(" in tests, name
        elif (m := re.fullmatch(r"(\w+)\.(\w+)", name)) and m[1] in code and m[2] != "py":
            assert re.search(rf"^(?:def|class) {m[2]}\b", code[m[1]], re.M), name
        else:
            continue
        seen += 1
    assert seen > 150
