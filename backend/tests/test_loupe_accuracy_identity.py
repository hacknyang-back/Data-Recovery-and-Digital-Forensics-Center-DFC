"""DFC Loupe Windows 2dc7741 기준 채점 일관성 회귀시험.

DFC 개발용 backend/tests/에 복사한 뒤 격리된 시험 환경에서 실행한다.
    python -m pytest -q tests/test_loupe_accuracy_identity.py
기준판에서 다섯 시험 중 세 시험이 실패한다. 원본 이미지는 직접 생성한다.
실제 Fat16Image와 accuracy._check를 사용한다. 아래 반환값 대역으로
TSK, 카빙, 도구 탐지와 실습 이미지 공급을 분리한 채점기 단위 시험이다.
실제 NTFS/TSK 복구나 물리 장치에 접근하는 통합 시험은 별도로 수행한다.
"""
import hashlib
import tempfile
import unittest
from contextlib import ExitStack
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from dfc import accuracy
from dfc.labfactory.fat16 import Fat16Image, PART_LBA, SECTOR


def score(grades, *, reverse_truth=False, reverse_observed=False, twins=False):
    stamp = 1735689600
    lab = Fat16Image(size_mb=6)
    source = [b"A" * 1024, (b"A" if twins else b"B") * 1024]
    folders = ("ONE", "TWO")
    for folder, payload in zip(folders, source):
        lab.mkdir(folder, stamp)
        lab.add(folder + "/COPY.BIN", payload, stamp)
    for folder in folders:
        lab.delete(folder + "/COPY.BIN")
    # 1번 파일의 공간만 다시 쓴다. TWO는 원래 바이트가 모두 남는다.
    if not twins:
        lab.add("NEW.BIN", b"Z" * 1024, stamp + 60)
    blob = lab.build()
    manifest = lab.manifest()
    manifest["image_sha256"] = hashlib.sha256(blob).hexdigest()
    deleted = [item for item in manifest["files"] if item["deleted"]]
    expected = ["recoverable" if twins else "overwritten", "recoverable"]
    if [item["expected"] for item in deleted] != expected:
        raise AssertionError("FAT16 fixture did not produce the required allocation")
    if reverse_truth:
        manifest["files"].reverse()
    samples, observed = {}, []
    for index, item in enumerate(deleted):
        inode = 101 + index  # 추출 엔진이 돌려주는 합성 식별자
        offset = item["image_offset"]
        samples[inode] = blob[offset:offset + item["size"]]
        observed.append(dict(path="/" + folders[index] + "/_OPY.BIN", name="_OPY.BIN",
                             inode=inode, size=item["size"], grade=grades[index]))
    if reverse_observed:
        observed.reverse()
    with tempfile.TemporaryDirectory() as temp, ExitStack() as stack:
        image_path = Path(temp) / "fixture.img"
        image_path.write_bytes(blob)

        def build(_recipe, _out_dir, originals):
            for payload in source:
                originals[hashlib.sha256(payload).hexdigest()] = payload
            return image_path, manifest

        def sample(_image, _offset, inode):
            return samples[inode]

        image = SimpleNamespace(read=lambda start, size: blob[start:start + size], get_size=lambda: len(blob))
        fs = {"filesystems": [{"offset": PART_LBA * SECTOR, "fs": "FAT16"}]}
        stack.enter_context(patch.object(accuracy.labfactory, "_build", side_effect=build))
        stack.enter_context(patch.object(accuracy.disk, "open_image", return_value=image))
        stack.enter_context(patch.object(accuracy.disk, "filesystems", return_value=fs))
        stack.enter_context(patch.object(accuracy.disk, "deleted_with_recoverability", return_value=observed))
        stack.enter_context(patch.object(accuracy.disk, "sample_bytes", side_effect=sample))
        stack.enter_context(patch.object(accuracy.disk, "validate_bytes", return_value={"ok": None}))
        stack.enter_context(patch.object(accuracy.carve, "carve", return_value=[]))
        stack.enter_context(patch.object(accuracy.engines, "detect", return_value={"available": False}))
        return accuracy._check({"id": "two-folders"}, temp)


class LoupeAccuracyIdentity(unittest.TestCase):
    def test_correct_grades_are_not_penalized(self):
        report = score(("C", "A"))
        rows = report["metadata_entries"]
        self.assertEqual([(r["expected_path"], r["content"]) for r in rows],
                         [("/ONE/COPY.BIN", "unrecoverable"), ("/TWO/COPY.BIN", "exact")])
        self.assertEqual((report["grade_agreement"], report["grade_errors"]), ("2/2", 0))

    def test_wrong_grade_cannot_get_full_credit(self):
        report = score(("C", "C"))
        self.assertEqual((report["grade_agreement"], report["grade_errors"]), ("1/2", 1))

    def test_observation_order_is_irrelevant(self):
        ordinary = score(("C", "A"))
        reverse = score(("C", "A"), reverse_observed=True)
        self.assertEqual(ordinary["grade_agreement"], reverse["grade_agreement"])
        self.assertEqual(sorted(x["expected_path"] for x in reverse["metadata_entries"]),
                         ["/ONE/COPY.BIN", "/TWO/COPY.BIN"])

    def test_manifest_order_is_irrelevant(self):
        ordinary = score(("C", "C"))
        reverse = score(("C", "C"), reverse_truth=True)
        self.assertEqual(ordinary["grade_agreement"], reverse["grade_agreement"])

    def test_equal_bytes_still_have_two_entries(self):
        report = score(("A", "A"), twins=True)
        self.assertEqual(report["deleted"], 2)
        self.assertEqual(len(report["metadata_entries"]), 2)
        self.assertEqual(sum(r["content"] == "exact" for r in report["metadata_entries"]), 2)
        self.assertEqual(report["grade_agreement"], "2/2")
        self.assertFalse(report["missing_entries"])


if __name__ == "__main__":
    unittest.main()
