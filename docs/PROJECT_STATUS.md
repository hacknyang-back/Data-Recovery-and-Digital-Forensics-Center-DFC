# Project status — 2027-01-01 (v0.7.0)

v0.7.0은 18단원 과정 ‘루페 아카데미’를 더하고 틀린 교육 내용을 고친 판입니다([이야기](LESSONS_v0.7.0.md), [설계표](ACADEMY_MATRIX.md)). Windows에서는 파티션별 추출, 복구 중단과 출력 보호, 블록 지도, 목록과 미리보기, 교육 기록 보호를 개선했습니다. [실측 범위와 한계](windows/VERIFICATION.md)를 확인하세요. 바뀐 것은 [CHANGELOG](../CHANGELOG.md)에 있습니다.

장시간 조사에서 사건 요약과 개별 작업을 분리하고, 결과 변경에 맞춰 보고서용 요약을 갱신합니다. 감사 이력 전체를 JSON으로 내보낼 수 있습니다. 합성 작업 3,000건 대조와 두 번의 동일 프로세스 검증을 수행했습니다. 최종 719회 시험에서 첫 구간과 끝 구간의 복구 중앙값은 109ms였습니다. 1차 시험에서 관찰한 복구 속도 편차, 전체 보고서 메모리와 독립 Linux 환경 검증은 남아 있습니다.

Legend: **계획** planned · **구현** implemented · **검증** verified with real engine + lab data (automated test) ·
**시뮬레이션** educational simulation · **제한** limitation.

## 16 professional areas
| # | Area | Status | Notes / limits |
|---|---|---|---|
| 01 | Disk Explorer | 검증 | raw + E01 via TSK/pyewf; MBR/GPT; FAT16/FAT32/NTFS/ext4/ext2 verified (labs + Plaso E01 vs `fls`). **Block map** (`blkls -l -e` + data runs + grades, zoom to used extent) agrees with Deleted grades (test). Three-pane UI: lens, files, inspector (MACB, runs → Hex). SMART via smartctl in triage (device only). |
| 02 | Deleted Recovery | 검증 | Grades A–D with reasons; 17/17 grade agreement; **screen = engine = `icat` byte-for-byte** (NTFS, FAT32, Windows lab). UI: grade filters, recoverability meters, map highlight of each file's runs, reasons panel. |
| 03 | Partition Recovery | 검증 | Own scan (one pass, graded against a list of what was put into 3,000 generated images) + overlay preview; real start computed from backup boot sectors and superblocks; TestDisk cross-check shown per candidate; candidates drawn as ghosts on the disk bar. Device write mode intentionally absent. |
| 04 | File Carving | 검증 | One pass, ends found by file structure (JPEG, PNG, GIF, PDF, ZIP); unreadable places are skipped and listed; unfinished results are marked. Engine choice in UI (DFC / PhotoRec), positions strip over the disk, gallery + detail drawer → Hex. No fragment reassembly. |
| 05 | Media Recovery | 검증 | Gallery over recovered/carved images: every picture is decodable and byte-identical to the lab original, and is drawn in the browser (tests). No EXIF/date filter yet. |
| 06 | Disk Imaging | 검증 | Engine choice DFC 2-phase (resumable map) / GNU ddrescue / **E01 via ewfacquire + ewfverify** (round trip on NTFS/ext4/FAT32: stored MD5 = raw MD5, pyewf stream identical, grades identical). |
| 07 | Hex & Sector | 검증 | 512 B paging, templates, search, goto, jump chips for partitions/FS starts, links from Disk/Carving. Bookmarks missing. |
| 08 | Memory | 검증 (Windows) | Volatility 3 (separate process) on M57 XP RAM; collapsible process tree, hidden = psscan-only highlighted, per-process netscan; IOC scan keeps every IPv4 hit with **confidence** (OID-like / x.y.0.0 → low, toggle in UI). Linux memory **구현, 미검증**. |
| 09 | Windows | 검증 | EVTX, registry, `$I`, timestomp ($SI vs $FN plotted); **Prefetch v17/v23/v30 (incl. Win10 MAM) and LNK verified against Plaso test data**; standalone .lnk/.pf files register as their own evidence kinds (tested). |
| 10 | Linux | 검증 | accounts, auth (brute force → success), persistence, history, dpkg, own journal parser (= journalctl). **syslog year inferred from the log file mtime with month rollover** (per-event `year_inferred`, assumption shown); analyst override. |
| 11 | Network | 검증 | tshark: conversations, protocols, DNS/HTTP/TLS-SNI; internal/external bipartite graph that filters every table. |
| 12 | Browser & Metadata | 검증 (lab) | Chrome/Edge History (visits, typed, downloads), Firefox places; EXIF/GPS (agrees with ExifTool), OOXML core props, PDF info. Only lab-generated browser DBs so far (real schema, synthetic content). Cache, cookies, Safari missing. |
| 13 | Timeline | 검증 | File times = `fls -m` on five labs (NTFS, ext4, FAT32), network times = TShark frame times (tests). All sources, source swimlanes with brush, **activity bursts** (gap-based reconstruction, suspicious-keyword ranking), event → evidence link, CSV. Screen shows the first 20,000 events and says so; CSV/JSON exports are complete (test). FAT local time is read in this PC's zone and marked as an assumption. |
| 14 | Evidence Center | 검증 | hashes, re-verify, custody timeline, **evidence map** (evidence → jobs → results, derived evidence linked). |
| 15 | Reports & Export | 검증 | Report, JSON and CSV checked item by item against the case, including a changed evidence file and hostile text (tests). HTML (print→PDF) with provenance, JSON, CSV; in-app preview + per-job provenance list. No templates. |
| 16 | Case Workspace | 검증 | Cases stay separate and survive a restart (tests). evidence cards with per-kind 'open in' actions, jobs, notes, audit, case-wide search, training/real separation. Tags missing. |

