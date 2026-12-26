# Architecture

```
 frontend (React, hash routes)  ─┐
 CLI (python -m dfc)            ─┼─► FastAPI (127.0.0.1:8760) ─► services / jobs ─► engines (adapters)
 tests (pytest, TestClient)     ─┘          │                         │            ├ pytsk3 (TSK 4.15), pyewf
                                            ▼                         ▼            ├ tshark (subprocess)
                                     SQLite WAL (cases, evidence,   data/cases/N/  ├ DFC carver / imager / part-scan
                                     custody, audit, jobs, events,  recovered,     └ volatility3, evtx, regipy, yara (installed, adapters pending)
                                     notes, progress)               carved, images
 education layer = content/*.yaml + edu.py (graph, grading)  — uses the same services/jobs, no own recovery logic
 Lab Image Factory = recipe(seed) → image + answer manifest  — feeds Practice, Investigation, accuracy tests
```

## ADRs (short)
1. **Python + FastAPI backend, SQLite.** Forensic engines with the best bindings are Python (pytsk3, pyewf, volatility3,
   regipy, python-evtx, yara). SQLite (WAL) per install keeps cases portable; separate DB name/dir from FAC.
2. **No sudo → user-level engines.** pytsk3/pyewf built from pip; system tools (tshark, e2fsprogs) used as subprocesses.
   GPL tools are only ever invoked as separate processes (no linking).
3. **Own carver, partition scanner and imager** because PhotoRec/TestDisk/ddrescue are unavailable without sudo. Adapters
   for those can be added; the built-in ones remain as fallbacks and teaching references.
   *Added 2026-12-22:* since 0.2.0 those engines run from `tools/root` without sudo (`scripts/fetch-tools.sh`); the
   built-in ones stay. TestDisk gets a short link to the image because it fails on long paths.
4. **Recoverability grade (A–D) with reasons** = deleted file's blocks vs. blocks owned by allocated files, plus header and
   full-content structure validation of what recovery would actually produce. FAT contiguity assumption is explicit.
   *Added 2026-12-23:* an image that ends early limits the grade: D when the content lies beyond its end, B when only part of it does.
5. **Copy-on-read overlay (`PatchedImg`)** previews partition fixes without writing anything, satisfying "apply to image first".
6. **Deterministic Lab Image Factory** (own FAT16 writer) instead of mkfs+mount (no root). Allocation rule = lowest free
   cluster, matching the Visual Lab simulation, so a simulated state can be exported to a real image and recovered by TSK.
7. **Jobs as threads + DB state**; running jobs become `interrupted` after restart; imaging resumes from its map file.
   *Added 2026-12-23:* the map is written before the image and every 5 s, always complete-or-old, and names its source. A disk is
   recognised by its serial number (udev), else by samples of the copy, because `/dev/sdb` is whatever was plugged in last.
8. **Content as YAML with a shared ID graph** (`c-*`, `f*`, `v-*`, `p-*`, `s-*`, `a-*`, `g-*`, `e-*`).
9. **Frontend: React + Vite, no component library.** Visual identity: evidence-tape seal band (read-only state is always
   visible), steel-teal actions, violet = simulation, red = write/danger.
10. **Which disk is this path on? Linux edition** (2026-12-23). `safety.py` follows `/sys/dev/block` down through LVM, LUKS, RAID and loop
    devices, all members of a btrfs pool, and the upper folder of an overlay. Results are refused when that set contains the source disk
    and also when it cannot be determined. Engines that ask for write access run confined by Landlock (`engines/readonly.py`); kernels
    without it (before 5.13) run them as before.
    *Added 2026-12-25:* the engines that analyse evidence run confined, not only those that ask for write access, and work in an empty folder from which DFC
    moves the results. The evidence is a read-only mount in the engine's own view; DFC holds the disks in use, so that they cannot be unmounted.
11. **Who may use DFC** (2026-12-25). One person on one PC, no password. Linux: the kernel says which account a local connection belongs to
    (`peer.py`); any other one gets 403. The Windows program opens its window with a key made at each start. An address that other PCs can reach
    (`DFC_HOST`, one exact address, never all of them) needs such a key too. Requests that another web page causes are refused. One data folder,
    one running DFC (`appserver.py`).
12. **Everything read from evidence has a limit** (2026-12-25): of a value, of a file, of the results compared with the free space. At a limit DFC
    stops, keeps what it has and says what is missing.
13. **Searching a whole image** (2026-12-27). `carve.py` reads 2 MiB blocks with a few threads and looks for every signature in one pass (YARA, which was
    already a dependency; without it plain Python gives the same answer). Where a file ends is found by following its structure, within limits. Places
    that cannot be read are left out and named; the job record says which engine searched and whether it reached the end (`completed`). A carving job
    that did not finish leaves a marker beside its files, and the next run moves them aside. A Rust module was faster at carving and was not taken:
    on Linux it would have added a toolchain to the installation. Measurements: `docs/PERFORMANCE_v0.6.0.md`, code: branch `candidate/rust-scan`.
