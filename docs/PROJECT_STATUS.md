# Project status — 2026-12-23 (v0.3.2)

Legend: **계획** planned · **구현** implemented · **검증** verified with real engine + lab data (automated test) ·
**시뮬레이션** educational simulation · **제한** limitation.

## 16 professional areas
| # | Area | Status | Notes / limits |
|---|---|---|---|
| 01 | Disk Explorer | 검증 | raw + E01 via TSK/pyewf; MBR/GPT; FAT16/FAT32/NTFS/ext4/ext2 verified (labs + Plaso E01 vs `fls`). **Block map** (`blkls -l -e` + data runs + grades, zoom to used extent) agrees with Deleted grades (test). Three-pane UI: lens, files, inspector (MACB, runs → Hex). SMART via smartctl in triage (device only). |
| 02 | Deleted Recovery | 검증 | Grades A–D with reasons; 17/17 grade agreement; **screen = engine = `icat` byte-for-byte** (NTFS, FAT32, Windows lab). UI: grade filters, recoverability meters, map highlight of each file's runs, reasons panel. |
| 03 | Partition Recovery | 검증 | Own scan + overlay preview; TestDisk cross-check shown per candidate; candidates drawn as ghosts on the disk bar. Device write mode intentionally absent. |
| 04 | File Carving | 검증 | Engine choice in UI (DFC / PhotoRec), positions strip over the disk, gallery + detail drawer → Hex. No fragment reassembly. |
| 05 | Media Recovery | 구현 | Gallery over recovered/carved images. No EXIF/date filter yet. |
| 06 | Disk Imaging | 검증 | Engine choice DFC 2-phase (resumable map) / GNU ddrescue / **E01 via ewfacquire + ewfverify** (round trip on NTFS/ext4/FAT32: stored MD5 = raw MD5, pyewf stream identical, grades identical). |
| 07 | Hex & Sector | 검증 | 512 B paging, templates, search, goto, jump chips for partitions/FS starts, links from Disk/Carving. Bookmarks missing. |
| 08 | Memory | 검증 (Windows) | Volatility 3 (separate process) on M57 XP RAM; collapsible process tree, hidden = psscan-only highlighted, per-process netscan; IOC scan keeps every IPv4 hit with **confidence** (OID-like / x.y.0.0 → low, toggle in UI). Linux memory **구현, 미검증**. |
| 09 | Windows | 검증 | EVTX, registry, `$I`, timestomp ($SI vs $FN plotted); **Prefetch v17/v23/v30 (incl. Win10 MAM) and LNK verified against Plaso test data**; standalone .lnk/.pf files register as their own evidence kinds (tested). |
| 10 | Linux | 검증 | accounts, auth (brute force → success), persistence, history, dpkg, own journal parser (= journalctl). **syslog year inferred from the log file mtime with month rollover** (per-event `year_inferred`, assumption shown); analyst override. |
| 11 | Network | 검증 | tshark: conversations, protocols, DNS/HTTP/TLS-SNI; internal/external bipartite graph that filters every table. |
| 12 | Browser & Metadata | 검증 (lab) | Chrome/Edge History (visits, typed, downloads), Firefox places; EXIF/GPS (agrees with ExifTool), OOXML core props, PDF info. Only lab-generated browser DBs so far (real schema, synthetic content). Cache, cookies, Safari missing. |
| 13 | Timeline | 구현 | All sources, source swimlanes with brush, **activity bursts** (gap-based reconstruction, suspicious-keyword ranking), event → evidence link, CSV. Screen shows the first 20,000 events and says so; CSV/JSON exports are complete (test). FAT local-time offset not normalized. |
| 14 | Evidence Center | 검증 | hashes, re-verify, custody timeline, **evidence map** (evidence → jobs → results, derived evidence linked). |
| 15 | Reports & Export | 구현 | HTML (print→PDF) with provenance, JSON, CSV; in-app preview + per-job provenance list. No templates. |
| 16 | Case Workspace | 구현 | evidence cards with per-kind 'open in' actions, jobs, notes, audit, case-wide search, training/real separation. Tags missing. |

