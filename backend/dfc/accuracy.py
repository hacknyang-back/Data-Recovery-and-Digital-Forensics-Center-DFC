"""Engine accuracy against Lab Image Factory manifests: recovery rate, false positives, grade agreement."""
import hashlib
import tempfile
from pathlib import Path

from . import carve, disk, engines, labfactory
from .engines import adapters

GRADE_OK = {"recoverable": {"A"}, "resident": {"A"}, "partially_overwritten": {"B"}, "overwritten": {"C"},
            "fragmented": {"B"}, "carve_only": {"D"}, "lost_fragmented": {"D"}}


def _same_entry(entry, truth, fs):
    """An inode is local to a filesystem and can be reused. Never resolve identity by grade or bytes."""
    if truth.get("expected") == "metadata_reused":
        return False
    if entry.get("partition_offset") != truth.get("partition_offset"):
        return False
    if truth.get("inode") is not None and entry.get("inode") != truth["inode"]:
        return False
    folder, _, name = entry["path"].rpartition("/")
    parent, _, original = truth["path"].rpartition("/")
    if name != entry["name"] or original != truth["name"]:
        return False
    if fs not in ("FAT16", "FAT32"):
        return folder == parent and name == original
    if folder.casefold() != parent.casefold():
        return False
    if name.casefold() == original.casefold():
        return True
    # Only a deleted short name loses byte zero. An intact long name must match in full.
    short = truth.get("short_name") or original
    base, _, ext = short.partition(".")
    return (1 <= len(base) <= 8 and len(ext) <= 3 and "." not in ext and " " not in short
            and name.startswith("_") and name[1:].casefold() == short[1:].casefold())


def _classification(actual, original, structure):
    """Only whole matching 512-byte sectors at the original offsets count as evidence of partial recovery."""
    if actual is None or original is None:
        return "unverified"
    if actual == original:
        return "exact"
    for pos in range(0, min(len(original), len(actual)) - 511, 512):
        sector = original[pos:pos + 512]
        if any(sector) and sector == actual[pos:pos + 512]:
            return "partial"
    return "structure_only" if structure is True else "unrecoverable"


def _pair(entry, remaining, fs="FAT16", *, rows=None):
    """Require a unique match in both directions, independent of the two input orders."""
    matches = [f for f in remaining if _same_entry(entry, f, fs)]
    if len(matches) != 1:
        return None
    if rows is not None and sum(_same_entry(row, matches[0], fs) for row in rows) != 1:
        return None
    remaining.remove(matches[0])
    return matches[0]


_TARGETS = {"recoverable", "resident"}


def _score(img, fss, manifest, originals):
    default = (manifest["partition_lba"] * manifest["sector_size"] if "partition_lba" in manifest
               else fss[0]["offset"] if len(fss) == 1 else None)
    truth = [dict(f, partition_offset=f.get("partition_offset", default)) for f in manifest["files"] if f["deleted"]]
    targets = [f for f in truth if f["expected"] in _TARGETS]
    target_hashes = {f["sha256"] for f in targets}
    remaining = truth.copy()
    observations, unpaired = [], []
    recovered, meta_hashes = [], set()
    grade_agree = 0
    for fs in fss:
        offset = fs["offset"]
        rows = [dict(d, partition_offset=offset) for d in disk.deleted_with_recoverability(img, offset)]
        for d in rows:
            paired = _pair(d, remaining, manifest["format"], rows=rows)
            data = None
            if d["inode"] and d["size"]:
                data = disk.sample_bytes(img, offset, d["inode"])
                meta_hashes.add(hashlib.sha256(data).hexdigest())
            identity = {"partition_offset": offset, "inode": d["inode"], "observed_path": d["path"]}
            if paired is None:
                unpaired.append({**identity, "has_output": data is not None})
                continue
            expected = paired["expected"]
            check = disk.validate_bytes(d["name"], data)["ok"] if data is not None else None
            state = _classification(data, originals[paired["sha256"]], check)
            if data is None and d["grade"] == "D":
                state = "unrecoverable"
            matches_grade = d["grade"] in GRADE_OK.get(expected, set())
            grade_agree += matches_grade
            if expected in _TARGETS and state == "exact":
                recovered.append(paired["sha256"])
            observations.append({**identity, "expected_path": paired["path"], "expected": expected,
                                 "size_matches": paired["size"] == d["size"], "mtime": d.get("mtime"),
                                 "bytes_read": len(data) if data is not None else None,
                                 "grade": d["grade"], "grade_matches": matches_grade, "content": state})
    graded = len(observations)
    exact_hashes = len(set(recovered))
    return {
        "metadata_entries": observations, "unpaired_entries": unpaired,
        "unpaired_outputs": sum(d["has_output"] for d in unpaired),
        "missing_entries": [f["path"] for f in remaining],
        "missing_identities": [{k: f.get(k) for k in ("partition_offset", "inode", "path", "expected")} for f in remaining],
        "grade_errors": graded - grade_agree, "grade_agreement": f"{grade_agree}/{graded}",
        "recoverable_truth_files": len(targets), "meta_recovered_exact_files": len(recovered),
        "recoverable_truth_hashes": len(target_hashes), "meta_recovered_exact_hashes": exact_hashes,
        # Original keys count distinct hashes. Only a confirmed pair can now contribute a hit.
        "recoverable_truth": len(target_hashes), "meta_recovered_exact": exact_hashes,
        "meta_false_outputs": len(meta_hashes - {f["sha256"] for f in manifest["files"]}),
    }


def _check(r, td):
    originals = {}
    path, m = labfactory._build(r, Path(td), originals)
    img = disk.open_image(path)
    fss = [f for f in disk.filesystems(img)["filesystems"] if f["fs"]]
    deleted_truth = [f for f in m["files"] if f["deleted"]]
    metadata = _score(img, fss, m, originals)
    carved = {h["sha256"] for h in carve.carve(img.read, img.get_size())}
    pr = None
    if engines.detect("photorec")["available"]:
        files, _ = adapters.photorec_carve(path, Path(td) / f"pr-{r['id']}", ["jpg", "png", "pdf", "gif", "zip"])
        pr = {f["sha256"] for f in files}
    all_hashes = {f["sha256"] for f in m["files"]}
    with path.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != m["image_sha256"]:
            raise RuntimeError("lab image changed during accuracy checks")
    return {
        **metadata, "lab": r["id"], "fs": m["format"], "deleted": len(deleted_truth),
        "carved_exact_deleted": len({f["sha256"] for f in deleted_truth} & carved),
        "carved_total": len(carved), "carved_unmatched": len(carved - all_hashes),
        "photorec_exact_deleted": len({f["sha256"] for f in deleted_truth} & pr) if pr is not None else None}


def run():
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as td:  # each image is closed again when _check ends: Windows deletes no open file
        return [_check(r, td) for r in labfactory.list_recipes()]
