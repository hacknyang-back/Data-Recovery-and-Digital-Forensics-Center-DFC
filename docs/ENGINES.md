# Engines, licenses, integration

Status: `python -m dfc engines` (also the Engines page). Here: **21/23 available**; missing: Plaso, bulk_extractor
(need sudo — see `ADMIN_INSTALL.md`). User-level binaries live in `tools/root` (gitignored, `scripts/fetch-tools.sh`).

| Engine | Use in DFC | License | Integration |
|---|---|---|---|
| The Sleuth Kit (pytsk3 + CLI fls/icat/mmls) | volumes, FS (FAT/NTFS/ext/…), files, deleted, reads | IPL/CPL/Apache; pytsk3 Apache-2.0 | binding in-process; CLI as process |
| libewf (pyewf) | E01 read | LGPL-3.0+ | binding (dynamic) |
| libewf tools (ewfacquire, ewfverify) | E01 write + verify (Disk Imaging) | LGPL-3.0+ | subprocess (`tools/root`) |
| PhotoRec / TestDisk | carving; partition cross-check (analyze only, never Write). TestDisk asks for write access even then, so on Linux it runs under Landlock (`engines/readonly.py`) and on Windows against a handle that denies writing | GPL-2.0+ | separate process |
| GNU ddrescue | imaging (`engine: ddrescue`) | GPL-2.0+ | separate process |
| smartmontools | SMART in triage (devices) | GPL-2.0+ | separate process |
| ExifTool | metadata, shown beside built-in parsers | Artistic/GPL (Perl) | separate process |
| foremost | carving comparison | public domain | separate process |
| TShark | PCAP | GPL-2.0+ | separate process |
| Volatility 3 | memory (pslist, psscan, cmdline, netscan, malfind, dlllist) | Volatility Software License 1.0 | **separate process only** (`vol -r json`). Not in the Windows package: `dfc.cmd volatility` downloads it after the user accepts the licence |
| python-evtx | EVTX | Apache-2.0 | in-process |
| regipy | registry hives + plugins | MIT | in-process |
| liblnk / libscca (pylnk, pyscca) | LNK, Prefetch | LGPL-3.0+ | binding (dynamic) |
| defusedxml | safe XML for EVTX/OOXML | PSF | in-process |
| zstandard | compressed systemd-journal fields | BSD-3 | in-process |
| e2fsprogs, ntfsprogs, mtools, libfaketime | lab image generation only (never on evidence) | GPL/LGPL | separate process |
| Own parsers | systemd journal format, Chrome/Firefox SQLite, `$I`, `$SI/$FN`, auth.log, IOC scan | DFC | in-process |

Rule: GPL tools are never linked, only executed; the exact command line is stored as provenance and shown in the UI.

## Public datasets (`backend/dfc/datasets.py`, fetched on demand into `data/datasets/`, never committed)
Every entry pins the SHA-256 of the download and writes a `.SOURCE.txt` with source, license and URL.
| Dataset | Source | License |
|---|---|---|
| NTUSER.DAT, NTUSER_BAGMRU.DAT, SYSTEM, SOFTWARE, SAM, UsrClass.dat, Amcache.hve | regipy test data | MIT |
| security.evtx, system.evtx | python-evtx test data | Apache-2.0 |
| m57-pat-2009-12-05.mem (Windows XP RAM, 510 MB) | Digital Corpora 2009-M57-Patents | Digital Corpora terms (research/education) |
| NeroInfoTool.lnk, example.lnk, 4 Prefetch files (v17/v23/v30), image.E01 (ext2) | Plaso test data @56af18e | Apache-2.0 |
