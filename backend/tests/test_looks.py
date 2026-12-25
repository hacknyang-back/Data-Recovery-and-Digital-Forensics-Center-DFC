"""The four looks: shared files unchanged, every text readable in each of the eight modes, no look spills into another, and an earlier choice
is still understood. What needs a real browser is in ui_check.cjs."""
import hashlib
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "frontend" / "src"
HN = SRC / "vendor" / "hn"
LOOKS = {"classic": ("classic", None), "ember": ("ember", None), "arena": ("ember", "arena"), "dense": ("classic", "dense")}


def plain(p):
    return re.sub(r"/\*.*?\*/", "", (SRC / p).read_text(encoding="utf-8"), flags=re.S)


def rules(css, outer=""):
    """(selector, declarations) of every rule, nested ones as "outer inner". Rules inside @media and @supports are left out."""
    at, out, own = 0, [], ""
    while at < len(css):
        m = re.compile(r"[{};]").search(css, at)
        if not m:
            break
        if m[0] == ";":
            own += css[at:m.end()]
            at = m.end()
            continue
        if m[0] == "}":
            break
        sel, depth, i = " ".join(css[at:m.start()].split()), 1, m.end()
        while depth:
            depth += {"{": 1, "}": -1}.get(css[i], 0)
            i += 1
        if not sel.startswith("@"):
            out += rules(css[m.end():i - 1], f"{outer} {sel}".strip())
        at = i
    return ([(outer, own + css[at:])] if outer else []) + out


def colours(look, theme, where=""):
    """The custom properties of this mode as the browser works them out. `where`: also those set on this part of the page."""
    layout, skin = LOOKS[look]
    on = {":root", f'[data-theme="{theme}"]', f'[data-design="{layout}"]', f'[data-design="{layout}"][data-theme="{theme}"]',
          f'[data-design="{layout}"] {where}', f'[data-design="{layout}"][data-theme="{theme}"] {where}'}
    files = ["vendor/hn/dist/hn-tokens.css", "brand/hn-brand.css", "styles/tokens.css", "styles/look-ember.css"]
    if skin:
        on |= {f':root[data-skin="{skin}"]', f':root[data-skin="{skin}"][data-theme="{theme}"]', f'[data-skin="{skin}"][data-theme="{theme}"]', f':root[data-skin="{skin}"] {where}'}
        files += [f"vendor/hn/dist/skins/{skin}.css", f"styles/look-{skin}.css"]
    found = {}
    for nr, f in enumerate(files):
        for sel, body in rules(plain(f)):
            for one in re.split(r",(?![^(]*\))", sel):
                if one.strip() in on:
                    weight = len(re.findall(r"\[|:root", one)) + (100 if where and one.strip().endswith(where) else 0)
                    for k, v in re.findall(r"(--[\w-]+)\s*:\s*([^;]+)", body):
                        found.setdefault(k, []).append((weight, nr, v.strip()))
    best = {k: max(enumerate(v), key=lambda x: (x[1][0], x[1][1], x[0]))[1][2] for k, v in found.items()}

    def value(v):
        while m := re.fullmatch(r"var\((--[\w-]+)\)", v):
            v = best[m[1]]
        return v
    return {k: value(v) for k, v in best.items()}


def rgb(v, ground=None):
    if m := re.fullmatch(r"#([0-9a-fA-F]{6})", v):
        return [int(m[1][i:i + 2], 16) for i in (0, 2, 4)]
    if m := re.fullmatch(r"#([0-9a-fA-F]{3})", v):
        return [int(x * 2, 16) for x in m[1]]
    r, g, b, a = map(float, re.fullmatch(r"rgba\(([^)]+)\)", v)[1].split(","))
    return [x * a + y * (1 - a) for x, y in zip((r, g, b), ground)]


def contrast(a, b):
    def light(c):
        v = [x / 255 for x in c]
        v = [x / 12.92 if x <= .03928 else ((x + .055) / 1.055) ** 2.4 for x in v]
        return .2126 * v[0] + .7152 * v[1] + .0722 * v[2]
    hi, lo = sorted((light(a), light(b)), reverse=True)
    return (hi + .05) / (lo + .05)


def too_weak(t, pairs, least):
    out = []
    for fore, back, *below in pairs:
        ground = rgb(t[back], rgb(t[below[0]]) if below else None)
        r = contrast(rgb(t[fore], ground), ground)
        if r < least:
            out.append((fore, back, *below, round(r, 2)))
    return out


INK = [("--text", "--text-2", "--text-3"), ("--bg", "--surface", "--surface-2")]
WORDS = [(w, *g) for w, s in (("--ok-ink", "--ok-soft"), ("--danger-ink", "--danger-soft"), ("--warn-ink", "--warn-soft"), ("--real-ink", "--real-soft"),
                              ("--sim-ink", "--sim-soft"), ("--accent-ink", "--amber-soft")) for g in ((s, "--surface"), ("--surface",))]


