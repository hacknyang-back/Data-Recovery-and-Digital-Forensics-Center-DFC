#!/usr/bin/env python3
"""The course with 100 units: a valid catalogue made from the 18 real ones, to see what grows with the number of units.

  python scripts/bench/academy.py FOLDER [UNITS]     writes content to FOLDER (must not exist); start the server with DFC_CONTENT_DIR=FOLDER
  node scripts/bench/academy.mjs LABEL=URL=PID ...   measures servers that are running, needs Playwright

The added units are copies of units 01 to 15 under new ids and stand before the last unit of each stage. They teach nothing; they are as
long as real ones, which is what counts here."""
import copy
import shutil
import sys
from pathlib import Path

import yaml

CONTENT = Path(__file__).resolve().parents[2] / "content"


def grow(folder, total=100):
    folder = Path(shutil.copytree(CONTENT, folder))
    course = folder / "academy" / "course.yaml"
    c = yaml.safe_load(course.read_text(encoding="utf-8"))
    real = {p.stem: yaml.safe_load(p.read_text(encoding="utf-8")) for p in (folder / "academy" / "units").glob("*.yaml")}
    named = {u["id"]: u for s in c["stages"] for u in s["units"]}
    for n in range(total - len(named)):
        source, stage = f"u{n % 15 + 1:02}", c["stages"][n % len(c["stages"])]
        uid, no = f"x{n + 1:03}", {"ko": f" ({n + 1})", "en": f" ({n + 1})"}
        entry = copy.deepcopy(named[source])
        entry.update(id=uid, part=stage["units"][0]["part"], title={k: v + no[k] for k, v in entry["title"].items()})
        stage["units"].insert(len(stage["units"]) - 1, entry)
        lesson = copy.deepcopy(real[source])
        lesson["id"] = uid
        (folder / "academy" / "units" / f"{uid}.yaml").write_text(yaml.safe_dump(lesson, allow_unicode=True, sort_keys=False), encoding="utf-8")
    course.write_text(yaml.safe_dump(c, allow_unicode=True, sort_keys=False), encoding="utf-8")
    return folder


if __name__ == "__main__":
    print(grow(Path(sys.argv[1]), int(sys.argv[2]) if len(sys.argv) > 2 else 100))
