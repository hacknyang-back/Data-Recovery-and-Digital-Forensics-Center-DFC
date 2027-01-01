"""Engine accuracy against Lab Image Factory manifests: recovery rate, false positives, grade agreement."""
import hashlib
import tempfile
from pathlib import Path

from . import carve, disk, engines, labfactory
from .engines import adapters

GRADE_OK = {"recoverable": {"A"}, "resident": {"A"}, "partially_overwritten": {"B"}, "overwritten": {"C"},
            "fragmented": {"B"}, "carve_only": {"D"}, "lost_fragmented": {"D"}}


def _match(d, truth):
    """Pair a TSK deleted entry with its manifest file: by inode when the manifest has one, else by name
    (FAT replaces the first character of a deleted short name)."""
    for f in truth:
        if f.get("inode") is not None:
            if f["inode"] == d["inode"]:
                return f
        elif f["name"][1:].lower() == d["name"][1:].lower():
            return f
    return None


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


def _pair(entry, remaining):
    """One-to-one, independently of the content hash. Never credit two files for a single output."""
    matches = [f for f in remaining if _match(entry, [f])]
    if len(matches) > 1:
        matches = [f for f in matches if f["path"].rpartition("/")[0] == entry["path"].rpartition("/")[0]]
    if len(matches) != 1:
        return None
    remaining.remove(matches[0])
    return matches[0]


def _check(r, td):
    originals = {}
    path, m = labfactory._build(r, Path(td), originals)
    img = disk.open_image(path)
    fss = [f for f in disk.filesystems(img)["filesystems"] if f["fs"]]
    deleted_truth = [f for f in m["files"] if f["deleted"]]
    exact = {f["sha256"] for f in deleted_truth if f["expected"] in ("recoverable", "resident")}
    meta_hashes, grade_agree, graded = set(), 0, 0
    remaining = deleted_truth.copy()
    observations, unmatched = [], 0
    for fs in fss:
        dl = disk.deleted_with_recoverability(img, fs["offset"])
        for d in dl:
            data = None
            if d["inode"] and d["size"]:
                data = disk.sample_bytes(img, fs["offset"], d["inode"])
                meta_hashes.add(hashlib.sha256(data).hexdigest())
            paired = _pair(d, remaining)
            if paired:
                original = originals[paired["sha256"]]
                check = disk.validate_bytes(d["name"], data)["ok"] if data is not None else None
                state = _classification(data, original, check)
                if data is None and d["grade"] == "D":
                    state = "unrecoverable"
                observations.append({"expected_path": paired["path"], "observed_path": d["path"],
                                     "size_matches": paired["size"] == d["size"], "mtime": d.get("mtime"),
                                     "bytes_read": len(data) if data is not None else None,
                                     "grade": d["grade"], "expected": paired["expected"], "content": state})
            elif data is not None:
                unmatched += 1
            truth = _match(d, deleted_truth)
            if truth:
                graded += 1
                grade_agree += d["grade"] in GRADE_OK.get(truth["expected"], set())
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
        "metadata_entries": observations, "unpaired_outputs": unmatched,
        "missing_entries": [f["path"] for f in remaining], "grade_errors": graded - grade_agree,
        "lab": r["id"], "fs": m["format"], "deleted": len(deleted_truth), "recoverable_truth": len(exact),
        "meta_recovered_exact": len(exact & meta_hashes),
        "meta_false_outputs": len(meta_hashes - all_hashes),
        "carved_exact_deleted": len({f["sha256"] for f in deleted_truth} & carved),
        "carved_total": len(carved), "carved_unmatched": len(carved - all_hashes),
        "photorec_exact_deleted": len({f["sha256"] for f in deleted_truth} & pr) if pr is not None else None,
        "grade_agreement": f"{grade_agree}/{graded}"}


def run():
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as td:  # each image is closed again when _check ends: Windows deletes no open file
        return [_check(r, td) for r in labfactory.list_recipes()]
