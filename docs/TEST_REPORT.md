# Test report — 2026-12-22 (v0.3.1)

> Windows development build (0.3.1-windows-dev2, not released): results are in [windows/VERIFICATION.md](windows/VERIFICATION.md).
> The shared code of that branch on Linux: next section. Everything after that section describes v0.3.1.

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
