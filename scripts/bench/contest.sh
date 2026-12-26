#!/bin/sh
# 3파전 전체: 이미지를 하나씩 만들고, 재고, 지운다. 결과는 $OUT에 JSON으로.
#   PY=파이썬 DATA=큰_자료를_둘_곳 OUT=결과_폴더 DFC_SCAN_LIB=Rust_모듈 sh scripts/bench/contest.sh
# C 드라이브 여유가 15 GiB에 이미지와 결과물(이미지의 약 5%)을 더한 것보다 적으면 그 이미지는 건너뛰고 그렇게 말한다.
set -e
here=$(cd "$(dirname "$0")" && pwd)
export PYTHONUTF8=1
mkdir -p "$DATA" "$OUT"
for one in "1 random 5" "1 empty 5" "8 random 3" "8 empty 3"; do
  set -- $one
  img=$DATA/$2$1.img
  free=$(df -Pk "$DATA" | awk 'NR==2 {print int($4 / 1048576)}')
  if [ "$free" -lt $((15 + $1 + 1)) ]; then echo "건너뜀: $img (여유 ${free} GiB)"; continue; fi
  "$PY" "$here/corpus.py" "$1" "$2" "$img"
  "$PY" "$here/contest.py" big "$img" --times "$3" --json "$OUT/contest-$2$1.json"
  "$PY" -c "import hashlib,json,sys; p=sys.argv[1]; print('이미지의 해시가 그대로:', hashlib.file_digest(open(p,'rb'),'sha256').hexdigest()==json.load(open(p+'.truth.json',encoding='utf-8'))['sha256'])" "$img"
  rm -f "$img"
done
