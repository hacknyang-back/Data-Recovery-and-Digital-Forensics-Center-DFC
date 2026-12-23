# Changelog

## 0.3.2 — 2026-12-23 (Linux 결함 수정)
**v0.3.1을 쓰고 있으면 업데이트를 권합니다.** 원본 디스크에 쓰거나 틀린 복제본을 정상으로 보고할 수 있던 치명 결함 5건이 들어 있습니다.

v0.3.1에 있던 원본 보호, 디스크 복제, 손상 파일 처리 결함 31건을 고칩니다. 새 기능과 데이터베이스 구조 변경은 없습니다. 상황과 심각도는 [DEFECTS_v0.3.2](docs/DEFECTS_v0.3.2.md)에 있습니다. 학생이 읽을 수 있는 해설은 [LESSONS_v0.3.2](docs/LESSONS_v0.3.2.md)입니다. **실제 물리 디스크, USB, LVM, LUKS, RAID에서는 시험하지 못했습니다.**

**v0.3.1로 고장 나는 디스크를 DFC 이미저로 복제한 적이 있으면** 원본을 연결하고 같은 증거로 복제를 다시 시작해 확인하세요. 못 읽은 곳이 ‘확보’로 적혀 있을 수 있습니다(B1). 증거가 실제 디스크이면 이미징 화면이 아니라 Easy Center의 ‘디스크 이미지 안전하게 만들기’에서 합니다. 순서는 [DEFECTS_v0.3.2](docs/DEFECTS_v0.3.2.md)의 ‘v0.3.1을 쓰던 사람이 확인할 것’에 있습니다. ddrescue로 만든 복제본은 해당하지 않습니다. E01은 못 읽은 섹터를 알리지 않았으므로 `ewfinfo`로 확인하세요(B9).
- 원본 보호: btrfs·LVM·LUKS·RAID·루프 장치·overlay 아래의 실제 디스크까지 확인해, 원본과 같은 디스크에는 결과를 저장하지 않습니다(A1, 치명). 아티팩트 분석이 꺼낸 파일도 같습니다(A5, 치명). 마운트해 둔 증거 이미지 안에도 저장하지 않습니다(A6). 등록한 증거, DFC 데이터베이스, 사용자의 다른 파일을 덮어쓰지 않습니다(A2). TestDisk는 증거를 쓰기 가능으로 열 수 없습니다(A3, Linux 5.13 이상). 증거 자리에 놓인 링크는 따라가지 않습니다(A4).
- 디스크 복제의 정확성: 덜 읽힌 구역을 정상으로 적지 않습니다(B1, 치명). 다른 디스크의 복제본을 이어서 쓰거나 ‘완료’로 돌려주지 않습니다(B2, 치명). 디스크에 실제로 쓰인 것만 진행과 완료로 적습니다. DFC 이미저, GNU ddrescue, E01 모두 같습니다(B7, B10 치명). 복제 도중 원본의 연결이 끊어지면 남은 곳을 불량으로 적지 않고 멈추며, 다시 연결하면 이어서 합니다. 끝부분이 통째로 읽히지 않은 복제본은 그렇다고 알리고, 다시 시작했을 때 읽히면 이어서 합니다(B13). 한 파일에 두 작업이 동시에 쓰지 않습니다(B14). E01에서 읽지 못한 섹터를 알립니다(B9). ddrescue 복제본의 길이를 원본에 맞춥니다(B12).
- 디스크 복제가 멈췄을 때: 진행을 5초마다 저장합니다(B7). 복제본이 지워졌으면 다시 복제합니다(B3). 진행 기록이 망가졌으면 옛 복제본을 그대로 두고 새 이름으로 복제합니다(B6). 디스크가 가득 차면 실패를 바로 보이고, 공간을 비운 뒤 이어서 할 수 있습니다(B4, B5, B11).
- 손상 파일: 잘린 이미지, 손상된 폴더·파일·이벤트 로그가 있어도 나머지를 끝까지 처리하고, 빠진 것을 ‘완료 · 빠진 항목 N’과 보고서에 적습니다(C1–C4). 파티션 찾기, 블록 맵, 사건 검색이 손상된 데이터에서 실패하거나 끝나지 않던 문제를 고쳤습니다(C5, C8–C10). 다시 만들기에 실패해도 이전 타임라인이 남고, 반쪽만 저장된 파일을 증거로 등록하지 않습니다(C6, C7).
- 달라지는 동작
  - 저장 위치가 어느 디스크인지 알 수 없으면(예: ZFS, Docker 안) 실제 장치의 결과 저장을 거부합니다. 다른 디스크를 `DFC_DATA_DIR`로 지정하세요.
  - ddrescue 복제본의 이름은 `ev<번호>.ddrescue.dd`입니다. v0.3.1에서 만든 `ev<번호>.dd`는 그대로 두고, 끊긴 것은 그 파일에 이어서 씁니다.
  - 이어 쓸 수 없는 복제본은 지우거나 덮어쓰지 않습니다. 새 파일(`ev<번호>.dfc.dd`, `ev<번호>.dfc2.dd` 등)로 처음부터 복제하고, 남겨 둔 파일과 이유를 화면에 보입니다. 옛 파일만큼 공간이 더 듭니다.
  - v0.3.1에서 만든 복제본으로 다시 시작하면 먼저 복사한 부분 전체를 원본과 한 번 비교합니다. 그만큼 다시 읽습니다.
  - 다 읽은 복제본은 등록할 때의 해시와 비교해 ‘원본과 해시 일치’나 ‘원본과 해시 다름’을 보입니다. 이어서 한 복제본에 불량 섹터가 있어 비교할 수 없으면, 일부만 확인했다고 알립니다.
  - E01도 등록할 때의 MD5와 비교하고, 다르면 ‘확인 필요’로 알립니다.
  - 이어 하기를 거부하거나, 복제본의 해시가 다르거나, E01이 이미 있으면 ‘새 파일로 처음부터 복제’ 버튼이 나옵니다(B15). 옛 파일은 그대로 두고, 그 디스크를 다시 연결하면 그 파일에 이어서 합니다. 이 버튼과 복제본의 경고는 Easy Center에도 보입니다.
