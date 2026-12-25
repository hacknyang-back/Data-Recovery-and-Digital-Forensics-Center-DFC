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

---

제품: DFC / 디스크 포렌식 데이터복구 증거 교육 / 웹 Windows
현황: docs/PROJECT_STATUS.md

## 시작할 때

1. `git gate start`를 돌리고 나온 한 장을 읽는다. 앞서 만든 제품들이 덴 일이다. 없다고 나오면 그대로 일한다. `gate`를 모른다고 나오면 새로 받은 폴더다. 한 번만 `git -c alias.gate='!sh memory/gate.sh' gate start`로 시작한다.
2. 현황 글을 읽고 `git log -3`과 맞춰 본다. 다르면 실제가 맞다. 적힌 할 일은 참고이고, 시킨 일만 한다.

## 끝날 때

1. 현황 글을 새로 쓴다. `memory/STATUS.md`라면 30줄 안.
2. 발행한다면 보안 점검부터 한다. `git gate review`를 치면 이번에 볼 곳이 나온다(처음은 저장소 전체, 그다음은 지난 점검 뒤에 바뀐 곳). 찾은 것을 고치고, 고친 곳을 다시 본다.
   - 브랜치에서 일하면 main에 합치기 전에 `/security-review`를 써도 된다.
   - main에 바로 올렸으면 `/security-review`는 볼 것이 없어 0개로 끝난다. 위에서 나온 말로 시킨다.
3. `memory/LOG.md` 맨 위에 그 버전의 세 줄을 쓰고, 코드를 커밋한 다음 아래 둘을 돌린다. 시험 줄과 점검 줄은 이 명령만 적는다.
   - `git gate test 시험명령`
   - `git gate review 바뀐곳 3 1 /security-review` (바뀐곳이나 전체, 찾은 수, 남은 수, 무엇으로). 문서만 고친 것처럼 아주 작은 버전은 `review 건너뜀 까닭`. 안 했으면 했다고 적지 않는다.
4. 커밋하고 태그를 `git push origin v0.1.0`으로 올린 뒤 Release를 만든다. 세 줄, 시험, 점검 가운데 없는 것이 있으면 push가 막힌다. 막히면 나온 까닭대로 고치고 `git tag -d v0.1.0`으로 태그를 지운 뒤 다시 붙인다. `--no-verify`로 건너뛰거나 `gh release create`로 태그를 만들지 않는다.

## 적는 곳

- 이 저장소는 공개다. **안 고친 약점, 집과 VM의 주소, 계정**은 `memory/private/`에만 적는다. Git에 올라가지 않는다. 남은 약점은 점검 줄에 수만 적는다. 고친 약점은 숨기지 않고 LOG와 개발 기록에 적는다.
- 한 장에 나온 글을 공개 파일에 옮기지 않는다.
- 전에 정한 것은 `grep -n 낱말 memory/LOG.md`로 찾는다. 통째로 읽지 않는다.