## Cross-cutting
| Capability | Status |
|---|---|
| Jobs (progress, cancel, interrupted→resume) | 구현 (imaging resume 검증; cancel only where the kind really stops, duplicate submit returns the running job — tests) |
| Provenance on every job result | 구현 |
| Case search (names, hashes, events, notes) | 구현; keyword/regex content index 계획 |
| Hash sets / NSRL / YARA | 계획 (yara-python installed) |
| Triage (what first) | 구현 |
| Result verification (structure + manifest hash) | 검증 |
| Engine detection + install hints + licenses | 구현 |
| Design system v0.3 (cat 루페, tokens, lens panels), Learn Mode, palette, ko/en, light/dark, job dock with ETA | 구현 (browser sweep, see TEST_REPORT) |
| HackNyang Shared Foundation 1.0.0: tokens + DFC brand slots, four modes (Ember/Classic × light/dark) | 구현 (tokens only; HSF shell/Ember rail not adopted; HSF audit 2026-12-22) |
| Honest status in GUI (검증/구현/시뮬레이션 chips from `frontend/src/areas.ts`) | 구현 |

## 6 education centers
| Center | Status | Notes |
|---|---|---|
| Learning | 구현 | Concept map (prereq graph, read state), lesson layout with real bytes + misconceptions, glossary. Needs NTFS/ext4/memory depth. |
| Easy | 구현 | 3 wizards with Loupe as guide (mood follows the job), same real jobs, expert-screen link; bad-sector simulation only in training cases. |
| Visual Lab | 시뮬레이션 + 검증 | FAT create/delete/overwrite/fragment/TRIM with synced map/FAT/dirent hex, rewind, export → real image (TSK grade matches, tested). Live challenges (make an A, a C and a no-overwrite B). Hash avalanche (real SHA-256). ddrescue phases. Missing: NTFS/ext4/GPT/carving/memory/packet sims, real-image structure mode beyond Hex. |
| Practice | 검증 | 5 tasks: understand → practise in the real screens → manifest grading → **self-explanation** graded by keyword rubric and saved as a case finding (tested). |
| Investigation | 구현 | Case board: briefing, evidence board linked to real evidence, citation chips per question. 1 scenario. Accepted answers no longer exposed by the content API (tested). |
| Assessment | 구현 | 10 items, competency radar, weakness-based review. |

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

Still open (recorded, not changed in v0.3.1 or v0.3.2):
- Two NTFS partitions in one image: a file with the same name and MFT number in the second one gets the first one's extracted copy.
- Temporary copies (browser databases, documents) go to the system temp folder without a check of its disk.
- Education grading: grading and answer handling stay as they are (user decision 2026-12-22, current policy kept).
- Caps of the analyses (metadata, logs, journal, EVTX) are not shown (Windows/Linux/browser).
- A cut-off PCAP fails the whole network analysis (the reason is shown). One very long Korean file name fails a whole recovery.
- Memory IOC list is capped at 50 without saying so; Firefox downloads are not parsed.
- Linux logs without a time zone and dpkg times are not marked as assumed (same family as the FAT local-time item).
- Easy "USB structure" wizard shows wrong states on the partition path; Visual Lab TRIM rewind exports a different image.
- Insider scenario asks for a deletion time that FAT does not store; a few ko/en mix-ups; some buttons fail silently.
- Large tables are not virtualized.
- User-level TestDisk cannot read E01 (built without libewf); the reason is now shown.
- HSF shell (Ember floating rail) not adopted; first-load requests grew 17 → 19 (cause not found).

Not verified: physical devices (never touched), install on a clean Ubuntu 24.04 machine (tests ran on 24.04 in a cloud container), images ≥ 10 GB of real data, Safari and screen readers.

## Next (priority order)
This list is DFC's NEXT (there is no separate NEXT.md); `docs/ROADMAP.md` is the same plan for readers.
0. Test with real hardware: a disposable disk behind a write blocker, a failing disk, an unplugged USB source, real LVM/LUKS/RAID.
1. Visible caps in artifact jobs; time-zone assumption chips (Linux, dpkg, FAT); Easy wizard and Visual Lab export states
   (fixed on `feature/windows-edition`). Then an install check on a clean Ubuntu 24.04 machine.
2. Education content for the new areas: concepts (NTFS MFT/$SI-$FN, ext4 extents, EVTX logons, journal, memory),
   practice tasks + an investigation scenario on lab-linux-server / lab-windows-user, Visual Lab sims (NTFS MFT,
   ext4 inode/extent, GPT, carving).
3. Hash sets + YARA scan job; content keyword index; Hex bookmarks; case tags.
4. Linux memory (needs ISF symbols); Plaso/bulk_extractor once installed by an admin; real browser DB samples.
5. Playwright E2E in CI; large-image performance test (≥10 GB sparse image) incl. block map.