- 업데이트: 체크아웃을 옮기고 `./scripts/install.sh`를 다시 실행합니다. `data/`는 바뀌지 않습니다. 방법은 README의 ‘업데이트’에 있습니다.
- 문서: 결함 31건 해설([LESSONS_v0.3.2](docs/LESSONS_v0.3.2.md)), [로드맵](docs/ROADMAP.md), [개발 기록](docs/DEVLOG.md)을 더했습니다. 설치 가이드에 빠져 있던 `gdisk`와 최소 설치 이미지에 필요한 꾸러미를 적었습니다.
- 시험: 회귀 시험 187개를 더했습니다(`test_linux.py`, `test_interrupted.py`, `test_output_protection.py`, `test_partial_results.py`, `test_update_from_v031.py` 등). 독립 재검토를 네 번 했고, 앞의 세 번에서 나온 문제를 모두 고친 뒤 네 번째에서 릴리스를 막는 문제가 나오지 않았습니다. 결과는 [TEST_REPORT](docs/TEST_REPORT.md)에 있습니다.

## 0.3.1 — 2026-12-22 (결함 수정·안정화·HackNyang 공통셋 적용)
새 기능은 없습니다. 교육 채점 방식, 루페 마스코트, 앰버 브랜드는 그대로입니다. 실제 물리 장치와 Ubuntu 24.04에서는 확인하지 않았습니다([TEST_REPORT](docs/TEST_REPORT.md)).
- 무결성: 재검증에서 증거를 읽지 못하면 이전의 ‘해시 일치’를 지우고 ‘확인 못 함’으로 표시합니다(화면·HTML 보고서). 첫 해시 실패는 ‘해시 실패’로 보입니다. 연속성 기록에 실패를 남깁니다.
- 작업: 중지 버튼은 실제로 멈출 수 있는 작업(해시, DFC 카버, DFC 이미저)에만 보입니다. 해시는 중지하면 아무것도 기록하지 않습니다. 멈추지 못하고 끝난 작업은 ‘취소됨’이 아니라 ‘완료’입니다. 같은 작업을 두 번 누르면 실행 중인 작업을 돌려줍니다. 재개 뒤에도 화면이 진행 상태를 계속 갱신합니다.
- 엔진: 사용자 영역 TShark로 네트워크 분석이 동작합니다(`scripts/fetch-tools.sh`에 TShark 추가). 증거 경로가 길 때 TestDisk 교차 확인이 실패하던 문제를 고치고, 실패하면 화면에 그대로 보입니다.
- 입력: 폴더·읽기 권한 없는 파일·이름 없는 사건·없는 사건의 메모·없는 작업의 중지/재개가 설명 없는 500 대신 400/403/404/409와 이유를 돌려줍니다.
- 결과 정확성: 타임라인 CSV·JSON 내보내기가 5,000개에서 잘리지 않습니다. 화면은 20,000개를 넘으면 잘렸다고 알립니다. 타임라인 검색 결과가 없어도 검색창이 남습니다. 메모리 분석에서 pslist·psscan 중 하나가 실패하면 ‘숨김 프로세스’를 계산하지 않고 그렇다고 표시합니다. 브라우저 기록이 아닌 SQLite 파일이 브라우저 화면을 멈추게 하지 않습니다.
- 보호: 복구 결과 미리보기는 사건 폴더 안의 결과만 엽니다. 데이터 디렉터리의 다른 파일은 열리지 않습니다.
- 화면 상태: 다른 증거·파일의 결과를 읽지 못하면 이전 결과를 지우고 오류를 보입니다(같은 화면의 새로고침이 실패하면 결과를 오류와 함께 둡니다). 엔진 화면·조사 시나리오는 읽기 실패를 ‘불러오는 중’ 대신 오류로 보입니다.
- 가벼움: 작업 진행 조회를 작업당 하나로 합치고 숨긴 탭에서는 멈춥니다(실행 중 6초당 요청 24 → 12, 숨긴 탭 22 → 0).
- 디자인: HackNyang Shared Foundation 1.0.0 토큰을 적용했습니다(`frontend/src/vendor/hn`, `brand/hn-brand.css`). 네 모드(Ember·Classic × 밝게·어둡게)와 사이드 메뉴 하단의 디자인 전환이 생겼고, 처음 열면 Classic입니다. Classic 라이트의 사이드 메뉴는 밝은 색이고, v0.3.0의 어두운 레일은 Ember에 있습니다. 밝은 모드의 브랜드 표시(포커스 링, 선택 표시)는 대비 3:1을 넘도록 진한 앰버 `#B97F10`을 씁니다. 주 버튼은 DFC 앰버 그대로입니다. 루페·등급 색·렌즈 패널도 그대로이고, HSF 공통 셸(Ember 떠 있는 레일)은 도입하지 않았습니다. 엔진 화면의 1280 px 가로 넘침을 고쳤습니다.
- 설치: `scripts/fetch-tools.sh`가 TShark와 필요한 라이브러리를 함께 받습니다. README의 저장소 주소를 현재 이름으로 고쳤습니다.
- 시험: `tests/test_stability.py`(회귀 시험), `tests/test_status_sync.py`(화면 상태 칩 = PROJECT_STATUS). `scripts/test.sh`는 세 검사를 모두 돌리고 실패한 것을 알려 줍니다. TShark가 없으면 네트워크 시험은 건너뜁니다.

