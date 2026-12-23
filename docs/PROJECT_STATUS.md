# Project status — 2026-12-22 (v0.3.1)

Legend: **계획** planned · **구현** implemented · **검증** verified with real engine + lab data (automated test) ·
**시뮬레이션** educational simulation · **제한** limitation.

## 16 professional areas
| # | Area | Status | Notes / limits |
|---|---|---|---|
| 01 | Disk Explorer | 검증 | raw + E01 via TSK/pyewf; MBR/GPT; FAT16/FAT32/NTFS/ext4/ext2 verified (labs + Plaso E01 vs `fls`). **Block map** (`blkls -l -e` + data runs + grades, zoom to used extent) agrees with Deleted grades (test). Three-pane UI: lens, files, inspector (MACB, runs → Hex). SMART via smartctl in triage (device only). |
| 02 | Deleted Recovery | 검증 | Grades A–D with reasons; 17/17 grade agreement; **screen = engine = `icat` byte-for-byte** (NTFS, FAT32, Windows lab). UI: grade filters, recoverability meters, map highlight of each file's runs, reasons panel. |
| 03 | Partition Recovery | 검증 | Own scan + overlay preview; TestDisk cross-check shown per candidate; candidates drawn as ghosts on the disk bar. Device write mode intentionally absent. |
| 04 | File Carving | 검증 | Engine choice in UI (DFC / PhotoRec), positions strip over the disk, gallery + detail drawer → Hex. No fragment reassembly. |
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
| Design system v0.3 (cat 루페, tokens, lens panels), Learn Mode, palette, ko/en, light/dark, job dock with ETA | 구현 (automated browser test `tests/test_ui.py`: 25 screens in all four modes, two in Korean and two in English) |
| HackNyang Shared Foundation 1.0.0: tokens + DFC brand slots, four modes (Ember/Classic × light/dark) | 구현 (tokens only; HSF shell/Ember rail not adopted; HSF audit 2026-12-22) |
| Honest status in GUI (검증/구현/시뮬레이션 chips from `frontend/src/areas.ts`) | 구현 |

## 6 education centers
| Center | Status | Notes |
|---|---|---|
| Learning | 구현 | Every lesson opens in the browser test. Concept map (prereq graph, read state), lesson layout with real bytes + misconceptions, glossary. Needs NTFS/ext4/memory depth. |
| Easy | 검증 | All 3 wizards end with the original files (graded against the manifest); the photo wizard is also clicked through in a browser. Loupe as guide (mood follows the job), same real jobs, expert-screen link; bad-sector simulation only in training cases. |
| Visual Lab | 시뮬레이션 + 검증 | FAT create/delete/overwrite/fragment/TRIM with synced map/FAT/dirent hex, rewind, export → real image (TSK grade matches, tested). Live challenges (make an A, a C and a no-overwrite B). Hash avalanche (real SHA-256). ddrescue phases. Missing: NTFS/ext4/GPT/carving/memory/packet sims, real-image structure mode beyond Hex. |
| Practice | 검증 | 5 tasks: understand → practise in the real screens → manifest grading → **self-explanation** graded by keyword rubric and saved as a case finding (tested). |
| Investigation | 검증 | The scenario can be solved from the evidence alone (test). Case board: briefing, evidence board linked to real evidence, citation chips per question. 1 scenario. Accepted answers no longer exposed by the content API (tested). |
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

Still open (recorded, not changed in v0.3.1):
- Education grading: grading and answer handling stay as they are (user decision 2026-12-22, current policy kept).
- Firefox downloads are not parsed.
- Insider scenario asks for a deletion time that FAT does not store; a few ko/en mix-ups; some buttons fail silently.
- User-level TestDisk cannot read E01 (built without libewf); the reason is now shown.
- HSF shell (Ember floating rail) not adopted; first-load requests grew 17 → 19 (cause not found).

Not verified: physical devices (never touched), images ≥ 10 GB of real data, Safari and screen readers. Ubuntu 24.04 was checked on
2026-12-23 (install, tests; see TEST_REPORT).

## Windows edition (0.3.1-windows-dev2, 2026-12-23): development build, not a release
Same repository, same screens and content; only OS-specific parts are separate (`docs/windows/`). Checked on one Windows 11
PC only; results and what was not tested are in `docs/windows/VERIFICATION.md`.
- **Real disks are switched off** on Windows (source protection not verified on real devices); image files only.
- Shared code changed for both systems. It **was run on Linux (Ubuntu 24.04) on 2026-12-23**, reviewed again and corrected, see
  the first section of TEST_REPORT. Those corrections **passed on Windows** the same day (327 passed, 7 skipped, 0 failed). What changed: outputs can no longer
  replace other evidence or files DFC did not write; a resumed copy checks its source; damaged files, caps and time-zone
  assumptions are shown; Easy partition path and Visual Lab TRIM rewind fixed; long tables are drawn as they are scrolled;
  the partition scan no longer fails on chance ext magic bytes; exported Visual Lab images grade as the simulation shows;
  deleted files whose content is all zero are graded B; big cases open in under a second instead of 2.4–3.6 s.
- Not code-signed; DFC has no LICENSE file yet; both must be settled before a public Windows release.

## Next (priority order)
This list is DFC's NEXT (there is no separate NEXT.md).
0. Run `scripts/test.sh` on Linux once more: the Windows rerun changed `imaging.py` (source check) and tests (`docs/windows/NEXT.md`).
   Then the owner decides about merging `feature/windows-edition` into `main`.
1. Education content for the new areas: concepts (NTFS MFT/$SI-$FN, ext4 extents, EVTX logons, journal, memory),
   practice tasks + an investigation scenario on lab-linux-server / lab-windows-user, Visual Lab sims (NTFS MFT,
   ext4 inode/extent, GPT, carving).
2. Hash sets + YARA scan job; content keyword index; Hex bookmarks; case tags.
3. Linux memory (needs ISF symbols); Plaso/bulk_extractor once installed by an admin; real browser DB samples.
4. The browser test in CI (it exists as `tests/test_ui.py`); ≥10 GB images with real data (a mostly empty 12 GB image works, see TEST_REPORT).
5. Resume an interrupted E01 acquisition (today it must be started again under another name).
