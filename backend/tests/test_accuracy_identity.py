"""Ground truth must follow the directory entry, not a matching name, inode or digest alone."""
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
