# v0.4.0: 집에서 할 일

합친 코드는 `integration/0.4.0` 브랜치에 있습니다. **main 병합, 태그, 릴리스는 아직 하지 않았습니다.** Windows 11에서 확인한 결과는 [windows/VERIFICATION.md](windows/VERIFICATION.md)에, 무엇을 어떻게 합쳤는지는 [대조표](MERGE_0.4.0.md)에 있습니다.

## 1. Linux 전체 시험

합친 코드는 Linux에서 한 번도 돌지 않았습니다. 이것이 먼저입니다. Ubuntu 24.04, 엔진은 [설치 가이드](ADMIN_INSTALL.md)의 시스템 패키지 기준입니다.

```bash
git fetch origin --tags
git checkout integration/0.4.0
./scripts/install.sh
./scripts/test.sh
```

태그까지 받아야 v0.3.1과 v0.3.2의 실제 코드로 만든 자료를 여는 시험이 돕니다.

이어서 루프 장치 시험을 root로 돌립니다. 이미지 파일로 루프 장치를 만들며, 실제 디스크에는 접근하지 않습니다.

```bash
cd backend && sudo ../.venv/bin/python -m pytest -q tests/test_linux.py
```

| 검사 | 기대값 | 근거 |
| --- | --- | --- |
| pytest | **실패 0.** 공개 표본과 Playwright까지 있으면 통과 345, 건너뜀 89 안팎 | 합치기 전 Windows 브랜치가 Linux에서 334 통과, 73 건너뜀. 그 뒤에 더한 시험 27개 가운데 11개는 Linux에서도 돌고 16개는 Windows 전용 |
| 타입 검사(`tsc`), 정확도(`dfc accuracy`) | 통과. 정확도 표는 [TEST_REPORT](TEST_REPORT.md)와 같음 | |
| root로 `test_linux.py` | 74 통과 | 합치기 전과 같은 파일 |

통과한 수가 적으면 `-rs`를 붙여 건너뛴 까닭을 봅니다. 표본, 엔진, 브라우저가 없으면 건너뛰는 시험이 늘어납니다. 실패가 있으면 병합하지 않습니다.

**특히 볼 것.** 이번에 바뀐 `imaging.py`의 `forget_closed`와 `_answers`는 Windows에서만 새 길로 갑니다. `_save_map`은 이제 두 운영체제 모두 옛 기록 위에 바로 쓰지 않습니다. Linux에서 `test_a_source_that_is_gone_goes_on_answering_from_memory`와 `test_an_output_disk_that_loses_data_later`(둘 다 root)가 통과하면 예전 길이 그대로라는 뜻입니다.

## 2. 병합과 발행

1. 시험 결과를 [TEST_REPORT](TEST_REPORT.md)의 맨 위에 적고, ‘Linux에서는 아직 시험하지 않았습니다’라는 문장을 지웁니다(CHANGELOG, README, PROJECT_STATUS, 이 문서, 대조표의 **L** 설명). CHANGELOG의 `0.4.0 — 배포 전 후보`를 날짜로 바꿉니다.
2. PR을 **merge commit**으로 합칩니다. squash나 rebase를 쓰면 어느 수정이 어느 판에서 왔는지 사라집니다.
3. 합친 main에서 태그를 만듭니다. 태그의 내용이 시험한 커밋과 같은지 `git diff <시험한 커밋> v0.4.0 --stat`으로 봅니다. 문서만 다르면 됩니다.
4. 파일을 만듭니다.
   - Linux: v0.3.2와 같은 방법으로 `dfc-loupe-v0.4.0.tar.gz`와 체크섬
   - Windows: 태그를 체크아웃한 Windows PC에서 `powershell -ExecutionPolicy Bypass -File scripts\windows\build.ps1 -Sources`. ZIP, `SHA256SUMS.txt`, **엔진 소스 묶음**이 `dist-windows\`에 생깁니다.
5. 릴리스에 함께 올립니다. Windows ZIP을 올리면 엔진 소스 묶음도 **반드시 같은 곳에** 올립니다. GPL 엔진(ntfs-3g, mtools, e2fsprogs, ddrescue 등)을 직접 빌드해 넣었기 때문입니다.
6. 공개된 파일을 다시 받아 체크섬을 확인하고, 빈 폴더에서 켜 봅니다.

## 3. 정해야 하는 것

ZIP을 공개하기 전에 소유자가 정해야 합니다. 정하지 못하면 Linux판만 발행하고 Windows판은 소스로 두는 방법도 있습니다.

| 정할 것 | 지금 | 정하지 않으면 |
| --- | --- | --- |
| DFC 자체의 라이선스 | 저장소에 LICENSE가 없음 | 받은 사람이 고치거나 나눠도 되는지 알 수 없음 |
| Volatility Software License | ZIP에 Volatility 3가 들어 있음 | 공개 배포 조건을 사람이 읽고 확인해야 함 |
| 코드 서명 | 서명 없음 | 내려받은 사람에게 게시자를 확인할 수 없다는 경고가 뜸 |
| Windows판의 이름 | ‘Windows dev build 3’ | 정식 배포로 부르려면 `config.EDITION`과 화면의 표시를 바꿔야 함 |

## 4. 그 뒤에 남는 것

실제 디스크와 USB, 실제 LVM·LUKS·RAID, 깨끗한 Windows 10과 11, 10 GB 이상의 실제 자료입니다. [로드맵](ROADMAP.md)과 [Windows판 로드맵](windows/ROADMAP.md)에 있습니다. Windows에서 실제 장치 기능을 켜는 일은 쓰기 방지 장치와 지워도 되는 디스크로 원본 보호를 확인한 다음입니다.
