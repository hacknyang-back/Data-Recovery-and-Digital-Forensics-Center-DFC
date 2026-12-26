"""따로 만든 도구(TestDisk, PhotoRec)와 견준다. 우리 정답 목록과 찾는 법이 같은 착각을 하고 있지 않은지 보려는 것이다.

    python scripts/bench/others.py data/bench/big/random1.img 40 결과.json

큰 이미지는 진짜 도구(mke2fs, mkntfs, mtools)로 만든 파일시스템을 담고 있어 둘 다로, 작은 이미지 N개는 PhotoRec으로 맞춰 본다.
두 도구는 준 이미지 파일만 연다. 이미지를 열지 못하면 그대로 끝나고, PC의 디스크를 찾지 않는다(7.2의 testdisk.c, phmain.c).
"""
import hashlib
import json
import sys
import tempfile
from pathlib import Path

import corpus  # sys.path에 backend를 넣는다
from dfc import carve
from dfc.engines import adapters

TYPES = ["jpg", "png", "gif", "pdf", "zip"]


def photorec(img, td):
    adapters.photorec_carve(img, td, TYPES)
    return {hashlib.sha256(p.read_bytes()).hexdigest() for p in Path(td).rglob("*") if p.is_file() and p.parent.name.startswith("recup")}


def ours(img):
    src = carve.source(img)
    try:
        return {h["sha256"] for h in carve.carve(src, src.size, types=TYPES)}, carve.scan_partitions(src, src.size, limits=[])
    finally:
        src.close()


def files(img, truth, root):
    want = {f["sha256"] for f in truth["files"]}
    with tempfile.TemporaryDirectory(dir=root) as td:
        a, b = ours(img)[0], photorec(img, td)
    return {"truth": len(want), "dfc": len(want & a), "photorec": len(want & b), "both": len(want & a & b), "photorec_only": sorted(want & b - a),
            "dfc_extra": len(a - want), "photorec_extra": len(b - want)}


def main():
    big, n, out = Path(sys.argv[1]).resolve(), int(sys.argv[2]), Path(sys.argv[3])
    truth = json.loads(Path(f"{big}.truth.json").read_text(encoding="utf-8"))
    td = {(p["start_lba"], p["sectors"]) for p in adapters.testdisk_analyze(big)[0]}
    mine = {(p["start_lba"], p["sectors"]) for p in ours(big)[1]}
    want = {(p["start_lba"], p["sectors"]): p for p in truth["partitions"]}
    res = {"partitions": {"truth": len(want), "dfc": len(mine & set(want)), "testdisk": len(td & set(want)), "testdisk_all": sorted(td), "testdisk_not_in_dfc": sorted(td - mine),
                          "dfc_not_in_truth": sorted(mine - set(want)), "testdisk_missed": [p for k, p in want.items() if k not in td]},
           "big_files": files(big, truth, big.parent)}
    small = []
    with tempfile.TemporaryDirectory(dir=big.parent) as place:
        seed = 0
        while len(small) < n:
            img, truth = corpus.small(seed)
            if truth["files"] and not truth["bad"]:
                p = Path(place) / f"{seed}.img"
                p.write_bytes(img)
                small.append({"seed": seed, **files(p, truth, place)})
                p.unlink()
            seed += 1
    res["small_files"] = {k: sum(s[k] for s in small) for k in ("truth", "dfc", "photorec", "both", "dfc_extra", "photorec_extra")} | {
        "images": n, "photorec_only": [[s["seed"], *s["photorec_only"]] for s in small if s["photorec_only"]]}
    out.write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8", newline="\n")
    print(json.dumps(res, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
