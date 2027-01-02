"""Compare independent lab snapshots, raw MFT and data bytes, TSK listings and DFC scoring."""
import hashlib
import struct

from dfc import accuracy, carve, disk, labfactory


def _record(raw, offset, number):
    # This small lab's MFT is contiguous. Cross-check this calculation against TSK's $MFT stream.
    sector, sectors = struct.unpack_from("<HB", raw, offset + 11)
    cluster = sector * sectors
    mft = struct.unpack_from("<Q", raw, offset + 48)[0]
    code = struct.unpack_from("<b", raw, offset + 64)[0]
    length = code * cluster if code > 0 else 1 << -code
    start = offset + cluster * mft + number * length
    return raw[start:start + length]


def test_budget_record_reuse_preserves_pdf_bytes(tmp_path):
    recipe = labfactory.load_recipe("lab-ntfs-basic")
    assert recipe["ops"][-2] == {"op": "delete", "path": "BUDGET.PDF"}
    assert recipe["ops"][-1]["path"] == "REPORT.TXT"
    snapshots = []
    for after in (False, True):
        originals = {}
        ops = recipe["ops"] if after else recipe["ops"][:-1]
        path, m = labfactory._build(dict(recipe, ops=ops), tmp_path / str(int(after)), originals)
        files = {f["name"]: f for f in m["files"]}
        budget = files["BUDGET.PDF"]
        assert budget["deleted"] and budget["expected"] == ("metadata_reused" if after else "recoverable")
        inode, pos = budget["inode"], budget["image_offset"]
        pdf = originals[budget["sha256"]]
        snapshots.append((inode, pos, pdf))
        raw = path.read_bytes()
        assert raw[pos:pos + len(pdf)] == pdf and hashlib.sha256(pdf).hexdigest() == budget["sha256"]
        offset = m["partition_lba"] * m["sector_size"]
        record = _record(raw, offset, inode)
        assert record[:4] == b"FILE"
        assert bool(struct.unpack_from("<H", record, 22)[0] & 1) == after
        owner = files["REPORT.TXT"] if after else budget
        assert owner["inode"] == inode and owner["name"].encode("utf-16le") in record
        img = disk.FileImg(str(path))
        try:
            fs = disk.pytsk3.FS_Info(img, offset=offset)
            assert fs.open_meta(inode=0).read_random(inode * len(record), len(record)) == record
            handle = fs.open_meta(inode=inode)
            assert handle.read_random(0, handle.info.meta.size) == originals[owner["sha256"]]
            if after:
                assert owner["image_offset"] != pos and not owner["deleted"]
            listed = [(r["name"], r["deleted"]) for r in disk.list_files(img, offset) if r["inode"] == inode]
            assert listed == [(owner["name"], not after)]
            result = accuracy._score(img, [{"offset": offset}], m, originals)
            assert result["missing_entries"] == (["/BUDGET.PDF"] if after else [])
            rows = [r for r in result["metadata_entries"] if r["inode"] == inode]
            assert [(r["expected_path"], r["grade"], r["content"]) for r in rows] == (
                [] if after else [("/BUDGET.PDF", "A", "exact")])
            assert any(h["offset"] == pos and h["size"] == len(pdf) and h["sha256"] == budget["sha256"]
                       for h in carve.carve(img.read, img.get_size()))
        finally:
            img.close()
        assert hashlib.sha256(path.read_bytes()).hexdigest() == m["image_sha256"]
    assert snapshots[0] == snapshots[1]
