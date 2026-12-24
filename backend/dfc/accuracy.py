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


def _check(r, td):
    path, m = labfactory.build(r, td)
    img = disk.open_image(path)
    fss = [f for f in disk.filesystems(img)["filesystems"] if f["fs"]]
    deleted_truth = [f for f in m["files"] if f["deleted"]]
    exact = {f["sha256"] for f in deleted_truth if f["expected"] in ("recoverable", "resident")}
    meta_hashes, grade_agree, graded = set(), 0, 0
    for fs in fss:
        dl = disk.deleted_with_recoverability(img, fs["offset"])
        for d in dl:
            if d["inode"] and d["size"]:
                meta_hashes.add(hashlib.sha256(disk.read_file(img, fs["offset"], d["inode"])).hexdigest())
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
    return {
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
