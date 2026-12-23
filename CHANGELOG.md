# Changelog

## 미배포: Windows 개발판 (0.3.1-windows-dev2) — 2026-12-23
정식 배포가 아닙니다. 저장소는 하나로 유지하고, 화면·분석·교육 콘텐츠는 Linux와 같은 파일을 씁니다. 바뀐 공통 코드는 Linux(Ubuntu 24.04)에서 시험하고 다시 고쳤으며([TEST_REPORT](docs/TEST_REPORT.md)), 그 뒤 Windows 11에서도 전체 시험을 통과했습니다(327 통과, 7 건너뜀, 실패 0). 자세한 내용은 [docs/windows](docs/windows/ARCHITECTURE.md)에 있습니다.
- Windows: Python·Node.js 설치 없이 실행하는 포터블 ZIP과 전용 창, 실행·정지·상태·시험·빌드 스크립트(`scripts/windows/`), 한글·공백·260자 넘는 경로, 장치 이름·정션·하드 링크·대체 스트림을 이용한 증거 덮어쓰기 차단. 이름 옆에 `WIN` 표시가 붙습니다. 실제 디스크 분석은 꺼 두었습니다.
- 보호(공통): 복구·카빙·이미징의 출력이 등록된 다른 증거나 DFC가 만들지 않은 파일을 덮어쓸 수 있던 문제를 막았습니다. 디스크 복제를 이어 할 때 원본이 바뀌었으면 거부합니다(전에는 ‘완료’로 표시될 수 있었음). ddrescue 결과의 기본 이름은 `ev<번호>.ddrescue.dd`입니다.
- 분석(공통): 손상된 파일 하나 때문에 아티팩트 분석이나 사건 검색 전체가 실패하지 않습니다. 읽지 못한 항목과 상한에 걸린 항목의 수를 작업 상태, 사건 화면, 보고서에 표시합니다. 저장 공간 부족은 작업 실패로 끝납니다.
- 시간(공통): 시간대가 없는 기록(FAT, syslog, dpkg)을 어떻게 읽었는지 화면과 보고서에 표시합니다. 메모리 프로세스 시작 시각은 항상 UTC로 읽습니다. 1970년 이전 시각도 타임라인에 나옵니다.
- 메모리(공통): IP·URL·메일 주소는 200개까지 보여 주고, 더 있으면 전체 개수를 함께 표시합니다.
- 화면(공통): Easy 마법사의 ‘USB 구조’ 경로 상태와 Visual Lab TRIM 되감기 뒤 내보내기를 고쳤습니다. 긴 표는 스크롤한 만큼만 그립니다. Linux 분석의 무차별 대입 경고 아이콘이 화면을 덮을 만큼 크게 나오던 문제, 화면을 옮길 때 ‘작업할 사건을 고르세요’가 잠깐 보이던 문제를 고쳤습니다. 무차별 대입 주소가 많으면 로그인에 성공한 주소와 시도가 많은 주소를 먼저 5개 보여 줍니다.
- 정확성(공통): 무작위 데이터가 ext4 표시와 우연히 같을 때 파티션 스캔이 실패하던 문제를 고쳤습니다. 백업 슈퍼블록만 남아도 파일시스템의 실제 시작 위치를 계산합니다. 삭제된 파일의 내용이 전부 0이면 A 대신 B(지워졌거나 TRIM된 가능성)로 매깁니다. 복제본 비교는 읽지 못한 곳이 있으면 해시가 같아도 그 사실을 먼저 알립니다.
- 교육(공통): Visual Lab에서 내보낸 실습 이미지가 파일 이름에 맞는 실제 형식(JPG, PNG, PDF 등)으로 만들어져, 화면의 등급과 분석 결과의 등급이 같습니다. 채점 방식은 그대로입니다.
- 안정성(공통): 디스크가 가득 차서 작업이 끝난 상태를 저장하지 못하면 작업이 계속 ‘실행 중’으로 남던 문제를 고쳤습니다. 실패를 바로 보여 주고, 공간이 생기면 기록합니다. 타임라인을 다시 만들다 저장에 실패해도 이전 타임라인이 남습니다. 작업이 끝날 때마다 시스템 자원이 하나씩 남던 문제를 고쳤습니다.
- 원본 보호(Linux): btrfs, LVM, 암호화 볼륨, RAID에서도 결과를 원본과 같은 디스크에 저장하지 않습니다. 어느 디스크인지 알 수 없으면 거부합니다. TestDisk가 증거를 쓰기로 여는 것을 커널이 막습니다. `dfc app`이 만드는 파일은 본인만 읽을 수 있습니다.
- 디스크 복제(공통): 짧게 읽힌 곳을 읽은 것으로 기록하던 문제, 저장 공간이 가득 차면 불량 섹터로 기록하던 문제, 시작 직후 꺼지면 다시 할 수 없던 문제를 고쳤습니다. 장치는 일련번호나 내용으로 확인한 뒤에만 이어 복제합니다.
- v0.3.2 후보에서 옮긴 수정(공통): 장치를 ddrescue로 복제하다 끊기면 ‘다른 원본’이라며 이어서 하지 못하던 문제를 고쳤습니다. v0.3.1에서 멈춘 복제는 원본과 비교해 맞으면 그 파일에 이어서 쓰고, 다르면 옛 파일을 두고 새 이름(`ev<번호>.dfc.dd`)으로 처음부터 복제합니다. ext4·FAT 이미지의 아티팩트 분석도 읽지 못한 폴더를 알립니다.
- v0.3.2 후보의 재검토에서 나온 수정(공통): 전원이 꺼지거나 저장 디스크가 나중에 쓰기에 실패해도 틀린 복제본을 ‘완료’로 보고하지 않습니다(DFC 이미저, ddrescue, E01). 이어 하기 전에 일련번호가 같아도 내용을 비교합니다. 복제 도중 원본이 뽑히면 멈추고 알립니다. 한 파일에는 한 작업만 씁니다. 화면에서 새 파일로 처음부터 복제할 수 있습니다. Windows에서는 아직 시험하지 않았습니다.
- 손상 자료(공통): 중간에 잘린 이미지에서도 남은 파일을 보여 주고 복구합니다. 내용이 이미지 밖에 있으면 D, 일부만 있으면 B로 매깁니다. 이벤트 로그에서 빠진 기록의 수를 정확히 셉니다. 손상된 ext4에서 블록 맵이 끝나지 않던 문제를 고쳤습니다.
- 이름과 검색(공통): 긴 한글 파일 이름도 복구합니다(Linux). 사건 검색에서 `%`와 `_`를 글자 그대로 찾고, 이벤트가 200개를 넘으면 그렇다고 알립니다. 타임라인 CSV 단추가 화면을 글자로 바꾸지 않고 파일로 저장합니다.
- 디스크 복제(Windows): 복제를 멈춘 사이 원본 파일이 이름, 크기, 수정 시각이 같은 다른 파일로 바뀐 것을 알아채지 못하던 문제를 고쳤습니다.
- 실습 이미지(Linux): `gdisk` 없이 만들어지고, 시스템에 설치한 libfaketime을 찾아 언제 만들어도 같은 이미지가 됩니다.
- 상태 표시(공통): 자동 시험을 더해 미디어 복구, 타임라인, 보고서, 사건 작업공간, Easy, Investigation을 ‘검증’으로 바꿨습니다.
- 시험(공통): 시험이 끝나면 임시 자료를 스스로 지웁니다. 전에는 한 번 돌릴 때마다 수 GB가 남았습니다.
- 속도(공통): 사건을 열 때 분석 결과 전체를 매번 다시 받지 않습니다. 파일 2만 개와 로그 3만 줄이 있는 사건에서 화면이 뜨는 시간이 2.4~3.6초에서 1초 안쪽으로 줄었습니다.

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