## 0.3.0 — 2026-12-06
- 공개 검수에서 이미징 대상과 맵 파일의 원본 경로·링크 검사를 보강하고, 로컬 HTTP 요청과 복구 파일 미리보기에 브라우저 보호를 추가했습니다.
- Pillow 13을 적용하고 설치 기준을 Python 3.12로 올렸습니다. Ubuntu 설치 가이드와 합성 실습 데이터로 촬영한 한국어 화면을 추가했습니다.
- 디스크 탐색기의 중간 너비 분할 패널과 디스크 탐색기·삭제 복구의 모바일 블록 맵이 가로로 넘치는 문제를 수정했습니다.
- Brand & design system (docs/DESIGN.md): DFC cat "루페" (HackNyang silhouette, slate tabby, loupe-lens visor with
  moods idle/scan/found/lost/think, amber evidence tag), DFC icon set, Pretendard + JetBrains Mono (bundled),
  amber/slate tokens, dark "lens" panels in both themes, evidence-tape read-only seal, hand-tuned light/dark.
- Shell: grouped sidebar with Easy/Learning tiles and honest status tags, breadcrumb, global case/evidence switcher,
  Ctrl+K palette (features, concepts, labs), Learn Mode, global job dock (progress, ETA, stop/resume).
- Recovery UX: Disk Lens (partition bar + block allocation map from `blkls`, file runs and grades, hover loupe,
  click-to-filter, zoom to used extent), three-pane Disk Explorer with inspector, Deleted Recovery with grade filters,
  meters and map highlight, partition ghosts with TestDisk agreement, carving engine choice + disk positions,
  media lightbox, imaging engine choice incl. E01 with ewfverify result, Hex jump chips.