## Cross-cutting
| Capability | Status |
|---|---|
| Jobs (progress, cancel, interrupted→resume) | 검증 (imaging resume also after DFC was killed; cancel only where the kind really stops, duplicate submit returns the running job — tests) |
| Provenance on every job result | 검증 (every kind of job, test fails when a new kind is not covered; `import_dataset` only by its pinned hash) |
| Case search (names, hashes, events, notes) | 검증; keyword/regex content index 계획 |
| Hash sets / NSRL / YARA | 계획 (yara-python installed) |
| Triage (what first) | 검증 for images (incl. a real LUKS volume); the SMART branch only with prepared answers, never a real disk |
| Result verification (structure + manifest hash) | 검증 |
| Engine detection + install hints + licenses | 검증 (with all external engines absent the rest still works) |
| Design system v0.3 (cat 루페, tokens, lens panels), Learn Mode, palette, ko/en, light/dark, job dock with ETA | 구현 (automated browser test `tests/test_ui.py`: 25 screens in all eight modes) |
| HackNyang Shared Foundation 1.3.0: tokens + DFC brand slots, four looks (Classic, Ember, Arena, One screen) × light/dark | 구현 (tokens and look style sheets; HSF shell not adopted; 25 screens × 8 modes in Chromium by the automated test, contrast calculated; the main screens seen by eye in Edge in all eight modes and at phone width) |
| Honest status in GUI (검증/구현/시뮬레이션 chips from `frontend/src/areas.ts`) | 구현 |

## 7 education centers
| Center | Status | Notes |
|---|---|---|
| Loupe Academy | 구현 | 18 units in Korean and English, two checks each (unit 18: three and a report), promotions after 03, 08 and 15, a badge at the end; locks for lessons only. Values shown are read from the lab samples and compared again by a test. The whole course was clicked through by a program in both languages, desktop and phone width. **Never tried with a learner.** |
| Learning | 구현 | Every lesson opens in the browser test. Concept map (prereq graph, read state), lesson layout with real bytes + misconceptions, glossary. Needs NTFS/ext4/memory depth. |
| Easy | 검증 | All 3 wizards end with the original files (graded against the manifest); the photo wizard is also clicked through in a browser. Loupe as guide (mood follows the job), same real jobs, expert-screen link; bad-sector simulation only in training cases. |
| Visual Lab | 시뮬레이션 + 검증 | FAT create/delete/overwrite/fragment/TRIM with synced map/FAT/dirent hex, rewind, export → real image (TSK grade matches, tested). Live challenges (make an A, a C and a no-overwrite B). Hash avalanche (real SHA-256). ddrescue phases. Missing: NTFS/ext4/GPT/carving/memory/packet sims, real-image structure mode beyond Hex. |
| Practice | 검증 | 8 tasks (FAT16, FAT32, NTFS, ext4): understand → practise in the real screens → manifest grading → **self-explanation** graded by keyword rubric and saved as a case finding (tested). |
| Investigation | 검증 | The scenario can be solved from the evidence alone (test). Case board: briefing, evidence board linked to real evidence, citation chips per question. 3 scenarios, each solved from what the screens show. Accepted answers no longer exposed by the content API (tested). |
| Assessment | 구현 | Grading of every item is tested; no engine is involved. 10 items, competency radar, weakness-based review. |

## v0.3.1 (2026-12-22): fixed and still open
Fixed in v0.3.1 (each has a regression test or a browser check, see TEST_REPORT):
- Re-verify that cannot read the evidence no longer stays "hash match"; it shows "could not check" in the screen and report.
- Stop only where the job really stops; a hash stop records nothing; a job that could not stop shows "done", not "cancelled".
- Same job twice (submit, re-verify, resume) returns the running one; the screen keeps updating after resume.
- User-level TShark works for network analysis (`fetch-tools.sh`); TestDisk cross-check works on long paths and shows failures.
- Recovery preview opens only case results. Bad input gets 400/403/404/409 with a reason instead of 500.
- Memory "hidden process" is not computed when pslist or psscan failed; timeline exports are complete; a non-browser
  SQLite no longer stops the browser screen; empty timeline search keeps the search box; failed loads show an error.
- Engines page fits 1280 px; one shared job poller, paused in hidden tabs; HSF 1.0.0 tokens and four modes.