@pytest.mark.parametrize("theme", ["light", "dark"])
@pytest.mark.parametrize("look", list(LOOKS))
def test_every_text_is_readable(look, theme):
    t = colours(look, theme)
    pairs = [(a, b) for a in INK[0] for b in INK[1]] + WORDS + [("--text", "--surface-3"), ("--text-2", "--surface-3")]
    pairs += [(a, b) for a in ("--nav-text", "--nav-dim", "--nav-strong", "--nav-sim") for b in ("--nav-bg",)]
    pairs += [("--nav-strong", b) for b in ("--nav-2", "--nav-on")] + [("--nav-text", "--nav-2"), ("--nav-dim", "--nav-2"), ("--nav-text", "--nav-on"), ("--hn-on-ink", "--hn-ink")]
    assert too_weak(t, pairs, 4.5) == []
    # marks: the ring around what has the focus, the bar at the current menu item
    assert too_weak(t, [("--hn-brand", "--bg"), ("--hn-brand", "--surface"), ("--nav-brand", "--nav-bg")], 3) == []
    side = colours(look, theme, ".side")
    assert too_weak(side, [("--hn-brand", "--nav-bg"), *[("--hn-brand", "--nav-on")] * bool(LOOKS[look][1])], 3) == [], "menu"
    current = {**t, **colours(look, theme, ".side nav a.on")}
    assert too_weak(current, [("--nav-sim", "--nav-on")], 4.5) == [], "current menu item"
    top = colours(look, theme, ".top")
    pairs = [(a, b) for a in INK[0] for b in ("--surface", "--surface-2")] + [w for w in WORDS if not re.search("danger|warn", w[0])]
    assert too_weak(top, [*pairs, ("--text", "--surface-3")], 4.5) == [], "top bar"
    if look == "dense":
        assert too_weak(top, [(a, "--hn-frame") for a in INK[0]], 4.5) == [] and too_weak(top, [("--hn-brand", "--hn-frame")], 3) == []


def test_the_shared_files_are_those_of_the_release():
    lock = json.loads((HN / "hn-foundation.lock.json").read_text(encoding="utf-8"))
    assert (lock["version"], lock["commit"]) == ("1.3.0", "750bc0de5e115c7e5000efde52b4ac99fc3c22e4")
    # what the screens use is written here too: a change to a file and its lock together is still noticed
    for f, h in {"dist/hn-tokens.css": "1db669916b358fad", "dist/skins/arena.css": "b2c1b46d177e9619", "dist/skins/dense.css": "9b6ac9aa998a7d8d"}.items():
        assert lock["files"][f].startswith(h), f
    here = {p.relative_to(HN).as_posix() for p in HN.rglob("*") if p.is_file()} - {"hn-foundation.lock.json"}
    assert here == set(lock["files"])
    assert not [f for f, h in lock["files"].items() if hashlib.sha256((HN / f).read_bytes()).hexdigest() != h]


def test_every_file_of_the_looks_is_in_the_repository():
    """`dist` is a name that .gitignore likes: the files were there for the one who added them, and for nobody else."""
    if not (ROOT / ".git").exists() or not shutil.which("git"):
        pytest.skip("not a git checkout")
    r = subprocess.run(["git", "-c", f"safe.directory={ROOT}", "ls-files", "--others", "--ignored", "--exclude-standard", "frontend/src"], cwd=ROOT, capture_output=True, text=True)
    assert r.returncode == 0 and r.stdout.split() == []


@pytest.mark.parametrize("look, scope", [("ember", '[data-design="ember"]'), ("arena", ':root[data-skin="arena"]'), ("dense", ':root[data-skin="dense"]')])
def test_a_look_changes_only_itself(look, scope):
    css = re.sub(r"@import[^;]+;", "", plain(f"styles/look-{look}.css"))
    flat = re.sub(r"@(?:media|supports)[^{]*\{((?:[^{}]|\{(?:[^{}]|\{[^{}]*\})*\})*)\}", r"\1", css)
    assert "@" not in flat
    for sel, _ in rules(flat):
        assert sel.startswith(scope), sel
    # what a colour means is the same in every look
    assert not re.findall(r"--(?:hn-(?:ok|warn|err)|ok|danger|warn|real|sim|g[ABCD]|amber|lumen)\s*:", css)


def test_the_list_of_looks_fits_their_files():
    ts = (SRC / "look.ts").read_text(encoding="utf-8")
    assert re.findall(r'\{ id: "(\w+)"', ts) == list(LOOKS)  # Classic, the closest to what there was, is the first and the default
    assert '?? "classic"' in ts
    for look, (layout, skin) in LOOKS.items():
        if skin:
            assert f'{look}: ["{layout}", {look}]' in ts and f'import {look} from "./styles/look-{look}.css?url"' in ts
            assert (SRC / "styles" / f"look-{look}.css").read_text(encoding="utf-8").count(f'@import "../vendor/hn/dist/skins/{look}.css"') == 1
    for name in re.findall(r"thumb\.(\w+)", plain("styles/app.css")):
        assert name in LOOKS


NODE = shutil.which("node")


@pytest.mark.skipif(not NODE, reason="Node.js not installed")
def test_choosing_a_look():
    """look.ts itself, with a stand-in for the page: earlier values, a file that does not come, two picks in a row."""
    r = subprocess.run([NODE, str(Path(__file__).with_name("look_check.mjs")), str(SRC / "look.ts")], capture_output=True, text=True, timeout=60)
    if r.returncode == 3:
        pytest.skip("this Node.js cannot read TypeScript (22.6 or newer)")
    assert r.returncode == 0, r.stdout + r.stderr
