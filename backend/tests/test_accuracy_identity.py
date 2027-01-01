"""Ground truth must follow the directory entry, not a matching name, inode or digest alone."""
import hashlib
import struct

import pytest

from dfc import accuracy, disk, engines, labfactory


def copies():
    return {"id": "copies", "fs": "fat16", "seed": 42, "size_mb": 16, "ops": [
        {"op": "mkdir", "path": "ONE"}, {"op": "mkdir", "path": "TWO"},
        {"op": "add", "path": "ONE/COPY.BIN", "content": "A" * 4096},
        {"op": "add", "path": "TWO/COPY.BIN", "content": "B" * 4096},
        {"op": "delete", "path": "ONE/COPY.BIN"},
        {"op": "delete", "path": "TWO/COPY.BIN"},
        {"op": "add", "path": "NEW.BIN", "content": "X" * 4096},
    ]}


@pytest.fixture
def metadata_only(monkeypatch):
    # No external carver needed to exercise pytsk3 on the actual filesystem.
    detect = engines.detect
    monkeypatch.setattr(engines, "detect", lambda k: {"available": False} if k == "photorec" else detect(k))


@pytest.mark.parametrize("reverse", [False, True], ids=["original", "reversed"])
@pytest.mark.parametrize("force_c,agreement", [(False, "2/2"), (True, "1/2")], ids=["real_CA", "wrong_CC"])
def test_grades_follow_the_exact_pair(tmp_path, metadata_only, monkeypatch, reverse, force_c, agreement):
    build, deleted = labfactory._build, disk.deleted_with_recoverability

    def ordered(*args):
        image, manifest = build(*args)
        if reverse:
            manifest["files"].reverse()
        return image, manifest

    def scored(*args):
        rows = deleted(*args)
        assert {r["path"]: r["grade"] for r in rows} == {"/ONE/_OPY.BIN": "C", "/TWO/_OPY.BIN": "A"}
        if force_c:
            return [dict(r, grade="C") for r in rows]
        return rows

    monkeypatch.setattr(labfactory, "_build", ordered)
    monkeypatch.setattr(disk, "deleted_with_recoverability", scored)
    result = accuracy._check(copies(), tmp_path)
    assert {d["expected_path"]: d["content"] for d in result["metadata_entries"]} == {
        "/ONE/COPY.BIN": "unrecoverable", "/TWO/COPY.BIN": "exact"}
    assert result["grade_agreement"] == agreement
    assert result["grade_errors"] == int(force_c)


def test_identical_contents_count_twice_by_file_once_by_digest(tmp_path, metadata_only):
    recipe = copies()
    recipe["ops"].pop()
    recipe["ops"][3]["content"] = recipe["ops"][2]["content"]
    result = accuracy._check(recipe, tmp_path)
    assert result["grade_agreement"] == "2/2"
    assert result["recoverable_truth_files"] == result["meta_recovered_exact_files"] == 2
    assert result["recoverable_truth_hashes"] == result["meta_recovered_exact_hashes"] == 1
    assert result["recoverable_truth"] == result["meta_recovered_exact"] == 1
    assert not result["missing_identities"] and not result["unpaired_entries"]


def test_same_name_recreated_uses_distinct_deleted_slots(tmp_path, metadata_only):
    ops = []
    for content in ("A", "B"):
        ops.extend([{"op": "add", "path": "COPY.BIN", "content": content * 4096},
                    {"op": "delete", "path": "COPY.BIN"}])
    result = accuracy._check(dict(copies(), ops=ops), tmp_path)
    rows = result["metadata_entries"]
    assert len({r["inode"] for r in rows}) == 2
    assert {r["expected_path"] for r in rows} == {"/COPY.BIN"}
    # Both slots are deleted. The replaced bytes have no live owner, so the factory calls them damaged.
    assert {r["expected"]: r["content"] for r in rows} == {"damaged": "unrecoverable", "recoverable": "exact"}
    assert result["grade_errors"] == 1  # no accepted grade for damaged in the common rules
    assert result["meta_recovered_exact_files"] == 1