## v0.3.2 (2026-12-23): Linux fixes
31 defects that v0.3.1 already had, in three groups: original protection, disk imaging, damaged files. Each one with its situation,
severity and how it was checked: `docs/DEFECTS_v0.3.2.md`; explained for students: `docs/LESSONS_v0.3.2.md`. Update test from a real
v0.3.1 install: TEST_REPORT. Three independent reviews found problems (R1-R6, S1-S8, T1-T5 in that file), all fixed; a fourth one
found nothing that blocks a release. History: `docs/DEVLOG.md`. Plan: `docs/ROADMAP.md`.
Real devices (`/dev/...`) are copied from the Easy Center only; the expert screens refuse them (same in v0.3.1).
**Not verified: physical disks (never tested)**, real LVM/LUKS/RAID (simulated device data only), the 5.15 kernel of Ubuntu 22.04, the
memory sample.

## v0.4.0 (2026-12-25): one code base for Linux and Windows
Merges v0.3.2 (`main`) and the Windows edition (`feature/windows-edition`). Which fix is where and which test keeps it:
`docs/MERGE_0.4.0.md`. Full test run: Windows 11 378 passed, Ubuntu 22.04 (kernel 6.8) 360 passed plus the
loop device tests as root, no failures (`docs/TEST_REPORT.md`). The Linux files and the Windows package are both in the v0.4.0 release.
- Windows edition: **real disks are switched off** (source protection not verified on real devices), not code-signed.
  Volatility 3 is not in its package; each user reads the licence and fetches it with `dfc.cmd volatility`.
- From the Windows branch, for both systems: caps and time-zone assumptions are shown; long tables are drawn as they are scrolled;
  long Korean file names are recovered; Easy partition path and Visual Lab TRIM rewind fixed; exported Visual Lab images grade as the
  simulation shows; deleted files whose content is all zero are graded B; big cases open in under a second instead of 2.4–3.6 s.

## v0.5.0 (2026-12-25): four looks, a security review, a licence
What was found and which test keeps it: `docs/SECURITY_LESSONS.md`. Licence: Apache-2.0 (`LICENSE`, `NOTICE`, `BRAND.md`).
Full test run: fresh Ubuntu 24.04 and 22.04 (GitHub Actions, on every pull request) and Windows 11, no failures (`docs/TEST_REPORT.md`,
`docs/windows/VERIFICATION.md`). A data folder made by the published v0.4.0 program opens as it was. What was checked by hand and what was
NOT RUN: `docs/TO_VERIFY.md`. A version tag can only be pushed with a test entry and a review entry in `memory/LOG.md` (`git gate`).

## v0.7.0 (2026-12-31): Loupe Academy
Course engine and lessons: `backend/dfc/academy.py`, `observe.py`, `observe_more.py`, `content/academy/`; rules for lessons and for other
products: `docs/ACADEMY_CONTRACT.md`. What was wrong in the teaching texts and how it was found: `docs/LESSONS_v0.7.0.md`. Sizes and times with
18 and 100 units: `docs/PERFORMANCE_v0.7.0.md`. For teachers: `docs/academy/`. ext4 lab images are built with named features and get the suffix `-v2`.
The expanded review now fits within 3.5 screens for all 18 units in both languages in the local Chromium test
(Classic, 1440×900, default questions). [Local PR #7 measurements](TEST_REPORT.md#pr-7-로컬-재검증) include the report fields and the earlier results.

Still open:
- Course: no observation with learners yet; the memory part reads records only (no small sample); `$R` files of the recycle bin are not in the sample.
- Check older derived evidence against the recorded partition before reusing it. New copies include the offset in their name and custody history.
- Education grading: grading and answer handling stay as they are (user decision 2026-12-22, current policy kept).
- A cut-off PCAP fails the whole network analysis (the reason is shown).
- Firefox downloads are not parsed.
- A few ko/en mix-ups; some buttons fail silently.
- User-level TestDisk cannot read E01 (built without libewf); the reason is now shown.
- HSF shell (Ember floating rail) not adopted; first-load requests grew 17 → 19 (cause not found).

Not verified: physical devices (never touched), images ≥ 10 GB of real data, Firefox, Safari and screen readers. Windows 10 and any PC other than the ones in `docs/windows/VERIFICATION.md`.

## Next (priority order)
`docs/ROADMAP.md` is the same plan for readers.
1. Test with real hardware: a disposable disk behind a write blocker, a failing disk, an unplugged USB source, real LVM/LUKS/RAID.
2. Watch a beginner work through the course (`docs/academy/OBSERVATION.md`), fix what stops them, only then add units. Visual Lab sims
   (NTFS MFT, ext4 inode/extent, GPT, carving).
3. Hash sets + YARA scan job; content keyword index; Hex bookmarks; case tags.
4. Linux memory (needs ISF symbols); Plaso/bulk_extractor once installed by an admin; real browser DB samples.
5. The Windows tests in CI; ≥10 GB images with real data (a mostly empty 12 GB image works, see TEST_REPORT).
6. Resume an interrupted E01 acquisition (today it must be started again under another name).
7. The owner decides on code signing for the Windows edition.
