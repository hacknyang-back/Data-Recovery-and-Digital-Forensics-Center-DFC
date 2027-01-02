# 이어서 작업하는 방법

## v0.7.0 후속 순서 · 2027-01-01

- [장시간 시험과 사건 이력 대조](VERIFICATION.md)에서 확인한 1차 시험의 후반부 복구 대기 시간을 먼저 조사합니다. 최종판 719회에서는 10분 구간마다 복구 중앙값이 109ms로 일정했습니다. 저장 시각, 작업 큐 대기, HTTP 완료 조회 비용을 분리하고 단독 PC에서도 재현되는지 확인합니다.
- 서버가 보관하는 전체 결과 크기와 HTML·JSON 인코딩 최대 메모리를 별도로 측정합니다. 사건 기록이나 해시 검증 범위를 줄이지 않습니다.
- 독립 Linux 환경 회귀와 다른 Windows PC 확인, 코드 서명은 남아 있습니다. Windows의 물리 장치 분석은 계속 비활성입니다.

## 발행 준비 전 Windows 신뢰성 개발 브랜치 · 2027-01-01

- `feature/loupe-windows-reliability`의 기준은 `docs/release-audit-20270101`입니다. 기존 교육 내용과 판정표, 릴리스 번호를 유지합니다. [검증 기록](VERIFICATION.md)과 [개발판 빌드 방법](BUILD.md)을 먼저 확인하세요.
- 새 폴더에서 개발판을 시험할 때는 합성 사건과 별도 교육 기록을 사용합니다. 사용자 사건과 학생 기록을 연결하지 않습니다. 이번 작업에는 태그·배포·PR 변경이 없습니다.
- 다음 검증은 격리된 장비에서의 실제 디스플레이 배율 전환, 가상 디스크 연결이 필요한 출력 보호, 네이티브 Linux 회귀, 별도 수업에서의 사용성 평가입니다. 검증 전까지 Windows 물리 장치 분석은 계속 차단합니다.
- 큰 목록은 화면에 보이는 행 위주로 그려도 서버와 브라우저가 전체 항목을 전달하고 보관합니다. 10만 건을 넘는 자료는 정렬·검색과 가상 스크롤의 동작을 유지하면서 페이지 단위 조회를 검토합니다.
- [한 시간 연속 시험](VERIFICATION.md)에서 한 사건의 작업 이력이 늘수록 보고서 생성 시간이 길어졌습니다. 같은 수의 작업을 한 사건과 여러 사건에 나눠 넣고 다른 부하가 없는 조건에서 백엔드 메모리·보고서 시간·복구 응답을 다시 비교합니다. 작업·무결성 기록 전체를 유지하면서 보고서 생성 시 불필요한 데이터 적재가 있는지 확인합니다.

## 이전 통합 기록