- Forensics UX: Windows tabs (EVTX by event ID, Prefetch/LNK, Recycle Bin, $SI/$FN plot, derived evidence), Linux
  stats/brute-force cards/inferred-year markers, Memory process tree + IPv4 confidence toggle, Network bipartite
  graph filtering every table, Timeline swimlanes + brush + activity bursts, Evidence map + custody timeline.
- Education: concept map, lesson layout, Easy wizards guided by Loupe, Visual Lab challenges, Practice flow
  understand → practise → verify → **explain** (self-explanation graded by rubric, saved as case finding),
  Investigation case board with citation chips, Assessment radar.
- Verification: E01 (ewfacquire/ewfverify round trip + Plaso E01 vs fls), Prefetch/LNK vs Plaso, Deleted screen =
  engine = icat, block map = grades, syslog year from mtime, IPv4 confidence instead of dropping hits.
- Backend: `/blockmap` (+ start/end zoom, used_end), standalone `lnk`/`prefetch` evidence kinds, `/api/edu/practice/{id}/explain`,
  content API no longer exposes scenario answers or rubrics, index.html served no-cache.
- Bilingual learning content: concepts, glossary, practice, assessment, scenario, Visual Lab text and grading/triage
  feedback now come as {ko, en} (test keeps it that way); only grading keywords stay as matching patterns.
- Bilingual engine output: EVTX event meanings, $SI/$FN and Linux account flags, syslog-year assumptions and IOC
  reasons are {ko, en}; stored timeline text carries both ('Logon success (로그온 성공)') so search works in either.
- Analysis screens offer matching evidence from other cases when the current case has none; Memory flags results
  made before IP confidence scoring and asks for a re-run.
- Requirements changes: none.

## 0.2.0 — 2026-12-06
- Multi-FS labs: FAT32/GPT (mtools, sgdisk), NTFS (mkntfs + ntfscp + own MFT delete), ext4 (debugfs), all deterministic
  via libfaketime; new grade classes (resident, metadata_reused, carve_only, lost_fragmented). 12 lab recipes.
- User-level engines without sudo (`scripts/fetch-tools.sh` → `tools/root`): PhotoRec, TestDisk, ddrescue, smartctl,
  ExifTool, TSK CLI, foremost. Adapters with provenance; PhotoRec column in the accuracy report.
- Windows: EVTX, registry (regipy), LNK, Prefetch, `$I`, `$SI/$FN` timestomp detection, derived-evidence extraction.
- Linux: accounts, auth.log brute force/sudo/useradd, cron/systemd persistence, shell history, dpkg, own systemd
  journal parser (identical to journalctl on real journals).
- Browser & metadata: Chrome/Firefox history and downloads, EXIF/GPS, OOXML, PDF; ExifTool side by side.
- Memory: Volatility 3 adapter (separate process), process tree, pslist/psscan diff, IOC scan.
- Public datasets fetched on demand with pinned SHA-256 and license records (regipy, python-evtx, Digital Corpora M57).
- UI: Memory, Windows, Linux, Browser & Metadata pages replace the planned placeholders; timeline shows all sources.
- Docs: ADMIN_INSTALL.md (sudo commands for an administrator).
- Requirements changes: none.

## 0.1.0 — 2026-12-06
- Core: TSK disk layer (raw/E01/device read-only), recoverability grading A–D with reasons, recovery with output
  safety guard, signature carver, lost-partition scanner + overlay preview, ddrescue-style imager with resumable map,
  jobs with provenance, case/evidence/chain of custody/audit, timeline, case search, HTML/JSON/CSV reports, TShark network.
- Lab Image Factory: deterministic FAT16 images + answer manifests (6 recipes), scenario PCAP generator, accuracy CLI.
- Education: content graph (11 concepts, 22 terms, 3 visual labs, 5 practice tasks, 1 scenario, 10 assessment items,
  3 Easy wizards), manifest grading, progress + weakness recommendations.
- UI: React workbench with all 16 areas + 6 centers, Learn Mode, Ctrl+K palette, ko/en, light/dark.
- Requirements changes: none (REQUIREMENTS.md is verbatim).