def test_two_partitions_same_path_and_inode(tmp_path):
    originals, files = {}, []
    src = tmp_path / "two.img"
    with src.open("xb") as stream:
        for i in range(2):
            ops = [{"op": "add", "path": "COPY.BIN", "content": "AB"[i] * 4096},
                   {"op": "delete", "path": "COPY.BIN"}]
            if not i:
                ops.append({"op": "add", "path": "NEW.BIN", "content": "X" * 4096})
            part, m = labfactory._build(dict(copies(), id=f"part{i}", ops=ops), tmp_path, originals)
            start = m["partition_lba"] * m["sector_size"]
            files.append(dict(m["files"][0], partition_offset=stream.tell() + start))
            stream.write(part.read_bytes())
        stream.seek(446 + 16)
        stream.write(struct.pack("<B3sB3sII", 0, b"", 14, b"", files[1]["partition_offset"] // 512,
                                 (part.stat().st_size - start) // 512))
    assert files[0]["inode"] == files[1]["inode"]
    img = disk.open_image(src)
    fss = [fs for fs in disk.filesystems(img)["filesystems"] if fs["fs"]]
    assert [fs["offset"] for fs in fss] == [f["partition_offset"] for f in files]
    for order in (files, files[::-1]):
        result = accuracy._score(img, fss, {"format": "FAT16", "files": order}, originals)
        assert result["grade_agreement"] == "2/2"
        assert [r["content"] for r in result["metadata_entries"]] == ["unrecoverable", "exact"]
        assert result["meta_recovered_exact_files"] == 1


def score_rows(monkeypatch, truth, rows):
    # Controlled outputs let us present correct bytes at the wrong identity.
    originals, files, observed, data = {}, [], [], {}
    for inode, path, content, expected in truth:
        digest = hashlib.sha256(content).hexdigest()
        originals[digest] = content
        files.append(dict(inode=inode, path=path, name=path.split("/")[-1], sha256=digest, expected=expected,
                          size=len(content), deleted=True))
    for inode, path, content, grade in rows:
        observed.append(dict(inode=inode, path=path, name=path.split("/")[-1], grade=grade, size=len(content)))
        data[inode] = content
    monkeypatch.setattr(disk, "deleted_with_recoverability", lambda img, off: observed)
    monkeypatch.setattr(disk, "sample_bytes", lambda img, off, inode: data[inode])
    return accuracy._score(None, [{"offset": 0}], {"format": "FAT16", "files": files}, originals)


@pytest.mark.parametrize("inode,path", [(9, "/ONE/_OPY.BIN"), (3, "/TWO/_OPY.BIN"), (3, "/ONE/XOPY.BIN"),
                                       (3, "/ONE/RENAMED.BIN")])
def test_unpaired_output_cannot_earn_credit_by_hash(monkeypatch, inode, path):
    result = score_rows(monkeypatch, [(3, "/ONE/COPY.BIN", b"abc", "recoverable")], [(inode, path, b"abc", "A")])
    assert result["grade_agreement"] == "0/0"
    assert result["missing_entries"] == ["/ONE/COPY.BIN"]
    assert result["meta_recovered_exact_files"] == result["meta_recovered_exact_hashes"] == 0
    assert result["meta_recovered_exact"] == 0 and result["unpaired_outputs"] == 1


def test_swapped_bytes_are_not_two_exact_recoveries(monkeypatch):
    result = score_rows(monkeypatch, [(3, "/A.BIN", b"abc", "recoverable"), (4, "/B.BIN", b"def", "recoverable")],
                        [(4, "/B.BIN", b"abc", "A"), (3, "/A.BIN", b"def", "A")])
    assert result["grade_agreement"] == "2/2"
    assert result["recoverable_truth_files"] == result["recoverable_truth_hashes"] == 2
    assert result["meta_recovered_exact_files"] == result["meta_recovered_exact_hashes"] == 0
    assert all(r["content"] != "exact" for r in result["metadata_entries"])


def test_one_of_two_identical_targets_is_missing(monkeypatch):
    truth = [(3, "/ONE/COPY.BIN", b"abc", "recoverable"), (4, "/TWO/COPY.BIN", b"abc", "recoverable")]
    result = score_rows(monkeypatch, truth, [(3, "/ONE/_OPY.BIN", b"abc", "A"), (9, "/OTHER.BIN", b"abc", "A")])
    assert result["recoverable_truth_files"] == 2 and result["meta_recovered_exact_files"] == 1
    assert result["recoverable_truth_hashes"] == result["meta_recovered_exact_hashes"] == 1
    assert result["grade_agreement"] == "1/1" and result["unpaired_outputs"] == 1
    assert result["missing_entries"] == ["/TWO/COPY.BIN"]


def test_ambiguous_or_reused_identity_does_not_resolve_by_hash_or_grade(monkeypatch):
    truth = [(None, "/COPY.BIN", b"abc", "recoverable"), (None, "/XOPY.BIN", b"def", "overwritten")]
    for order in (truth, truth[::-1], [(3, "/COPY.BIN", b"abc", "metadata_reused")]):
        result = score_rows(monkeypatch, order, [(3, "/_OPY.BIN", b"abc", "A")])
        assert result["grade_agreement"] == "0/0" and result["unpaired_outputs"] == 1
        assert len(result["missing_entries"]) == len(order)


def test_conflicting_duplicate_rows_cannot_decide_the_grade_by_order(monkeypatch):
    rows = [(3, "/_OPY.BIN", b"abc", grade) for grade in ("A", "C")]
    for order in (rows, rows[::-1]):
        result = score_rows(monkeypatch, [(3, "/COPY.BIN", b"abc", "recoverable")], order)
        assert result["grade_agreement"] == "0/0" and result["unpaired_outputs"] == 2
        assert result["missing_entries"] == ["/COPY.BIN"] and not result["meta_recovered_exact_files"]


def test_deleted_alias_is_specific_to_the_short_fat_name():
    truth = {"name": "tax return 2024.pdf", "path": "/tax return 2024.pdf", "inode": 7}

    def matches(name, fs="FAT32"):
        return accuracy._same_entry({"inode": 7, "name": name, "path": "/" + name}, truth, fs)

    assert matches("tax return 2024.pdf")
    assert not matches("_ax return 2024.pdf")
    assert not matches("_AXRET~1.PDF")
    truth["short_name"] = "TAXRET~1.PDF"
    assert matches("_AXRET~1.PDF")
    assert not matches("_AXRET~2.PDF") and not matches("XAXRET~1.PDF")
    for fs in ("NTFS", "EXT4"):
        assert not matches("_AXRET~1.PDF", fs) and not matches("renamed.pdf", fs)


def test_fat32_actual_long_name_and_short_alias(tmp_path, metadata_only):
    result = accuracy._check(labfactory.load_recipe("lab-fat32-lfn"), tmp_path)
    assert result["grade_agreement"] == "2/2" and result["meta_recovered_exact_files"] == 2
    assert {r["expected_path"] for r in result["metadata_entries"]} == {
        "/DCIM/family picnic 2024.jpg", "/tax return 2024.pdf"}