- 2026-12-24에 Linux판 v0.3.2와 합쳤다. 이제 두 운영체제가 `main`의 **한 코드**를 쓴다. 릴리스마다 Linux 파일과 Windows ZIP, 엔진 소스 묶음을 함께 올린다. v0.7.0의 ZIP은 집 Windows PC에서 만든다.
- 무엇을 어떻게 합쳤는지는 [대조표](../MERGE_0.4.0.md), ZIP을 만들어 올리는 순서는 [NEXT_0.4.0](../NEXT_0.4.0.md) 1절에 있다.
- 합치기 전까지 한 일: [작업 정리](WORKLOG-2026-12-23.md). 결과물: `dist-windows\` (git에 올라가지 않는다)
- 무엇이 되고 무엇이 안 되는지는 [VERIFICATION](VERIFICATION.md)에 있다.

## 다시 시작하기

저장소 폴더에서 순서대로 실행한다. 처음 두 줄은 `tools\`와 `.venv`가 없을 때만 필요하다.

```powershell
powershell -ExecutionPolicy Bypass -File scripts\windows\install.ps1
```
```powershell
powershell -ExecutionPolicy Bypass -File scripts\windows\fetch-tools.ps1 -Build
```
```powershell
powershell -ExecutionPolicy Bypass -File scripts\windows\test.ps1
```
```powershell
powershell -ExecutionPolicy Bypass -File scripts\windows\run.ps1
```

## 승인을 받아야 하는 일

main 병합, 태그와 릴리스, 기존 Ubuntu 배포본 교체. 저장소를 새로 만들지 않고 이 저장소 하나에서 두 운영체제를
유지하기로 정했다(2026-12-22).

## 실제 장치 기능을 켜기 전에

원본이 뽑힌 것을 알아채는 부분은 Windows에서도 메모리가 아니라 디스크에 묻도록 바꿨다(`winplat.read_from_disk`). 이미지 파일로만 확인했으므로, 복제 도중
USB를 뽑는 경우를 시험용 디스크로 확인한 다음에 켠다. `ReOpenFile`이 실제 장치에서 되는지도 모른다. 안 되면 불량 섹터 하나에 복제가 ‘응답하지
않는다’며 멈춘다.

## 다음 순서

[ROADMAP](ROADMAP.md) 순서를 따른다. 두 운영체제의 전체 시험은 v0.5.0에서 통과했다([Linux](../TEST_REPORT.md), [Windows](VERIFICATION.md)).

## 집 PC에서만 할 수 있는 일

합치기 전에 필요하던 네 가지(전체 시험, ZIP 다시 만들어 열기, 전용 창의 CSV 단추, 메모리 시험)는 2026-12-23에 끝났다.

**정식 배포 전에 필요하다**

1. Windows 10, 다른 PC, WebView2나 C++ 런타임이 없는 PC에서 실행
2. 인터넷에서 내려받은 뒤의 경고 화면, 코드 서명
3. 파일 찾기 창 클릭, 화면 낭독기, 125%·150% 배율의 실제 모니터

**장비가 있어야 한다**

4. 실제 USB와 디스크 읽기, SMART 조회, 분석 중에 장치를 뽑는 경우. **쓰기 방지 장치와 지워도 되는 시험용 디스크로만** 한다.
5. LVM, LUKS, RAID를 쓰는 실제 Linux PC에서 원본과 같은 디스크로 저장을 거부하는지 확인. 이번에는 btrfs와 ext4만 실제로 마운트해 보았고
   나머지는 만든 장치 정보로 시험했다.
6. 실제 자료가 든 10 GB 이상 이미지, 하루 이상 연속 실행
7. Ubuntu 22.04 VM에서 `fetch-tools.sh`로 받은 엔진으로 `scripts/test.sh`. 이번 Linux 시험은 Ubuntu 24.04의 시스템 엔진으로 했다.

## 알아 두면 좋은 것

- 시험 폴더 이름에는 한글과 공백을 넣는다. 공백 없는 폴더에서는 드러나지 않는 문제가 있었다.
- 자동 시험용 복사본에 인터넷 표시(`Zone.Identifier`)를 붙이지 않는다. 실행할 때마다 사람이 눌러야 하는 경고가 뜬다.
- 실제 드라이브로 시험하지 않는다. 실습 이미지는 `python -m dfc lab build`로 만든다.

## 2027-01-01 · v0.7.0 Windows 시험 실패 인계

[초안 PR #7](https://github.com/hacknyang-back/Data-Recovery-and-Digital-Forensics-Center-DFC/pull/7)의 `feature/loupe-academy`, `5e3351a` 기준이다. [Ubuntu 로컬 기록](../TEST_REPORT.md)은 653 통과·126 건너뜀이며 Windows 전용 85건을 제외했다. 같은 커밋의 [Linux Actions](https://github.com/hacknyang-back/Data-Recovery-and-Digital-Forensics-Center-DFC/actions/runs/52988054525)는 성공했다.

[Windows 2025 전체 시험 로그](https://github.com/hacknyang-back/Data-Recovery-and-Digital-Forensics-Center-DFC/actions/runs/52988054503/job/164063430054)에서 pytest 630 통과, 1 실패, 43 건너뜀, 경고 2건으로 종료 코드 1을 확인했다. 최초이자 유일한 실패는 `backend/tests/test_artifacts.py:21`의 `test_dataset_directory_is_isolated`다. 오류는 `AssertionError: assert WindowsPath(…) == WindowsPath(…)`이며 경로는 생략했다. 실제값에는 8.3 짧은 디렉터리명이, 기대값에는 긴 이름이 쓰였다.

`backend/tests/conftest.py`는 `os.path.abspath`로 시험 자료 경로를 지정하고 `backend/dfc/datasets.py`의 `root()`는 이 문자열을 Path로 반환한다. 반면 `backend/dfc/config.py`의 DATA_DIR과 명시적 표본의 기대값에는 `resolve()`가 적용된다. 경로 정규화 방식이 달라 등식이 실패했다. 이 로그만으로 격리 이탈이나 실제 파일 접근을 판정할 수 없다.

후속 작업은 시험 설정과 단언의 정규화 기준을 맞추는 것이다. 격리 Windows에서 짧은 이름·긴 이름과 명시적 합성 표본 경로를 각각 점검하고, 의도적으로 다른 폴더는 계속 거부되는지 확인한다. backend에서 `python -m pytest tests/test_artifacts.py::test_dataset_directory_is_isolated -q` 후 저장소 루트에서 `scripts/windows/test.ps1`을 실행한다. 이번에는 로그와 코드만 대조했다. 수정 및 Windows 재시험 전까지 발행을 보류한다.
