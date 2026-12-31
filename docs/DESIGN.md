# DFC design system (v0.3)

HackNyang DFC — Data Recovery & Digital Forensics Center. Audience: recovery technicians, forensic analysts and
students. The primary job of every screen: show what is really on the evidence, safely, and why.

## Family and identity
Since 2026-12-22 the neutral surfaces, text, lines, soft state colours, radii and the four modes come from the
HackNyang Shared Foundation tokens (1.0.0, since 2026-12-25 1.3.0; `frontend/src/vendor/hn`, copied unchanged with HSF `tools/vendor.py`;
DFC's five brand slots in `frontend/src/brand/hn-brand.css`). DFC keeps amber, grade, real/sim and lens colours.
Shared with the HackNyang family (reference: `~/fac-readme`, read-only):
the dark **visor** colour (`#0F1720`) used as an instrument panel that stays dark in both themes, Pretendard + a
monospace face, semantic colours never used as decoration, ko/en and Light/Dark as first-class.

DFC's own identity:
- **Character "루페 (Loupe)"** — the round picture of Loupe's card on the HackNyang home page (`frontend/src/brand/loupe-300.png`,
  source and SHA-256 in `docs/brand/PROVENANCE.md`). It is never redrawn. `brand/Cat.tsx` shows it for every mood; what a mood
  means is written in the text beside it, and "scan" tilts the picture gently (no motion with reduced-motion).
- **Evidence tape** — yellow/black stripes reserved for the protection state (read-only seal in the top bar).
  Red stripes only when something can write.
- **Lens panels** — the visor as a dark instrument window for disk maps, hex, sector maps, timelines and graphs.

- **Rank caps (academy only)** — `RankCat` in `pages/Academy.tsx` draws a cap with one to four amber stripes over the picture, and a loupe pin
  after the last stage. The picture itself is not changed, the rank is always written beside it, and the map screen can hide the caps.
  No other screen shows them.

## HackNyang Shared Foundation (since v0.3.1)
What DFC took from HSF and what it kept, decided 2026-12-22.

| Taken from HSF | Kept from DFC | Not adopted |
|---|---|---|
| Tokens for page/surface/head/muted backgrounds, text 1–3, lines, soft ok/warn/err colours, radii, shadows | Loupe, recovery grade A–D colours, real/sim chips, dark lens panels in every mode | HSF shell (`hn-foundation.js`): floating Ember rail, top bar, search, HSF component classes. Its React integration is untested |
| Five brand slots (`brand/hn-brand.css`): mark `#B97F10` light / `#F2B233` dark | **Amber primary button** (`--amber`, dark text): an exception to HSF DESIGN rule 2 ("brand not on buttons"), by user decision | — |
| Four modes on `<html data-design="classic|ember" data-theme="light|dark">` | Pretendard + JetBrains Mono, DFC icon set, information density | — |

## The four looks (HSF 1.3.0, 2026-12-25)
The picker sits in the side menu footer; the choice is stored as `dfc.design` / `dfc.theme`, as before. A first visit gets Classic with
the system light/dark setting. `src/look.ts` puts the look on `<html>` before the first render; the style sheet of Arena or One screen is
loaded only by who picks it, and the page keeps its look when that file cannot be loaded.

| Look | Side menu | Surfaces |
|---|---|---|
| Classic 클래식 (first visit) | follows light/dark | DFC as it was, small radii |
| Ember 엠버 | dark rail in both themes | larger radii, warm |
| Arena 아레나 | dark rail | built on Ember: cut corners, strong headings. Browsers without `corner-shape` show rounded ones |
| One screen 한 화면 | two columns of names | built on Classic: more rows on one screen (tables 28 px a row) |

In each look: text at least 4.5:1, marks and focus ring at least 3:1, both calculated for all eight modes.

Light mode uses amber-700 `#B97F10` for the brand marks (focus ring, active item, selected tile) because the official
amber `#F2B233` is about 1.9:1 on light panels and HSF needs 3:1. The amber button stays `#F2B233` with dark text
(`#1B1405`, well above 4.5:1). Checks: HSF `tools/check_contrast.py` with the brand file, and `tools/audit_page.py`
over the four modes (results in TEST_REPORT).

## Colour
| Token | Light / Dark | Use |
|---|---|---|
| `--amber` | #F2B233 | brand, primary action (dark text on it), evidence tag, focus ring |
| `--slate` | #5B6B7C | Loupe fur, brand secondary |
| `--visor` | #0F1720 | lens panels (both themes) |
| `--lumen` | #35D0BA | recovered / found data on lens panels only |
| `--real` | #2F6FDE | "실제 데이터" — real evidence |
| `--sim` | #8B5CF6 | "시뮬레이션" — simulated / generated for teaching |
| `--ok` / `--danger` / `--warn` | #1F9D55 / #D64545 / #E07B2E | success, write/destructive or loss, caution |
| grades A/B/C/D | #1F9D55 / #8FB41F / #D64545 / #7C8AA0 | recoverability, always shown with the letter |
| map `meta` / `file` / `free` | grey / slate-blue / lens bg | block allocation classes from TSK |

Rule: colour never carries meaning alone (grade letters, chips with words, patterns for overwritten blocks).

## Type
Pretendard Variable (bundled, OFL) for UI; JetBrains Mono (bundled, OFL) only for data that is genuinely
monospaced: hex, offsets, LBAs, hashes, commands. Scale 12 / 13.5 (base) / 15 / 18 / 22 / 28. `tnum` for numbers,
`word-break: keep-all` for Korean.

## Layout
Sidebar 248 px (graphite) with Easy / Learning tiles on top, groups 개요 · 증거와 사건 · 복구 · 포렌식 분석 · 교육 ·
시스템. Top bar 52 px: breadcrumb, **case/evidence context switcher** (one place to choose what you are working on),
evidence-tape seal, Ctrl+K, Learn Mode, language, theme. Pro screens use the forensic three-pane pattern
(tree / results / inspector) with resizable splits. Long jobs live in the **job dock** (bottom right) with ETA,
stop/resume and completion toasts, wherever you navigate.

## Honesty in the UI
Every area shows its verification status (검증 / 구현 / 시뮬레이션) from `docs/PROJECT_STATUS.md`. Simulated
content sits in a violet dashed frame; real evidence carries a blue "실제" chip; training cases a violet chip.
Every result can reveal its provenance (engine, version, command, input hash).
