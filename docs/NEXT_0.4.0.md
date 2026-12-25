# v0.4.0: 남은 일

> **끝난 문서입니다(2026-12-25, v0.5.0).** 라이선스는 Apache-2.0으로 정했고, 우분투 24.04의 전체 시험도 통과했습니다. 앞으로 할 일은 [로드맵](ROADMAP.md)에 있습니다. Windows ZIP을 만들어 올리는 순서(1절)는 지금도 그대로 씁니다.

2026-12-25에 Linux 전체 시험을 통과해 `main`에 합치고 태그 `v0.4.0`으로 발행했습니다. Linux 파일을 먼저 올렸고, 같은 날 Windows ZIP과 엔진 소스 묶음을 [같은 릴리스](https://github.com/hacknyang-back/Data-Recovery-and-Digital-Forensics-Center-DFC/releases/tag/v0.4.0)에 더했습니다. 시험 결과는 [TEST_REPORT](TEST_REPORT.md)와 [windows/VERIFICATION.md](windows/VERIFICATION.md)에, 무엇을 어떻게 합쳤는지는 [대조표](MERGE_0.4.0.md)에 있습니다.

## 1. Windows ZIP 더하기 (2026-12-25에 끝남)

다음 판에서도 같은 순서로 합니다.

1. 그 판의 태그(이번에는 `v0.4.0`)를 체크아웃한 Windows PC에서 만듭니다. ZIP, `SHA256SUMS.txt`, **엔진 소스 묶음**이 `dist-windows\`에 생깁니다.

   ```powershell
   powershell -ExecutionPolicy Bypass -File scripts\windows\build.ps1 -Sources
   ```
2. 한글과 공백이 있는 새 폴더에 풀어 켜 보고, 실습 이미지 하나를 끝까지 분석합니다.
3. ZIP과 엔진 소스 묶음을 **반드시 같은 릴리스에 함께** 올립니다. GPL 엔진(ntfs-3g, mtools, e2fsprogs, ddrescue 등)을 직접 빌드해 넣었기 때문입니다.
4. 공개된 파일을 다시 받아 체크섬을 확인합니다. 그런 다음 릴리스 글과 저장소의 문서를 지금 상태에 맞게 고칩니다.

`v0.4.0` 태그의 `build.ps1 -Sources`에는 엔진 소스를 찾다가 멈추는 결함이 있습니다. `main`에서 고쳤습니다([개발 기록](DEVLOG.md)).

## 2. 정해야 하는 것

| 정할 것 | 지금 | 정하지 않으면 |
| --- | --- | --- |
| DFC 자체의 라이선스 | v0.5.0에서 [Apache-2.0](../LICENSE)으로 정함 | – |
| 코드 서명 | 서명 없음 | 내려받은 사람에게 게시자를 확인할 수 없다는 경고가 뜸 |

Windows ZIP에는 Volatility 3를 넣지 않습니다. 쓰는 사람이 라이선스를 읽고 `dfc.cmd volatility`로 따로 받습니다. 이름은 ‘DFC 루페 0.4.0 (Windows)’입니다.

## 3. Linux에서 다시 시험하는 방법

태그까지 받아야 v0.3.1과 v0.3.2의 실제 코드로 만든 자료를 여는 시험이 돕니다. 표본, 엔진, 브라우저가 없으면 건너뛰는 시험이 늘어납니다. 까닭은 `-rs`를 붙이면 보입니다.

```bash
git fetch origin --tags
./scripts/install.sh
./scripts/test.sh
cd backend && sudo ../.venv/bin/python -m pytest -q tests/test_linux.py
```

마지막 줄은 이미지 파일로 루프 장치를 만들며, 실제 디스크에는 접근하지 않습니다. btrfs 시험에는 `btrfs-progs`가 필요합니다.

## 4. 그 뒤에 남는 것

Ubuntu 24.04에서 합친 코드의 전체 시험, 실제 디스크와 USB, 실제 LVM·LUKS·RAID, 깨끗한 Windows 10과 11, 10 GB 이상의 실제 자료입니다. [로드맵](ROADMAP.md)과 [Windows판 로드맵](windows/ROADMAP.md)에 있습니다. Windows에서 실제 장치 기능을 켜는 일은 쓰기 방지 장치와 지워도 되는 디스크로 원본 보호를 확인한 다음입니다.
