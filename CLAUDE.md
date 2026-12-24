# DFC — context for Claude Code sessions

Read first: `docs/PROJECT_STATUS.md` (what is done / next), `docs/ARCHITECTURE.md` (ADRs). For readers: `docs/ROADMAP.md`,
`docs/DEVLOG.md` (keep both up to date per release), `docs/LESSONS_v0.3.2.md` (the 31 defects explained for students), `docs/LESSONS_v0.4.0.md` and
`docs/MERGE_0.4.0.md` (how the Linux and Windows editions became one code base; which code and test hold each fix), `docs/windows/`. Requirements source of truth:
`docs/REQUIREMENTS.md` (verbatim master prompt; never edit — record changes in CHANGELOG/ADR).

## Non-negotiable protection rules (master prompt §2)
- Never write to real block devices (/dev/sd*, nvme*, mmcblk*): no dd/ddrescue output, partition writes, fsck repair,
  mkfs, TestDisk Write. Needed? Ask the user with the exact device and action.
- Dev/test only on image files, loop devices, generated lab images (`python -m dfc lab build`).
- Product: read-only by default; outputs never on the source device (`safety.check_output_dir`); evidence hashes
  must not change across analysis (tested).
- HackNyang FAC lives in `~/firewall-admin-center-old` etc. Do not touch its dirs, ports (8080, 5000, 40000…),
  processes, DBs. Don't kill processes DFC didn't start. No global config changes (no global git config, no
  system Python/Node swaps, no ~/.claude overwrite). DFC ports: 8760 (API+UI), 5760 (vite dev).
- No sudo on this VM: engines come from `scripts/fetch-tools.sh` (user-level, `tools/root`, incl. TestDisk, PhotoRec,
  ddrescue, smartctl, ExifTool, TShark); Plaso and bulk_extractor stay absent. Missing engines: adapters must
  show install hints, never fail the rest. Run external engines through `engines.run()` (it sets the tool environment).
- Honest status: distinguish 구현 vs 실제 엔진·데이터로 검증 vs 시뮬레이션 in UI and docs.

## Layout
- `backend/dfc/` core: `disk.py` (pytsk3/pyewf, recoverability grading), `carve.py` (carver + partition scan),
  `imaging.py` (ddrescue-style map/resume), `jobs.py`, `services.py` (cases/evidence/job kinds), `network.py`
  (tshark), `edu.py` (content graph + grading), `labfactory/` (FAT16 writer, `multifs.py` FAT32/NTFS/ext4 via
  mtools/mkntfs/debugfs under libfaketime, `artgen.py` artifact files), `artifacts/` (windows, linux, browser,
  memory), `datasets.py` (pinned public samples → `data/datasets/`, never committed), `engines/adapters.py`, `api.py`.
- `tools/root/` (gitignored): user-level engine binaries from `scripts/fetch-tools.sh` (apt-get download + dpkg -x).
  System installs need an admin: `docs/ADMIN_INSTALL.md`.
- `content/` YAML: concepts, features, visuals, practice, scenarios, assessment, glossary, easy, labs.
  Every item has `id` + `links`; backlinks are computed. `tests/test_api.py` asserts no broken links.
- `frontend/` Vite + React + TS, no router/UI libs. Design system in `docs/DESIGN.md` (cat "루페", amber/slate, dark
  "lens" panels in both themes). `src/areas.ts` = one registry for nav/palette/honest status (keep in sync with
  PROJECT_STATUS); `src/ui.tsx` kit (Page, Panel, Lens, Split, VTable, Drawer…), `src/viz.tsx` (BlockMap, PartitionBar,
  HexView, SectorMap), `src/brand/` (Cat, Icons), `src/styles/` (tokens + app css). Pages: Bench, CaseViews, Recovery,
  Analysis, Artifacts, Edu, Visual, Engines. Build → `frontend/dist`, served by API (index.html no-cache).

## Workflow
`scripts/test.sh` before committing. Update `docs/PROJECT_STATUS.md` + `docs/TEST_REPORT.md` when status changes.
Repo-local git identity is set (guru <guru@dfc.local>); change it if the user wants their own.
