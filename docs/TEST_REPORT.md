# Test report — 2026-12-23 (v0.3.2, v0.3.1)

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
