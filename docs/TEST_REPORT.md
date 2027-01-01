# Test report — v0.7.0, v0.6.0, v0.5.2, v0.5.1, v0.5.0, v0.4.0, v0.3.2, v0.3.1

> Windows에서 돌린 시험의 결과는 [windows/VERIFICATION.md](windows/VERIFICATION.md)에 있습니다. 아래 v0.3.2와 ‘Linux에서 공통 코드 시험’은 **합치기 전** 두 브랜치의 기록입니다.

## v0.7.0 — 2026-12-31 (루페 아카데미)

### Windows 신뢰성 개발판 · 2027-01-01

[Windows 검증 기록](windows/VERIFICATION.md)에 전체 실행 수, 브라우저, 성능 및 제외 이유를 정리했습니다. 공통 A–D 등급과 기존 정답 해시 집합을 그대로 사용했습니다. `dfc accuracy`는 합성 시 생성한 바이트를 시험 중에만 보관하고, 삭제 항목을 한 번씩 대응시켜 별도 검증합니다.

| 합성 자료 | 삭제 정답 | 완전 복구 대상 / 정확 | 메타데이터 출력 중 정답 외 해시 | 등급 일치 / 대조 | DFC 카빙의 삭제 원본 일치 / 전체 | PhotoRec 삭제 원본 일치 |
|---|---:|---:|---:|---:|---:|---:|
| ext4 기본 | 2 | 0 / 0 | 0 | 2 / 2 | 2 / 3 | 2 |
| FAT 불량 섹터 | 0 | 0 / 0 | 0 | 0 / 0 | 0 / 2 | 0 |
| FAT 기본 | 2 | 2 / 2 | 0 | 2 / 2 | 1 / 3 | 1 |
| FAT 조각화 | 3 | 1 / 1 | 2 | 3 / 3 | 1 / 3 | 1 |
| FAT 덮어쓰기 | 3 | 1 / 1 | 2 | 3 / 3 | 0 / 1 | 0 |
| FAT 파티션 | 0 | 0 / 0 | 0 | 0 / 0 | 0 / 2 | 0 |
| FAT32 긴 이름 | 2 | 2 / 2 | 0 | 2 / 2 | 2 / 3 | 2 |
| 내부자 USB | 1 | 1 / 1 | 0 | 1 / 1 | 1 / 2 | 1 |
| Linux 데스크톱 | 0 | 0 / 0 | 0 | 0 / 0 | 0 / 1 | 0 |
| Linux 서버 | 1 | 0 / 0 | 0 | 1 / 1 | 0 / 0 | 0 |
| NTFS 기본 | 3 | 2 / 2 | 0 | 2 / 2 | 2 / 4 | 2 |
| Windows 사용자 | 1 | 1 / 1 | 0 | 1 / 1 | 1 / 4 | 1 |
| 합계 | 18 | 10 / 10 | 4 | 17 / 17 | 10 / 28 | 10 |

- 삭제 정답 18개 중 17개를 목록과 대응시켰습니다. 완전 일치 10개, 일부 일치 2개, 구조만 확인 0개, 이 방식으로 원본 내용 복구 불가 5개입니다. NTFS `/BUDGET.PDF` 1개는 목록에서 누락되어 대조할 수 없습니다. 등급 판정 오류 0건, 대응되지 않은 읽기 출력 0건입니다.
- 일부 일치는 원래 오프셋에 0이 아닌 바이트를 포함하는 512바이트 구간 전체가 일치할 때만 인정합니다. 일치 구간이 없어도 구조 검사에 통과하면 구조만 확인으로 분리합니다. 읽기 길이 부족을 나타내는 `partial_` 파일명은 내용 일치의 증거가 아닙니다. 덮어쓰기 예제에서 1,024바이트씩 저장된 두 파일은 원본의 해당 구간과 일치하지 않았습니다.
- 메타데이터의 정답 외 해시 4개는 조각화와 덮어쓰기에서 각각 2개입니다. 카빙에서 정답과 대응하지 않는 해시는 2개입니다. 카빙은 삭제되지 않은 원본도 찾으므로 전체 28개에서 삭제 일치 수를 뺀 값을 오탐으로 계산하지 않습니다. 방법 간 중복도 있습니다.
- 시간 정보는 합성 FAT의 시각과 PC의 시간대 해석을 구분했습니다. 중복 내용의 두 경로, NTFS 한글과 공백 및 Ω, 오프셋만 다른 두 파티션의 같은 inode를 추가 대조했습니다. 모든 파일시스템과 실제 손상 사례에 이 비율을 일반화할 수 없습니다.

### PR #7 기본 시험 자료 격리 (2027-01-01, 로컬)

`ce6d99f`의 교재와 제품 코드를 유지하고 Ubuntu 22.04.5 일반 계정에서 임시 홈과 합성 자료로 검증했습니다. 아래 이전 기록의 호스트 저널 자동 접근 문제는 이 수정으로 해소했습니다.

- `test_journal_matches_journalctl`은 `--host-journal=FILE`이 없으면 경로를 만들기 전에 건너뜁니다. 기본 실행에서 경로 생성 또는 외부 명령 호출이 일어나면 실패하는 회귀시험을 추가했습니다. 합성 저널 700행의 시각을 마이크로초 단위로 대조하고 모든 메시지를 확인했습니다.
- 공개 표본 경로가 앱의 기존 자료 폴더를 가리킬 수 있어 기본값을 시험용 임시 폴더로 바꾸고 경로를 검증합니다. Linux CI는 준비한 공개 표본 폴더를 `DFC_TEST_DATASETS_DIR`로 지정합니다. 로컬 시험에는 지정하지 않았습니다.
- 별도 검증에서 Python의 파일 열기·폴더 탐색과 `journalctl --file` 인자를 감시했습니다. 저널·경로·교재 관련 13건이 통과했고 호스트 저널 1건을 건너뛰었습니다. 명시적 선택은 임시 합성 저널 23행으로 검증했고 실시간 저널 이름과 와일드카드는 거부됐습니다. 별도 검증은 전체 수에 더하지 않았습니다.
- `./scripts/test.sh` 종료 코드 0. pytest **653 통과, 0 실패, 126 건너뜀**, 의존성 경고 2건. 한·영 브라우저 시험과 TypeScript 검사가 통과했습니다. 합성 표본 12개의 복구 결과는 이전과 모두 같았습니다. 등급 17/17, 메타데이터로 온전히 복구 가능한 파일 10/10이 일치했습니다.
- 이전과 공통으로 Windows 전용 85건, 권한·루프 장치 조건 25건, 외부 표본 관련 15건을 건너뛰었습니다. 나머지 1건은 이전에는 생성 도구가 없던 합성 시험이었고, 이번에는 명시적으로 선택하지 않은 호스트 저널 시험입니다.

### PR #7 로컬 재검증

[초안 PR #7](https://github.com/hacknyang-back/Data-Recovery-and-Digital-Forensics-Center-DFC/pull/7)의 `feature/loupe-academy` 기준 커밋 `ad8d35d`와 이 작업에서 수정한 빌드를 비교했습니다. 아래의 기존 GitHub Actions 기록과 별개입니다.

- Ubuntu 22.04.5, 일반 계정. 시스템 Python 3.10.12는 그대로 두고 DFC 전용 uv로 설치한 Python 3.12.16을 `DFC_PYTHON`으로 지정했습니다. Node.js 26.15.1, npm 11.21.3, Playwright 1.66.1, Chromium 161.0.8219.4를 썼습니다.
- `scripts/install.sh`와 수정 후 `npm run build`가 통과했습니다. `scripts/fetch-tools.sh`로 선택 엔진을 풀었습니다. 첫 전체 시험 중 `test_an_e01_in_many_segments`가 `ewfacquire`를 찾지 못했습니다. 이 시험은 명령을 직접 부르므로 [설치 안내](ADMIN_INSTALL.md)에 따라 시험 프로세스의 경로에만 엔진을 추가했습니다. 임시 공간이 부족해 중단한 실행과 세션이 종료된 실행은 집계에서 제외했습니다.
- 최종 `./scripts/test.sh`는 종료 코드 0입니다. pytest **651 통과, 0 실패, 126 건너뜀**, 의존성 폐기 예정 경고 2건, TypeScript 검사 통과. 건너뛴 126건은 Windows 전용 85건, 관리자 권한 25건, 외부 표본 15건, 시스템에 설치되지 않은 저널 생성 도구 1건입니다.
- **자료 범위 예외**가 있었습니다. 기존 `test_journal_matches_journalctl`이 호스트의 보관된 시스템 저널을 읽어 시각을 대조했습니다. 합성·임시 자료 조건을 벗어난 이 1건을 빼면 위 실행에서 650건이 통과했습니다. 이후 시험 파일의 임시 사본에서 저널 경로와 생성 도구 경로만 바꿔, 새로 만든 23행과 700행 저널로 두 시험을 별도 실행해 모두 통과했습니다. 이 2건은 전체 수에 더하지 않았습니다.
- 복구 정확도 검사에서 합성 표본 12개의 등급은 17/17, 메타데이터로 온전히 복구할 수 있는 파일은 10/10 일치했습니다. 조각화와 덮어쓰기 표본에서 원본 해시와 일치하지 않는 결과도 나왔습니다(메타데이터 복구 4건, 카빙 2건).
- `python -m dfc academy check`가 합성 이미지를 다시 만들어 교재와 대조했습니다. 값 차이 0건입니다. USB 이미지의 1,128,032바이트 위치에서 삭제 표시 `E5`와 크기 6,157바이트를 직접 확인했습니다. TSK와 파일시스템 값을, TShark와 패킷의 방향과 본문 길이를 대조하는 시험도 통과했습니다.
- 진도 0에서 브라우저로 분석 화면 16개를 열었습니다. 별도 합성 사건에서 해시, 삭제 파일 복구, 카빙, 복제, 파티션 검색, 타임라인, 아티팩트, 네트워크 분석을 마친 뒤에도 진도는 0이고 이미지와 PCAP의 SHA-256은 바뀌지 않았습니다.

**브라우저에서 재현한 문제와 회귀시험**

- 첫 예상은 서버에 한 번만 기록되지만 저장 후에도 화면에서 다른 선택이 가능했습니다. 이제 서버가 돌려준 첫 예상을 표시하고 선택을 잠급니다.
- 12단원 B에서 두 번 틀린 뒤 ‘그 자리 보기’를 누르면 접힌 제목만 강조됐습니다. 이제 해당 설명을 펼치고 그 자리로 이동합니다. 문제로 돌아가면 앞서 선택한 답이 남습니다.
- 17단원의 보고서와 자기 설명을 입력하자마자 새로고침하면 자동 저장 전에 글이 사라졌습니다. 페이지를 떠날 때 대기 중인 변경도 전송합니다. 두 창이 서로 다른 칸을 고쳤을 때 두 글이 모두 남고 이전 제출본도 유지됐습니다.
- 16단원의 비교표와 해설, 17단원의 보고서 예시, 18단원의 변형 문제에서 수정과 통신의 순서를 해석할 때 필요한 ‘두 시계가 맞다면’ 조건을 두 언어로 명시했습니다.

[브라우저 회귀시험](../backend/tests/academy_ui.cjs)은 언어마다 새 임시 서버를 사용합니다. 교재에서 얻은 답의 위치와 숫자를 화면에 입력하고 03·08·15단원 진급, 보고서 필수 항목 누락과 재제출, 수료 휘장, 제출본 열람을 확인합니다. 별도로 390×800에서 언어별 37문항 모두 오답을 낸 뒤 해설을 열고 변형 문제를 풀어 수료했습니다. 실제 초보자의 이해도와 소요 시간은 아직 관찰하지 않았습니다.

**화면 길이**

1440×900, Classic, 한국어 어두운 화면과 영어 밝은 화면. 첫 예상을 고르고 기본 문항을 푼 뒤 완료한 단원을 다시 열어 ‘모두 펼치기’를 눌렀습니다. 글꼴과 보고서가 표시된 뒤 `main.scrollHeight / main.clientHeight`로 계산했습니다. 상단 메뉴를 뺀 본문 높이는 848px이고 3.5화면은 2,968px입니다. 선택형 심화 설명과 출처는 기본 상태로 뒀습니다.

| 언어 | 단원 | 수정 전 | 수정 후 |
| --- | --- | ---: | ---: |
| 한국어 | 17 | 3,106px · 3.66화면 | 2,159px · 2.55화면 |
| 한국어 | 18 | 3,885px · 4.58화면 | 2,702px · 3.19화면 |
| 영어 | 04 | 3,006px · 3.54화면 | 2,689px · 3.17화면 |
| 영어 | 08 | 2,999px · 3.54화면 | 2,700px · 3.18화면 |
| 영어 | 17 | 3,210px · 3.79화면 | 2,324px · 2.74화면 |
| 영어 | 18 | 4,030px · 4.75화면 | 2,881px · 3.40화면 |

수정 후 두 언어 36개 화면 모두 목표를 충족했고 본문이 가로로 넘치지 않았습니다. 넓은 화면에서 복습할 때 비교할 자료와 문항을 나란히 놓았습니다. 글자 크기와 보고서 일곱 칸의 높이를 유지했고 너비는 418px에서 앞 여섯 칸 526px, 마지막 칸 1,068px로 늘었습니다. 단계별 학습과 좁은 화면의 읽기 순서는 그대로입니다.

이번에 실행하지 않은 항목은 실제 학생 관찰, 관리자 권한 시험, 물리 디스크와 USB, 공개 표본, 다른 OS와 브라우저, 화면 낭독기입니다.

### 기존 GitHub Actions 및 개발 기록

GitHub Actions가 새로 만드는 PC에서 커밋 `ed0c441`로 돌렸습니다. 그 뒤에는 문서만 바뀌었습니다.

| 검사 | Ubuntu 24.04 | Ubuntu 22.04 | Windows Server 2025 |
| --- | --- | --- | --- |
| 설치, 화면 빌드 | 성공 | 성공 | 성공(엔진을 소스에서 빌드하는 것까지) |
| 전체 시험(타입 검사와 복구 정확도 포함) | pytest **662 통과, 실패 0**, 112 건너뜀 | pytest **662 통과, 실패 0**, 112 건너뜀 | pytest **626 통과, 실패 0**, 43 건너뜀 |
| root가 필요한 시험 | **207 통과, 실패 0**, 2 건너뜀 | **207 통과, 실패 0**, 2 건너뜀 | – |

[Linux 시험](https://github.com/hacknyang-back/Data-Recovery-and-Digital-Forensics-Center-DFC/actions/runs/52906612791), [Windows 시험](https://github.com/hacknyang-back/Data-Recovery-and-Digital-Forensics-Center-DFC/actions/runs/52906612720). 건너뛴 시험의 수와 까닭은 v0.6.0과 같습니다(공개 표본을 받지 않음, 다른 운영체제에서만 되는 것).

**만든 VM에서는 한 개가 실패합니다.** 643 통과, 1 실패, 130 건너뜀. 실패한 `test_an_e01_in_many_segments`는 `ewfacquire`가 필요한데 이 VM에는 없습니다. GitHub의 세 PC에는 있고 거기서는 통과합니다.

**교재의 값**
- 단원에 나오는 숫자와 바이트는 실습 이미지를 다시 만들어 읽은 값과 같습니다. Ubuntu 두 판과 Windows에서 모두 확인합니다.
- 삭제 파일, 데이터 런, inode, 타임라인, 요청과 응답은 The Sleuth Kit과 TShark가 읽은 것과 견줍니다.
- 조사 사건 셋은 도구의 결과만으로 답을 고르는 시험을 통과합니다. 정답 파일을 보지 않습니다.

**과정을 처음부터 끝까지** (화면을 누르는 프로그램이 함. 사람이 배워 본 것이 아님)

| 어떻게 | 결과 |
| --- | --- |
| 한국어, 어두운 화면, 1440×900 | 이병에서 수료까지. 화면 오류 0, 옆으로 넘침 0 |
| 영어, 밝은 화면, 휴대폰 폭 390 | 같음 |
| 한국어, 모든 문제에서 답을 보고 다른 문제로 다시 풀기 | 같음 |
| 진도 0에서 도구 열기 | 화면 26개가 모두 열리고, 분석 8가지(해시, 삭제 파일, 카빙, 복제, 파티션, 타임라인, 아티팩트, 네트워크)가 끝남. 진도는 0 그대로 |
| 창 두 개로 보고서 쓰기 | 두 창의 글이 모두 남음 |

**업데이트.** v0.3.1, v0.3.2, v0.4.0, v0.6.0의 실제 코드로 만든 자료 폴더를 엽니다. 사건, 증거의 해시, 작업 결과가 그대로입니다. v0.6.0에서 얻은 점수도 남고, 과정은 첫 단원부터 시작합니다.

**검토.** 만든 과정을 모르는 검토자(다른 AI)가 `9e216ab`를 한 번 봤습니다. 발행을 막을 것은 없었고 11가지를 적었습니다. 모두 고쳤습니다. 고친 코드는 새 검토자가 다시 보지 않았고, 시험과 브라우저로만 확인했습니다. 11가지 가운데 하나는 시험의 문제였습니다. 해시 작업이 끝나기 전에 기록을 견줘 가끔 실패할 수 있었습니다.

**목표에 못 미친 것.** 한 단원은 1440×900에서 3.5화면 안에 들어가게 하려 했습니다. 17단원(3.7)과 18단원(4.7)은 보고서를 쓰는 칸 때문에 넘습니다. 영어판 04와 08단원도 조금 넘습니다(3.5와 3.7).

**NOT RUN:** 학생이 과정을 하는 것을 관찰하기, Windows ZIP과 그 화면, Windows에 남은 v0.6.0의 ext4 실습 이미지와 함께 쓰기, 실제 디스크와 USB, 실제 LVM·LUKS·RAID, Windows 10, Firefox와 Safari, 화면 낭독기, 10시간이 넘는 시험.

## v0.6.0 — 2026-12-27 (같은 답을 더 빨리)

모두 GitHub Actions가 새로 만드는 PC에서, 발행한 코드와 같은 커밋 `eff194e`에서 돌렸습니다. 그 뒤에는 문서만 바뀌었습니다.

| 검사 | Ubuntu 24.04 | Ubuntu 22.04 | Windows Server 2025 |
| --- | --- | --- | --- |
| 설치, 화면 빌드 | 성공 | 성공 | 성공(엔진을 소스에서 빌드하는 것까지) |
| 전체 시험(타입 검사와 복구 정확도 포함) | pytest **599 통과, 실패 0**, 112 건너뜀 | pytest **599 통과, 실패 0**, 112 건너뜀 | pytest **563 통과, 실패 0**, 43 건너뜀 |
| root가 필요한 시험 | **207 통과, 실패 0**, 2 건너뜀 | **207 통과, 실패 0**, 2 건너뜀 | – |

[Linux 시험](https://github.com/hacknyang-back/Data-Recovery-and-Digital-Forensics-Center-DFC/actions/runs/52026441843), [Windows 시험](https://github.com/hacknyang-back/Data-Recovery-and-Digital-Forensics-Center-DFC/actions/runs/52026441894).

**정답 목록으로 채점.** 이미지를 만들 때 적은 위치, 크기, SHA-256과 견줬습니다. 발행한 코드의 값입니다.

| 자료 | 꺼낸 파일 | 찾은 파티션 |
| --- | --- | --- |
| 무작위로 만든 작은 이미지 3,000개(읽기 오류가 나는 744개 포함) | 26,689개 중 26,687 | 1,264개 중 1,264, 잘못 보고한 것 1 |
| 1 GiB, 무작위로 찬 것 | 283개 중 283 | 7개 중 7 |
| 8 GiB, 무작위로 찬 것 | 1,200개 중 1,200 | 7개 중 7 |

- 이미지의 SHA-256은 모든 측정의 앞뒤가 같았습니다.
- TestDisk 7.2와 PhotoRec 7.2로 같은 이미지를 풀어 봤습니다. 그 도구만 찾은 것은 없었습니다. 자료를 우리가 만들었으므로 어느 도구가 더 좋다는 뜻은 아닙니다.
- **무작위로 깬 이미지**에서 증거의 해시, 확인하지 못한 곳의 기록, 시간과 메모리의 한도, 강제로 끈 작업의 표시를 봅니다([시험 코드](../backend/tests/test_v060.py)).
- 검토에서 나온 결함의 시험은 고치기 전 코드에서 돌려 실패하는 것을 봤습니다.
- Rust 후보는 발행한 코드에 없습니다. 그래서 Rust로 돈 시험도, 갈아타는 시험도 없습니다. 겨룰 때의 채점은 `candidate/rust-scan` 가지의 모듈을 직접 불러서 했습니다.

**개발 PC에서는 전체 시험을 돌리지 않았습니다(NOT RUN).** 아래 시험이 PC의 진짜 디스크 번호를 묻기 때문입니다. 셋 다 위의 Windows Server에서 돌았고 통과했습니다.
- `test_windows.py::test_partition_to_disk_mapping_agrees_between_file_volume_and_drive_letter`
- `test_output_location.py`에서 `winplat.backing_files`를 흉내 없이 부르는 두 시험

**NOT RUN:** 실제 디스크와 USB, 실제 불량 섹터(읽기 오류는 흉내), 하드디스크처럼 느린 매체에서 재기, Windows 10, Windows에서 공개 표본이 필요한 시험 15개, 실제 LVM·LUKS·RAID, Firefox와 Safari, 화면 낭독기, 하루 이상 켜 두기.

## v0.5.2 — 2026-12-27 (남아 있던 약점)

모두 GitHub Actions가 새로 만드는 PC에서, 발행한 코드와 같은 커밋 `144c87c`에서 돌렸습니다. 그 뒤에는 문서만 바뀌었습니다.

| 검사 | Ubuntu 24.04 | Ubuntu 22.04 | Windows Server 2025 |
| --- | --- | --- | --- |
| 설치, 화면 빌드 | 성공 | 성공 | 성공(엔진을 소스에서 빌드하는 것까지) |
| 전체 시험(타입 검사와 복구 정확도 포함) | pytest **538 통과, 실패 0**, 112 건너뜀 | pytest **538 통과, 실패 0**, 112 건너뜀 | pytest **502 통과, 실패 0**, 43 건너뜀 |
| root가 필요한 시험 | **207 통과, 실패 0**, 2 건너뜀 | **207 통과, 실패 0**, 2 건너뜀 | – |
| 두 계정으로 접속 | 켠 계정 200, 다른 계정 403 | 켠 계정 200, 다른 계정 403 | – |

[Linux 시험](https://github.com/hacknyang-back/Data-Recovery-and-Digital-Forensics-Center-DFC/actions/runs/51964491281), [Windows 시험](https://github.com/hacknyang-back/Data-Recovery-and-Digital-Forensics-Center-DFC/actions/runs/51964491269).

- **고치기 전에 먼저 실패하는지 봤습니다.** 새 시험만 v0.5.1의 코드에 붙여 [Linux에서 돌린 기록](https://github.com/hacknyang-back/Data-Recovery-and-Digital-Forensics-Center-DFC/actions/runs/51961065198)에서 일반 시험 34개와 root 시험 12개가 실패합니다. 검토에서 나온 것의 시험은 고치기 전 코드로 Windows에서 돌려 실패하는 것을 보고 고쳤습니다. 하나(`test_a_parser_ends_with_dfc`)는 Linux에서만 나는 문제인데, 고치기 전 Linux에서 돌려 보지는 않았습니다.
- **Windows의 전체 시험도 이제 GitHub에서 돕니다.** 변경을 올릴 때마다 저절로 돕니다([작업 파일](../.github/workflows/windows.yml)). 화면 25개를 여덟 가지 모습으로 여는 시험도 세 곳의 Chromium에서 통과했습니다.
- Windows에서 건너뛴 43개 가운데 15개는 공개 표본을 받지 않아서이고, 나머지는 Linux에서만 도는 시험과 그 PC에 없는 도구가 필요한 시험입니다.

**NOT RUN:** 실제 디스크와 USB(`smartctl`이 진짜 디스크에 묻는 것 포함), 실제 LVM·LUKS·RAID, 커널 5.15, Windows 10, Windows에서 공개 표본이 필요한 시험, 다른 Windows 계정으로 직접 로그인해 포터블 폴더를 열어 보기(폴더의 권한만 확인), Firefox와 Safari, 화면 낭독기.

발행한 뒤: 첨부 6개를 로그인 없이 다시 받아 체크섬과 묶음 안 파일 210개의 해시를 확인했습니다. ZIP을 켜 본 결과는 [windows/VERIFICATION.md](windows/VERIFICATION.md)에 있습니다.

## v0.5.1 — 2026-12-26 (루페의 그림)

Windows 11에서는 커밋 `633567a`(그 뒤에는 문서만 바뀜)에서 `test.ps1`을 한 번 돌려 **463 통과, 43 건너뜀, 실패 0**, 타입 검사와 복구 정확도(등급 17/17) 통과였습니다. 자세한 것은 [windows/VERIFICATION.md](windows/VERIFICATION.md)에 있습니다. 아래는 Linux입니다.

GitHub Actions의 새 우분투 24.04와 22.04, 커밋 `2d1e605`에서 [Linux 시험](https://github.com/hacknyang-back/Data-Recovery-and-Digital-Forensics-Center-DFC/actions/runs/51894641234)을 한 번 돌렸습니다.

| 검사 | 두 판 모두 |
| --- | --- |
| 설치와 화면 빌드 | 성공 |
| 전체 시험, 일반 사용자 | pytest **484 통과, 실패 0**, 107 건너뜀, `all checks passed` |
| root가 필요한 시험 | **187 통과, 실패 0**, 2 건너뜀 |

발행한 코드와 같은 커밋(`844afbf`)에서도 [같은 시험](https://github.com/hacknyang-back/Data-Recovery-and-Digital-Forensics-Center-DFC/actions/runs/51899868629)을 한 번 더 돌려 같은 결과였습니다.

개발 PC에서는 화면을 라이트와 다크, 넓은 폭과 휴대폰 폭, 네 디자인으로 찍어 카드 원본과 비교했고, 32픽셀 아이콘을 눈으로 봤습니다.

**NOT RUN:** Firefox와 Safari, 실제 휴대폰, 실제 디스크. 화면 사진 다시 찍기(마스코트 자리만 바꿈).

## v0.5.0 — 2026-12-25

**실제 물리 디스크로는 시험하지 못했습니다(NOT RUN).** 만든 이미지, 공개 표본, 이미지 파일 위의 루프 장치로만 시험했습니다. Windows 11의 결과는 [windows/VERIFICATION.md](windows/VERIFICATION.md)에 있습니다.

환경: GitHub Actions가 새로 만드는 우분투 24.04(커널 7.0)와 22.04(커널 6.8). 커밋 `835c8e9`. 저장소를 받아 `scripts/install.sh`로 설치하고, 시스템 엔진과 공개 표본 17개, Playwright의 Chromium을 받은 뒤 돌립니다([작업 파일](../.github/workflows/linux.yml)). 저장소에 변경을 올릴 때마다 저절로 다시 돕니다.

| 검사 | Ubuntu 24.04 | Ubuntu 22.04 |
| --- | --- | --- |
| 전체 시험, 일반 사용자(타입 검사와 복구 정확도 포함) | pytest **484 통과, 실패 0**, 107 건너뜀 | pytest **484 통과, 실패 0**, 107 건너뜀 |
| root가 필요한 시험(루프 장치, 증거, 다른 계정) | **187 통과, 실패 0**, 2 건너뜀 | **187 통과, 실패 0**, 2 건너뜀 |
| 공개 표본 17개의 해시, 시험 앞과 뒤 | 같음 | 같음 |
| `run.sh`로 켜고 두 계정으로 접속 | 켠 계정 200, 다른 계정 403 | 켠 계정 200, 다른 계정 403 |

- 화면 25개를 여덟 가지 모습으로 여는 `test_ui.py`도 두 판의 진짜 Chromium에서 통과했습니다.
- `test_update_from_releases.py`는 v0.3.1, v0.3.2, v0.4.0의 실제 코드로 만든 자료 폴더를 이 판으로 엽니다.
- 건너뛴 것은 Windows에서만 도는 시험, 일반 사용자로 돌릴 때 root가 필요한 시험(위의 둘째 줄에서 따로 돌림), 이 환경에 없는 시스템 저널과 `systemd-journal-remote`가 필요한 시험 둘입니다.
- **시험이 찾아 준 것.** 처음 돌렸을 때 두 판 모두 메모리 분석이 실패했습니다(고침, [보안 기록](SECURITY_LESSONS.md)의 ‘고치다가 만든 것’). 그 뒤 22.04에서 시험 두 개가 한 번씩 실패했습니다. 하나는 커널이 루프 장치를 놓기 전에 뒷정리를 했고(`d4070a7`), 하나는 따로 도는 해시 작업을 기다리지 않고 해시를 읽었습니다(`835c8e9`). 둘 다 일부러 늦춰서 같은 실패를 재현한 뒤, 제품이 아니라 시험을 고쳤습니다.
- 마지막 검토에서 고친 네 가지에 붙인 새 시험 다섯 개는, 고치기 전 코드에서 실패하는 것을 확인했습니다.

**NOT RUN:** 실제 디스크와 USB, 실제 LVM·LUKS·RAID, 커널 5.15, Firefox와 Safari, 화면 낭독기, 실제 자료가 든 10 GB 이상 이미지.

### 만드는 동안의 시험 (클라우드 컨테이너)

아래는 위의 확인을 하기 전, 디자인과 보안 점검을 만든 환경의 기록입니다. 이 환경에는 진짜 Windows도, 화면이 보이는 브라우저도 없었습니다.

환경: Ubuntu 24.04 클라우드 컨테이너, Python 3.13, 공개 표본 모두(Volatility 시험 하나는 심볼을 받을 수 없어 건너뜀). Windows용 코드는 같은 컨테이너의 Wine 9에서 진짜 Windows용 Python 3.12와 꾸러미로 돌렸습니다.

| 검사 | 고치기 전 (`7214e97`) | 고친 뒤 |
| --- | --- | --- |
| pytest, 일반 사용자 | 357 통과, 실패 0 | **476 통과, 실패 0**, 108 건너뜀 |
| `test_linux.py`, root | 74 통과 | **86 통과, 실패 0** |
| 새 증거·보안 시험, root | – | **97 통과, 실패 0**, 1 건너뜀 |
| Windows용 코드, Wine | 255 통과, 52 실패, 오류 12 | 346 통과, 같은 52 실패와 오류 12, **새 실패 0** |
| 증거만 담은 디스크에서 모든 작업 | 내용은 그대로, 접근 시각을 바꾼 작업 27가지 | 내용은 그대로, **0가지** |
| 화면 25개 × 여덟 가지 모습, jsdom | – | 200번 열어 오류 0 |
| 글자 대비 계산 | – | 여덟 가지 모두 글자 4.5:1, 표시 3:1 이상 |
| 타입 검사(`tsc`), 복구 정확도 | 통과 | 통과 |

- Wine에서 실패하는 64개는 고치기 전과 후가 똑같습니다. 실습 이미지를 만드는 Windows용 도구가 없는 것과, Wine이 흉내 내지 않는 Windows 기능 때문입니다. Windows에서의 결과를 대신하지 않습니다.
- 건너뛴 108개는 Windows에서만 도는 것, root가 필요한 것, 없는 표본이나 도구가 필요한 것, 화면이 보이는 브라우저가 필요한 `test_ui.py`입니다.
- 새로 고친 카빙은 전의 것과 실습 이미지의 31곳, 무작위 자료의 19,941곳에서 결과가 같습니다.
- 첫 화면: CSS 81.5 → 86.5 kB(gzip 25.3 → 26.3), JS 475.0 → 478.4 kB(gzip 148.9 → 150.2). 아레나와 한 화면의 스타일(gzip 약 2.7 kB)은 고른 사람만 받습니다.

## v0.4.0 — 2026-12-25, Linux

**실제 물리 디스크로는 시험하지 못했습니다.** 만든 이미지, 공개 표본, 이미지 파일 위의 루프 장치로만 시험했습니다.

환경: Ubuntu 22.04.5 한 대(커널 6.8.0-149, 메모리 3.8 GB), Python 3.12.16(설치 가이드의 22.04 절차), Node.js 22.24, `fetch-tools.sh`로 받은 엔진(TestDisk 7.1, ddrescue 1.23, TSK 4.11.1, TShark 3.6.2, ewf-tools 20140807), 공개 표본 17개 모두(메모리 표본 포함), Playwright 1.66과 Chromium. 메모리를 아끼려고 시험 파일 17개를 하나씩 따로 돌렸습니다.

| 검사 | 결과 |
| --- | --- |
| pytest, 일반 사용자 (`fde54b4`) | **360 통과, 실패 0**, 99 건너뜀 |
| `test_linux.py`, root | 처음에는 68 통과, **실패 6**. 시험을 고친 뒤 **74 통과, 실패 0** |
| 타입 검사(`tsc`), 복구 정확도 | 통과. 아래 표와 같음(등급 17/17) |

건너뛴 99개의 까닭:

| 개수 | 까닭 |
| --- | --- |
| 79 | Windows에서만 도는 시험(`test_windows.py` 56, `test_output_protection.py` 12, `test_output_location.py` 10, `test_volatility_separate.py` 1) |
| 19 | 루프 장치에 root가 필요함. root로 따로 돌려 모두 통과 |
| 1 | `systemd-journal-remote`가 없음. 이 PC의 저널을 `journalctl`과 비교하는 다른 시험은 통과 |

**실패 6개는 시험이 디스크를 흉내 내는 방법의 문제였습니다.** `test_a_source_that_is_gone_goes_on_answering_from_memory`는 루프 장치 뒤의 이미지 파일을 잘라 ‘크기는 그대로인데 응답이 없는 디스크’를 만듭니다. 커널 6.18은 이때 입출력 오류를 내지만, 6.8은 0을 채워 **성공**으로 답합니다. 같은 PC에서 직접 확인했습니다. 보통 루프 장치는 4,096바이트를 모두 0으로 돌려주고 `dd`가 성공했고, direct I/O 루프 장치는 오류를 냈습니다. DFC는 오류를 받은 적이 없어 멈추지 않았습니다. 시험이 direct I/O를 쓰고, 흉내 낸 디스크가 정말 오류를 내는지 먼저 확인하게 고쳤습니다. DFC의 코드는 바꾸지 않았습니다. 고친 시험 9개는 세 번 돌려 모두 통과했고, 메모리의 답을 가려내는 보호를 일부러 뺀 사본에서는 9개 중 7개가 실패했습니다.

- **그래서 남는 한계**: 오류 없이 0을 돌려주는 원본은 DFC가 구분할 수 없습니다. 6.8 같은 커널에서 **잘린 이미지를 루프 장치로 연결해 그 장치를 원본으로 쓰는 경우**가 그렇습니다. 이미지 파일을 직접 등록하면 됩니다.
- **확인하지 못한 것**: 실제 물리 디스크와 USB, 실제 LVM·LUKS·RAID, Ubuntu 24.04에서 합친 코드, 22.04의 처음 커널 5.15, 10 GB가 넘는 실제 자료, Safari와 화면 낭독기.

## v0.3.2 — 2026-12-23 (`hotfix/0.3.2`)

**실제 물리 디스크로는 시험하지 못했습니다.** 이미지 파일과 루프 장치로 시험했습니다.

기준 코드는 `30978a2`입니다(네 번의 재검토에서 나온 문제를 고친 뒤). 환경: Ubuntu 24.04.5 클라우드 컨테이너, Python 3.12, TestDisk 7.1, GNU ddrescue, TSK, TShark, 공개 표본 17개 중 16개(메모리 표본은 네트워크 제한으로 없음). 일반 사용자로 돌리고, 루프 장치 시험만 root로 돌렸습니다. 결함별 상황과 심각도는 [DEFECTS_v0.3.2](DEFECTS_v0.3.2.md)에 있습니다.

- **전체 시험**(`scripts/test.sh`의 세 검사): pytest **244 통과·21 건너뜀·0 실패**, `tsc` 통과, 정확도 통과. 건너뛴 것은 읽을 수 있는 시스템 저널 없음 1, 메모리 표본 없음 1, root가 필요한 루프 장치 시험 19입니다. 이 19개는 root로 따로 돌려 통과했습니다(`test_linux.py` 63 통과).
- **비교 기준**: 같은 환경에서 v0.3.1은 75 통과·3 건너뜀입니다.
- **회귀 시험**: 187개를 더했습니다. v0.3.1 코드에서 일반 사용자로 돌리면 161개가 통과하지 못합니다. 그중 일부는 결함 때문이 아니라 시험이 부르는 함수가 v0.3.1에 없어서입니다. 그래서 결함 31건은 시험과 별도로 v0.3.1에서 직접 재현해 비교했습니다.
- **v0.3.1에서 올리는 업데이트 시험**: 실제 v0.3.1 서버로 사건 2개(작업 22개, 증거 9개, 타임라인 156개)를 만들고, 멈춘 DFC 복제, 고장 나는 루프 장치의 복제, 강제 종료된 ddrescue 복제를 남겼습니다. 체크아웃을 옮기고 `install.sh`를 다시 실행한 뒤 확인했습니다.
  - 업데이트만으로 `data/`의 파일이 바뀌지 않았고(데이터베이스 파일은 내용으로 비교), 사건·메모·작업·타임라인·CSV가 전과 같습니다.
  - 멈춘 복제 두 개는 같은 파일에 이어서 끝났고 해시가 원본과 같습니다.
  - v0.3.1이 불량을 917,504바이트로 적은 장치는 실제로 946,176바이트를 읽을 수 없었습니다. 새 복제본을 만들고 옛 파일은 그대로 두었습니다.
  - 분석과 복제를 다시 돌린 사건의 증거 파일 6개는 해시가 등록 당시와 모두 같습니다(고장 나게 만든 장치는 제외).
  - 되돌리기: 업데이트해서 쓴 데이터를 v0.3.1로 다시 열어도 사건과 결과가 같습니다.
- **전원 차단**: 복제하는 동안 저장 디스크(루프 장치)를 그 순간 그대로 복사해 전원이 끊긴 상태를 만들고, 다시 마운트해 이어서 했습니다. 끊는 시점을 바꿔 가며 DFC 이미저로 5번, ddrescue로 2번 돌렸고 모두 원본과 같습니다. 실제 전원을 끊은 시험은 아닙니다.
- **저장 디스크가 데이터를 잃는 상황**: 받은 데이터를 나중에 쓰지 못하는 저장 디스크를 루프 장치로 만들어 세 엔진(DFC 이미저, GNU ddrescue, E01)으로 복제했습니다. v0.3.1과 `5795e21`에서는 ddrescue와 E01이 틀린 복제본을 ‘완료’로 보고했고, 지금은 세 엔진 모두 실패로 알립니다. 디스크를 고친 뒤 다시 한 복제는 원본과 같습니다.
- **원본이 뽑히거나 멈추는 상황**: 루프 장치의 이미지를 복제 도중 비워 사라진 디스크와 멈춘 디스크를 만들었습니다. 장치 자체, 마운트된 장치, 그 위의 ext4에 든 이미지 파일을 원본으로 9가지를 돌렸고, 모두 멈추고 알린 뒤 다시 연결하면 원본과 같게 끝났습니다. 고치기 전(`b595e40`)에는 7가지가 불량으로 적힌 채 ‘완료’였습니다. ntfs-3g로 마운트한 디스크가 멈춘 경우는 알아채지 못합니다(DEFECTS의 한계).
- **화면**(Playwright, Chromium): 검색, 증거 센터, 작업대, Windows 포렌식의 ‘읽지 못한 항목’, 이미징(‘새 파일로 처음부터 복제’ 버튼 포함), 보고서를 확인했습니다. 스크립트 오류 0. 이미징과 Easy Center를 뺀 화면은 `5795e21`에서 확인했고 그 뒤로 바뀌지 않았습니다. 루프 장치를 실제 디스크로 등록해 전문가 화면은 거부하고 Easy Center는 복제하는 것, 다른 디스크로 바꿨을 때 Easy Center에 거부 이유와 ‘새 파일로 처음부터 복제’ 버튼이 나오는 것도 확인했습니다. 끝난 복제본의 해시가 다르면 두 화면 모두 이유와 그 버튼을 보이고, 눌러서 만든 새 복제본은 ‘원본과 해시 일치’였습니다.
- **확인하지 못한 것**: 물리 디스크와 USB 장치, 실제 LVM·LUKS·RAID(이 커널에 device-mapper가 없어 장치 정보를 흉내 냄), 5.13보다 오래된 커널, 메모리 표본. 엔진은 시스템에 설치한 것을 썼고, libfaketime만 `tools/root`에 두었습니다.

### Ubuntu 22.04 (2026-12-23, `30978a2`)
Docker 공식 `ubuntu:22.04`(22.04.5) 컨테이너 2개에서 설치 가이드의 22.04 절차(uv로 Python 3.12.16, Node.js 26.14.0)를 따랐습니다. 커널은 22.04의 것이 아니라 호스트의 6.18입니다. 저장 폴더는 실제 ext4입니다.

| 검사 | `fetch-tools.sh` 엔진 | 시스템 엔진 |
| --- | --- | --- |
| 새 설치 | 통과 | 통과 |
| v0.3.1에서 업데이트(사건 2개, 멈춘 복제 3개) | 통과 | 통과 |
| 실행 뒤 시나리오 사건의 타임라인·아티팩트·카빙·파티션·이미징·네트워크 분석 | 통과, 엔진 21개 | 통과, 엔진 20개 |
| pytest | **244 통과, 실패 0** | **243 통과, 실패 1** |
| 타입 검사, 정확도 | 통과 | 통과 |
| root로 `test_linux.py` | 63 통과 | 63 통과 |

- 실패 1건은 `test_multifs_is_deterministic`입니다. 시스템에 설치한 libfaketime을 찾지 못해 실습 이미지가 만들 때마다 달라지는 문제로, v0.3.1도 같은 환경에서 똑같이 실패합니다.
- 이 시험이 문제를 하나 찾았습니다. 설치 가이드가 22.04에 쓰는 사용자 전용 Python(uv)에는 `os.RWF_NOWAIT`가 없어, 마운트된 디스크가 멈춘 것을 알아채지 못했습니다(루프 장치 시험 2개 실패, `928f920`). `c20a523`에서 고쳤고 위 표는 고친 뒤의 결과입니다.
- 건너뜀은 24.04와 같습니다. E01 시험 1개는 표본 위치를 맞추고 따로 돌린 결과를 더했습니다.
- 설치 가이드대로만 하면 최소 이미지에서는 `gdisk`(두 구성)와 `libpcap0.8`, `libglib2.0-0`, `libxml2`(`fetch-tools.sh`의 TShark)가 없어 v0.3.1에서도 시험 10개가 실패했습니다. 꾸러미를 더한 뒤의 결과가 위 표입니다.
- 돌리지 못한 것: 22.04의 커널 5.15, 메모리 표본, 화면(브라우저) 시험.

### 네 번째 독립 재검토 (2026-12-23, `c20a523`): 릴리스를 막는 문제 없음
새 서브 에이전트가 세 결함을 다시 처음부터 검토했습니다. v0.3.1에서는 모두 재현됐고, 고친 코드에서는 원본에 쓰거나 틀린 복제본을 정상으로 보고하는 새로운 경우가 없었습니다. 전원 차단 8번(DFC 이미저)과 강제 종료 4번 뒤의 이어 하기, v0.3.1이 남긴 복제본 11가지, 다섯 가지 저장 위치에서 세 엔진의 정상 복제가 모두 맞았습니다. ddrescue의 전원 차단은 3번만 돌렸고, 2번은 진행 기록이 망가져 이어 하지 않고 거부했습니다. 300 MB 파일 복제는 0.76초에서 0.96초로, 불량 섹터 300개가 있는 장치는 1.2초에서 11.8초로 느려졌습니다(v0.3.1의 빠른 결과는 틀린 복제본이었습니다). 작은 문제 2건은 `30978a2`에서 고쳤고 같은 서브 에이전트가 바뀐 부분을 확인했습니다. 나머지는 DEFECTS의 한계에 적었습니다.

### 세 번째 독립 재검토 (2026-12-23, `b595e40`): 치명 없음, 높음 1건과 작은 문제, 고침
또 다른 서브 에이전트가 처음부터 검토했습니다. 원본 보호, 짧은 읽기, 전원 차단, 디스크 바꿔 끼우기, 저장 디스크의 데이터 손실에서 틀린 복제본은 나오지 않았습니다. 그러나 복제 도중 뽑힌 원본을 알아채는 수정이 실제 장치에서는 듣지 않았고, 이어 하기와 ‘새 파일’ 버튼에 작은 문제들이 있었습니다([DEFECTS_v0.3.2](DEFECTS_v0.3.2.md)의 T1–T5). 실제 디스크의 복제본을 이미징 화면에서 확인하라는 안내도 틀려서 고쳤습니다. `928f920`에서 고친 뒤 두 번째와 세 번째 재검토의 스크립트를 모두 다시 돌렸고, ‘확보’로 적힌 곳이 원본과 다른 경우는 없었습니다.

### 두 번째 독립 재검토 (2026-12-23, `5795e21`): 치명 1건과 작은 문제, 고침
다른 서브 에이전트가 앞의 결론을 모른 채 처음부터 검토했습니다. R1–R6은 다시 생기지 않았고, 무작위로 만든 마운트 상황 2,000개에서 저장 위치 판단이 커널과 모두 같았습니다. 그러나 저장 디스크가 나중에 쓰기에 실패하면 ddrescue와 E01 복제본이 틀린 채 ‘완료’가 되는 치명 문제와 작은 문제들이 나왔습니다([DEFECTS_v0.3.2](DEFECTS_v0.3.2.md)의 S1–S8). `b595e40`에서 고친 뒤 재검토에 쓴 스크립트를 모두 다시 돌렸습니다. 전원 차단, 강제 종료, 디스크 가득 참, 불량 섹터, 디스크 바꿔 끼우기, v0.3.1에서 넘어온 복제본에서 ‘확보’로 적힌 곳이 원본과 다른 경우는 없었습니다. 남은 한계는 DEFECTS의 ‘알고 있는 한계’에 있습니다.

### 첫 독립 재검토 (2026-12-23, `c87faa1`): 문제 6건, 고침
새 서브 에이전트가 치명 3건을 자기 스크립트로 처음부터 검토했습니다. v0.3.1에서는 3건이 모두 재현되고, 고친 코드는 주요 상황을 막았습니다. 짧은 읽기는 무작위 1,500회에서 v0.3.1이 750회 틀렸고 고친 코드는 0회였습니다. 정상 복제, 중지와 이어 하기, 강제 종료 뒤 이어 하기, v0.3.1에서 멈춘 복제는 원본과 같았습니다. 그러나 빠져나가는 경우와 새로 생긴 문제 6건이 나왔습니다([DEFECTS_v0.3.2](DEFECTS_v0.3.2.md)의 R1–R6). `5795e21`에서 고친 뒤 재검토에 쓴 스크립트를 모두 다시 돌렸고, 6건이 막히며 정상 복제와 이어 하기는 그대로 원본과 같습니다.

## Linux에서 공통 코드 시험 — 2026-12-23 (`feature/windows-edition`, 배포 아님)

Windows 개발판을 만들며 바뀐 공통 코드를 Linux에서 v0.3.1과 비교하고, 검토하고, 고쳤습니다. 환경은 Ubuntu 24.04.5(커널 6.18), 4 vCPU, 15 GB RAM,
Python 3.12.3, 설치 가이드의 시스템 엔진(TSK 4.12, TestDisk·PhotoRec 7.1, GNU ddrescue 1.27, TShark 4.2), 공개 표본 17개입니다. 시험은 일반 사용자로
돌렸고, 루프 장치가 필요한 시험만 root로 돌렸습니다. **실제 디스크와 USB에는 접근하지 않았습니다.**

### 같은 시험을 두 브랜치에서 (고치기 전)
| | main (v0.3.1, `9fae209`) | feature/windows-edition (`5b37fc0`) |
|---|---|---|
| pytest | 74 통과, 2 실패, 2 건너뜀 | 155 통과, 3 실패, 53 건너뜀(대부분 Win32 전용) |
| 타입 검사 | 통과 | 통과 |
| 실습 12개 복구 정확도 | 통과 | 통과, 표가 한 글자도 다르지 않음 |

실패의 원인은 두 브랜치가 같습니다. 하나는 시스템에 설치한 libfaketime을 찾지 못해 NTFS 실습 이미지가 실행할 때마다 달라지는 문제였고(두 시험, 고침),
다른 하나는 이 시험 환경의 네트워크가 Volatility에 필요한 Microsoft 심볼 서버를 막은 것입니다(제품 결함 아님, 이제 이유를 적고 건너뜀). 이 밖에 설치
가이드대로만 설치하면 `gdisk` 꾸러미가 없어 FAT32 실습과 정확도 측정이 멈췄습니다. 이제 이 꾸러미가 필요 없습니다.

기존 시험 가운데 **Windows 작업 때문에 깨진 것은 없었습니다.** 시험에 잡히지 않던 회귀는 검토에서 하나 나왔습니다. DFC가 디스크 복제를 시작한 직후 꺼지면
남은 파일을 남의 파일로 보고 그 뒤의 복제를 모두 거부했습니다(v0.3.1은 처음부터 다시 시작). 고쳤습니다.

### v0.3.2 후보에서 옮긴 수정 3건 (2026-12-23)
`hotfix/0.3.2`를 만들며 찾은 문제입니다. 이 브랜치에서도 고치기 전에 새 시험 6개가 실패하고, 고친 뒤 통과합니다.
- 장치를 ddrescue로 복제하다 끊기면 "다른 원본"이라며 이어 하지 못했습니다.
- v0.3.1에서 멈춘 복제: 맞으면 같은 파일에 이어 쓰고, 다르면 옛 파일을 두고 새 이름으로 만듭니다. v0.3.1이 저장만 하고 보여 주지 않던 오류도 셉니다.
- ext4·FAT 이미지의 아티팩트 분석이 읽지 못한 폴더를 알립니다.

전체 시험을 다시 돌렸습니다: pytest **238 통과, 실패 0**, 57 건너뜀, 타입 검사와 정확도 통과. `test_linux.py`는 root로 30개 통과. Windows에서는 돌리지 않았습니다.

### v0.3.2 후보 재검토에서 나온 수정 (2026-12-23)
`hotfix/0.3.2`를 네 번 독립 재검토해 나온 문제(그 브랜치의 `docs/DEFECTS_v0.3.2.md`, R1–R6, S1–S8, T1–T5와 네 번째 재검토의 2건)를 이 브랜치에도 고쳤습니다. 공통 코드라 같은 결함이 있었습니다.
- 복제 중 전원이 꺼지거나 저장 디스크가 나중에 쓰기에 실패하면 틀린 복제본이 "완료"가 됐습니다. 세 엔진(DFC 이미저, ddrescue, E01) 모두 고쳤습니다.
- 일련번호가 같거나 앞부분이 비어 있는 다른 디스크를 이어서 썼습니다. 이제 내용을 비교합니다.
- 복제 도중 원본이 뽑히면 남은 곳을 모두 불량으로 적었습니다. 이제 멈추고, 다시 연결하면 이어서 합니다(DFC 이미저). 메모리에 남은 내용에 속지 않도록 디스크에 직접 묻는 부분은 Linux에서만 동작합니다.
- 마운트해 둔 증거 이미지 안에 결과를 저장할 수 있었고, 일부 btrfs PC에서는 장치 복제가 모두 실패했습니다.
- 이어 하기를 거부하거나, 복제본의 해시가 다르거나, E01이 이미 있으면 화면(이미징, Easy Center)에서 새 파일로 처음부터 복제할 수 있습니다.

전체 시험을 다시 돌렸습니다: pytest **334 통과, 실패 0**, 73 건너뜀(대부분 Win32 전용), 타입 검사와 정확도 통과. `test_linux.py`는 root로 74개 통과.
같은 날 Windows 11에서도 전체 시험을 돌려 327 통과, 7 건너뜀, 실패 0이었습니다([결과](windows/VERIFICATION.md)). 이때 고친 부분은 Linux에서 다시 돌리지 않았습니다. 네 번째 재검토(Linux)에서는 릴리스를 막는 문제가 나오지 않았습니다.

### 처음 시험 때 (`e4af328`)
| 검사 | 결과 |
|---|---|
| pytest | **231 통과, 실패 0**, 56 건너뜀. root로 도는 루프 장치 시험 3개도 통과 |
| 타입 검사, 화면 빌드 | 통과 |
| 실습 12개 복구 정확도 | 통과. v0.3.1과 같은 표 |

건너뛴 시험은 Win32 전용 51개, root가 필요한 3개(따로 돌려 통과), 읽을 수 있는 시스템 저널이 없음 1개(대신 systemd로 저널을 만들어 비교), Volatility 1개입니다.

### 검토에서 찾아 고친 것
"둘 다"는 v0.3.1에도 있던 결함입니다.

| 영역 | 고치기 전 | 지금 | 어디에 |
|---|---|---|---|
| 원본 보호 | btrfs, LVM, 암호화 볼륨, RAID에서 원본과 같은 디스크를 다른 디스크로 보고 저장을 허용. 실제 btrfs 루프 장치로 재현 | 아래에 있는 실제 디스크까지 따라가고, 알 수 없으면 거부 | 둘 다 |
| 원본 보호 | TestDisk가 분석만 할 때도 증거를 쓰기로 엶(`strace`로 확인) | 커널(Landlock)이 쓰기를 막고 읽기 전용으로 진행. 결과는 같음 | 둘 다 |
| 원본 보호 | 증거 자리에 다른 파일을 가리키는 링크가 놓이면 따라감 | 거부 | 둘 다 |
| 복제 | 디스크가 요청보다 짧게 읽히면 나머지를 0으로 채우고 "읽음"으로 기록 | 그 구역만 다시 읽고, 못 읽으면 불량으로 표시 | 둘 다 |
| 복제 | 저장 공간이 가득 차면 남은 곳을 모두 불량 섹터로 기록 | 작업 실패로 끝나고, 공간이 생기면 이어 함 | 둘 다 |
| 복제 | 진행 기록이 잘리면 이유를 알 수 없는 오류 | 사건 폴더에서는 처음부터 다시, 밖에서는 이유를 말하고 거부 | 둘 다 |
| 복제 | 같은 경로와 크기면 다른 USB라도 이어 씀 | 일련번호로, 없으면 내용 표본으로 확인 | 둘 다 |
| 손상 파일 | 잘린 이미지, 못 읽는 폴더 하나 때문에 삭제 파일 화면·복구·타임라인 전체가 실패 | 읽을 수 있는 것은 모두 보여 주고 빠진 것을 말함 | 둘 다 |
| 손상 파일 | ext4 슈퍼블록이 손상되면 블록 맵이 끝나지 않음 | 이미지에 실제로 있는 블록만 그림 | 둘 다 |
| 손상 파일 | 이벤트 로그 한 묶음이 손상돼 기록 84개가 빠져도 "1개"로 표시, 잘린 로그는 아무 말 없음 | 빠진 기록과 묶음의 수를 셈 | 둘 다 |
| 경로 | 한글 86자가 넘는 파일 이름에서 복구 전체가 실패 | 확장자를 남기고 줄여서 저장 | 둘 다 |
| 다른 계정 | 사건 폴더와 `runtime.json`(열쇠)을 같은 컴퓨터의 다른 계정이 읽을 수 있음 | 본인만 읽음(`dfc app`) | Windows 브랜치 |
| 화면 | 타임라인의 CSV 단추가 파일로 저장하지 않고 화면을 글자로 바꿈 | 파일로 저장 | 둘 다 |
| 검색 | `%`와 `_`가 아무 글자로 취급되고, 이벤트 200개에서 말없이 잘림 | 글자 그대로 찾고, 잘리면 말함 | 둘 다 |

### 새 시험 76개
- `test_linux.py`(30)와 `test_interrupted.py`(22): 고친 것의 회귀 시험입니다. 고치기 전 코드에서는 52개 가운데 46개가 실패하거나 끝나지 않고, 나머지 6개는 원래 맞던 동작을 지킵니다.
  이 가운데 16개는 고치기 전 코드에 없던 함수나 값을 써서 실패하는 것이라 결함의 증거로 세지 않습니다. 원본 보호의 결함은 실제 btrfs 루프 장치와 TestDisk 실행으로
  따로 재현했습니다. LVM·LUKS·RAID는 이 환경의 커널에 device-mapper가 없어 만든 장치 정보로만 시험했습니다.
- `test_areas.py`(22): "구현"으로만 표시하던 영역을 DFC 밖의 기준과 비교합니다. 타임라인은 `fls`와 TShark, 사진과 Easy 마법사는 정답 매니페스트, 조사 시나리오는 화면의
  증거만으로 푼 답입니다.
- `test_ui.py`(1): Chromium으로 25개 화면을 네 색 모드에서 열어(두 모드는 한국어, 두 모드는 영어, 모두 100회) 스크립트 오류, 넘침, 이름 없는 단추를 봅니다. 이어서 사건 만들기, 사진, 타임라인, 보고서 PDF,
  Easy 마법사, 조사, 평가를 눌러 봅니다.
- `test_artifacts.py`(1): 이 컴퓨터의 systemd 255가 만든 압축 저널 700개 기록을 `journalctl`과 비교합니다.

이 시험을 근거로 미디어 복구, 타임라인, 보고서, 사건 작업공간, Easy, Investigation의 표시를 "구현"에서 "검증"으로 바꿨습니다. Learning과 Assessment는 엔진을 쓰지 않으므로 "구현"으로 둡니다.
SMART 판단은 준비한 응답으로만 시험했고, Linux 메모리는 여전히 미검증입니다.

### 그 밖에 확인한 것
- **손상 자료 748개**: 실습 이미지와 공개 표본을 무작위로 망가뜨려 분석했습니다. 고친 뒤 서버 오류 0, 멈춤 0, 증거 변경 0. 최상위 폴더 자체를 읽을 수 없는 이미지는 복구와 타임라인이 이유를 말하고 실패합니다.
- **v0.3.1 자료 이어 쓰기**: v0.3.1로 만든 사건, 메모, 타임라인이 그대로 열리고, 멈춰 둔 복제를 이어 해 원본과 같은 해시로 끝났습니다.
- **12 GB 이미지**(대부분 비어 있는 ext4, 파일 6,000개, 네 작업을 동시에 실행): 해시 40초, 카빙 35초, 파티션 찾기 23초, 블록 맵 1.6초, 파일 목록 0.1초 이내, 메모리 최대 318 MB.

### 고치지 않고 남긴 것
- 중단된 E01 만들기는 이어 할 수 없습니다. 같은 이름으로 다시 하면 거부합니다.
- Linux에서 DFC가 강제로 끝나면 실행 중이던 외부 엔진은 끝까지 돌 수 있습니다.
- Linux의 `run.sh`(`serve`)는 같은 컴퓨터의 다른 계정도 주소만으로 열 수 있습니다. 여럿이 쓰는 컴퓨터에서는 `python -m dfc app`을 쓰세요.
- UTF-8이 아닌 파일 이름의 증거를 등록하면 이유가 불친절합니다.
- 확인하지 못한 것과 집 PC에서 할 일은 [windows/NEXT.md](windows/NEXT.md)에 있습니다.

Environment of the v0.3.0 sections: Ubuntu 22.04.5 (VMware), 2 vCPU, 3.8 GiB RAM, Python 3.10.12, TSK 4.15.0, TShark 3.6.2,
PhotoRec/TestDisk 7.1, GNU ddrescue 1.26, Volatility 3 2.28.2.

## v0.3.1 릴리스 검증 — 2026-12-22 (기준 `994c48e`)

릴리스 직전 마지막 수정(주 버튼 앰버 복원, 버전 0.3.1)을 넣은 뒤 다시 확인했습니다.

- `scripts/test.sh`: pytest **77 통과·1 건너뜀**(system.evtx 미수신), `tsc` 통과, 정확도 12개 실습 통과(등급 17/17 일치). 프런트엔드 생산 빌드 통과(JS 143.0 kB, CSS 25.3 kB gzip).
- HSF `tools/audit_page.py`(4모드 × 390/820/1280/1440 px × 6화면): 실패 **0**. 쉬는 동안 요청 0(보이는 탭·숨긴 탭), 화면 열 번 왕복 뒤 노드·리스너 증가 0, 첫 화면 요청 19(v0.3.0: 17).
- 네 모드 스크린샷: 스크립트 오류 0, 주 버튼 앰버, 하단 표시 v0.3.1.
- **격리 환경 새 설치**: 이 커밋의 `git archive` 묶음을 bubblewrap 샌드박스에서 풀었습니다. 홈 폴더는 비어 있고 호스트 OS는 읽기 전용이며, 이 PC의 TShark·DFC Python·pip·npm 캐시는 보이지 않습니다. 설치 가이드의 Ubuntu 22.04 절차(uv로 Python 3.12.16) → `install.sh`(`pip check` 통과, UI 빌드) → `fetch-tools.sh` 순서로 진행했습니다. 패키지 29개를 내려받아 `tools/root`에 풀었고 TShark 3.6.2가 들어왔습니다. 이어서 `run.sh`(포트 8770) 실행에서 버전 0.3.1, 엔진 21개 사용 가능, 조사 시나리오 PCAP의 네트워크 분석(HTTP 호스트 2개, 대화 4개), 파티션 실습 시작을 확인했습니다. 만들어진 실습 이미지는 이 PC에서 만든 이미지와 SHA-256이 같았습니다.
  - TShark 라이브러리: `tools/root` 밖에서 찾는 라이브러리는 libpcap, GLib, GnuTLS, libxml2, Kerberos, libbrotli 같은 시스템 라이브러리였고, 모두 찾았습니다. 이 가운데 Ubuntu 기본 우선순위(required·important·standard)가 아닌 것은 libbrotli1 하나입니다(curl 등을 통해 보통 설치돼 있음).
  - 한계: 호스트 OS(Ubuntu 22.04)를 같이 쓰므로 깨끗한 VM은 아닙니다. 시스템 패키지(Node.js 22, build-essential, ntfs-3g, e2fsprogs, APT 목록)는 호스트 것을 썼고, `sudo apt-get` 선행 단계와 Ubuntu 24.04는 확인하지 않았습니다.
- 증거·실습 이미지 무결성: 검증에 쓴 증거 파일 6개(실습 이미지와 1 GB ext4 이미지)의 현재 SHA-256이 등록 당시 해시와 모두 같습니다. 일부러 지운 시험용 사본 1개는 제외했습니다. 공개 표본 9개 중 7개는 고정된 다운로드 해시와 같습니다. 나머지 2개(NTUSER.DAT는 xz, M57 메모리는 zip)는 압축을 푼 파일이라 고정 해시(압축본)와 직접 비교할 수 없습니다. 압축본 해시는 내려받을 때 `datasets.py`가 확인하고 다르면 거부하며, 이 파일을 쓰는 시험도 통과했습니다.
- 사용자 결정(2026-12-22): 교육 채점 방식 유지, 루페·앰버 브랜드 유지(주 버튼 앰버), 밝은 모드 브랜드 표시 대비 개선 채택, HSF 공통 셸 보류.

### 안정화·공통셋 적용 (작업 기록)

Ubuntu 22.04 VM, 2 vCPU, sudo 없음. Python 3.12(사용자 영역), 엔진은 `scripts/fetch-tools.sh`와 같은 방식으로 `tools/root`(TShark 포함), 공개 표본 9개(system.evtx 제외).

- 기준선(수정 전): 엔진·표본 없이 pytest 43 통과·1 실패·11 건너뜀 — 실패는 TShark가 없을 때 건너뛰지 않는 네트워크 시험이었고, `set -e` 때문에 tsc·정확도는 실행되지 않았습니다. TShark·표본을 갖춘 뒤에도 같은 시험이 실패했습니다(사용자 영역 TShark에 도구 환경을 넘기지 않음).
- 수정 뒤: `scripts/test.sh` — pytest **77 통과·1 건너뜀**(system.evtx 미수신), `tsc` 통과, 정확도 12개 실습 통과. 회귀 시험 `test_stability.py` 21개 중 처음 17개는 수정 전 코드에서 16개가 실패하고(나머지 1개는 원래 맞던 동작을 지킴) 수정 뒤 모두 통과합니다. 나머지 4개는 독립 재검토가 찾은 문제(재검증·재개 중복, 끝난 작업 중지 안내, 실행하지 않은 메모리 목록, E01 TestDisk 링크)를 지킵니다.
- 독립 재검토(별도 에이전트, 변경분만 읽음)가 이번 수정의 결함 9건을 찾아 모두 고쳤습니다. 브라우저에서 Hex 넘김(화면 유지), 검색어 지움(검색창 초점 유지), 해시 없는 증거의 재검증 안내, 재검증 중 칩을 다시 확인했습니다. 재검토 수정 뒤에도 중지 → 재개 → 중지가 ‘취소됨 → 실행 중 → 취소됨’으로 보이고, PhotoRec 카빙처럼 멈출 수 없는 작업에는 작업 화면·작업대 어디에도 중지 버튼이 없음을 확인했습니다.
- 제한: 사용자 영역 TestDisk는 libewf 없이 빌드돼 E01을 읽지 못합니다(수정 전에도 같음). 이제 화면에 ‘TestDisk 교차 확인 실패: EWF format detected but missing library’로 보입니다.
- 실습 이미지 보존: 삭제 복구·카빙·파티션 스캔·타임라인·이미징·재검증을 실습 3개와 1 GB ext4 실습 이미지에 돌린 전후로 외부 `sha256sum`이 모두 같았고, 등록 당시 해시와도 같았습니다. 실습 채점 1.0.
- 브라우저(Playwright, Chromium): 중지 → 재개 → 중지가 화면에 ‘취소됨 → 실행 중 → 취소됨’으로 보입니다(수정 전에는 재개 뒤 ‘취소됨’에 멈춤). 읽지 못한 재검증은 ‘확인 못 함’, 결과 없는 타임라인 검색에도 검색창이 남습니다. 네 모드 × 주요 화면 스크린샷에 스크립트 오류가 없습니다.
- HSF `tools/audit_page.py`(4모드 × 390/820/1280/1440 px × 6화면): 수정 전 실패 8건(디자인 속성 없음 4, 엔진 화면 가로 넘침 4) → 수정 뒤 0건. 첫 표시(사건 화면, 번갈아 7회 중앙값) FCP 464 → 484 ms·DCL 267 → 260 ms — 부하 평균 8(2 vCPU)에서 잰 값으로 차이는 잡음 범위, 화면 열 번 왕복 뒤 노드·리스너 증가 0. `check_contrast.py`: DFC 브랜드 파일로 네 모드 통과.
- 가벼움: 실행 중인 작업 하나를 보는 동안 `/api/jobs/<id>` 요청이 6초당 24 → 12(보이는 탭), 22 → 0(숨긴 탭). 1 GB·20,202개 파일 이미지의 API 응답 시간은 변화 없음(files ≈ 365 ms, deleted ≈ 300 ms, 번갈아 3회 × 중앙값 5). JS 번들 141.7 → 143.0 kB, CSS 23.4 → 25.3 kB(gzip, HSF 토큰 포함).
- 확인하지 못한 것: 실제 물리 디스크·USB 장치(접근하지 않음)와 블록 장치 진행률, 10 GB 이상의 실제 데이터 이미지, Safari·화면 낭독기, Ubuntu 24.04, 깨끗한 VM의 `sudo apt-get` 선행 단계, 코드로만 판단한 남은 후보(PROJECT_STATUS)의 실행 재현. HSF 공통 셸(Ember 레일)은 적용하지 않음(보류).

## 공개 전 독립 검수

기준 개발 커밋은 `72d2431`입니다. Ubuntu 22.04 x86-64의 별도 체크아웃에 사용자 수준 Python 3.12.16과 Node.js 26.14.0으로 설치하고 Ubuntu 선택 엔진을 사용했습니다.

- `scripts/test.sh`에서 55개 테스트가 통과했습니다. 기존 공개 표본을 읽기 전용으로 사용했습니다. 프런트엔드 타입 검사와 생산 빌드도 통과했고, 합성 실습의 복구 등급이 정답 매니페스트와 17/17 일치했습니다.
- 추가 테스트는 이미징이 원본, 심볼릭 링크, 하드 링크, 링크된 맵을 거부하는지와 브라우저 요청 및 미리보기 응답 보호를 확인합니다.
- 기존 Python 환경의 보안 감사 결과에 따라 Pillow를 13.0.0으로, pip와 setuptools를 각각 26.2와 84.1.0으로 올렸습니다. 새 가상환경의 `pip-audit`와 잠금 파일의 `npm audit`에서 알려진 취약점 보고는 0건이었습니다.
- 아래 52개 테스트와 372화면 기록은 개발 단계 보고입니다.

## Automated (`scripts/test.sh`)
- pytest: **52 passed** — core, API (incl. answer-leak and self-explanation tests), multi-FS (incl. block map = grades,
  zoomed window), artifacts (incl. standalone LNK/Prefetch evidence), E01 round trip, bilingual content check
  (every displayed Hangul string in `content/` has an English counterpart).
- Frontend: `tsc --noEmit` clean; production build OK.

## Verified against real engines / real data
| Check | Result |
|---|---|
| EVTX parser on python-evtx samples | security.evtx 2,261 / system.evtx 1,601 records |
| regipy plugins on real hives | NTUSER.DAT, SYSTEM, … produce plugin output |
| Own systemd-journal parser vs `journalctl --file -o json` (archived system journal on this VM) | **8,105/8,105 entries, identical µs timestamps and MESSAGE** (incl. zstd-compressed fields) |
| Volatility 3 on Digital Corpora M57 Windows XP RAM | windows.info, pslist (33 processes), psscan, cmdline OK; process tree built; netscan unsupported on XP and malfind raised "Vad tree is too deep" — both shown in the UI as plugin errors |
| PhotoRec, TestDisk, ddrescue on lab images | carved deleted files exact; TestDisk finds wiped partition at the expected LBA; ddrescue image hash identical |
| Browser parsers | Chrome History / Firefox places.sqlite with real schemas generated in labs; typed flags, downloads, epochs correct |
| EXIF GPS | built-in parser and ExifTool agree (37.5665, 126.978) |
| E01 | ewfacquire → ewfverify (stored MD5 = raw MD5) on NTFS/ext4/FAT32 labs; pyewf stream identical; Plaso image.E01 file list = `fls` |
| Prefetch / LNK | v17/v23/v30 (Win10 MAM) Prefetch and 2 LNK files from Plaso test data parse to the values Plaso's tests expect |
| Deleted screen vs engine | recovered bytes = `icat` output on NTFS, FAT32 and the Windows lab |
| Block map vs grades | grade-A blocks in the map = blocks of grade-A files; class counts sum to the block count (full and zoomed) |
| syslog year | inferred from file mtime with month rollover; analyst override wins (tests) |
| IPv4 in memory IOC scan | OID-like / x.y.0.0 hits kept with confidence `low` instead of dropped (test) |

## Recovery accuracy vs answer manifests (`python -m dfc accuracy`)
Columns: deleted files · truly recoverable from metadata · metadata recovery byte-exact · metadata outputs matching no
original (expected for overwritten/fragmented files, which are graded C/B) · DFC carver exact · PhotoRec exact · grade agreement.
| Lab | FS | Del | Recov. | Exact | Non-matching | DFC carve | PhotoRec | Grades |
|---|---|---|---|---|---|---|---|---|
| lab-fat-basic | FAT16 | 2 | 2 | 2 | 0 | 1 | 1 | 2/2 |
| lab-fat-overwrite | FAT16 | 3 | 1 | 1 | 2 | 0 | 0 | 3/3 |
| lab-fat-fragment | FAT16 | 3 | 1 | 1 | 2 | 1 | 1 | 3/3 |
| lab-insider-usb | FAT16 | 1 | 1 | 1 | 0 | 1 | 1 | 1/1 |
| lab-fat32-lfn (GPT) | FAT32 | 2 | 2 | 2 | 0 | 2 | 2 | 2/2 |
| lab-ntfs-basic | NTFS | 3 | 2 | 2 | 0 | 2 | 2 | 2/2 |
| lab-windows-user | NTFS | 1 | 1 | 1 | 0 | 1 | 1 | 1/1 |
| lab-ext4-basic | ext4 | 2 | 0 | 0 | 0 | 2 | 2 | 2/2 |
| lab-linux-server | ext4 | 1 | 0 | 0 | 0 | 0 | 0 | 1/1 |

ext4 deletion zeroes the extent tree (as the kernel does), so metadata recovery is correctly graded D; content comes
back only by carving. Grade agreement: **17/17** on all labs with deletions.

## Browser sweep (Playwright, v0.3.0)
31 routes × ko/en × light/dark × 1440/1024/390 CSS px = **372 page loads, 0 console errors, 0 horizontal overflow**
(page, main area and top bar), every page rendered; language and theme applied on every load. In English, the
Practice flow (grade → self-explanation → model explanation) shows no Korean text. Fixed in this pass: split panes wider than
the main area at 1024 px (now capped at a share of the width), the hex grid squeezing bytes on phones (now scrolls
inside its panel), the top bar clipping the language switch at 390 px, Engines table, Easy wizard.
Real jobs run on lab-fat-overwrite and shown in the UI: deleted recovery (2 files), partition scan + TestDisk
(1 candidate, agreement), E01 imaging (stored MD5 = ewfverify MD5 = source MD5), PhotoRec carving; evidence
re-verify afterwards: SHA-256 unchanged. Visual spot checks: Workbench, Deleted Recovery, Disk Imaging (E01 result
persists across reload), Hex at 390 px, Memory on M57 after re-run (192.168.1.107 etc. high; 6.0.0.0, 5.1.0.0 and
2.5.29.x OIDs low). English-mode text scan of Disk/Deleted/Windows/Linux/Memory/Metadata/Evidence/Case with every
evidence item and every tab: no Korean left except case names/descriptions stored by earlier sessions (user data).

Not yet measured: images ≥10 GB, real devices, and Linux memory.
