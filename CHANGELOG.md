# Changelog

## 0.7.0 — 2027-01-01 (루페 아카데미와 Windows 신뢰성 개선)

### 장시간 사건 처리와 기록 보존

- 아카데미에서 저장과 새로고침이 겹치면 17단원 소감과 보고서 초안이 빈칸으로 표시되던 문제를 수정했습니다. 다른 탭의 데이터나 학습 내용을 브라우저 저장소에 복사하지 않고 이번 탭의 저장 완료 여부를 확인합니다.

- 외부 기록 폴더를 탐색하거나 동기화하지 않고 DFC만 발행하는 [선택 사항](docs/windows/BUILD.md)을 추가했습니다. 기존 발행 검사는 유지합니다.

- 사건을 열 때 증거와 요약을 먼저 가져옵니다. 작업은 최신순으로 50개씩 조회합니다. 이전 작업을 보던 중 새 작업이 생겨도 같은 번호를 중복해서 읽지 않습니다.
- 보고서는 이력 전체에서 작업마다 결과를 다시 조회하지 않습니다. 누락 사유와 시간 해석 가정은 그대로 남기고, 결과 변경 시 요약을 무효화합니다. 작업자가 끝날 때 SQLite 연결을 닫습니다.
- JSON 내보내기에 최근 감사 기록 200개만 담기던 결함을 고쳤습니다. 전체 작업, 분석가 메모, 감사 기록, 타임라인을 하나의 읽기 시점에서 내보냅니다. 내보낸 파일에는 사건 경로와 분석 정보가 포함되므로 접근 권한을 관리하세요.
- 3,000건 합성 이력에서 작업공간 서버 처리 중앙값은 198.65 → 1.97ms, HTML 보고서는 211.19 → 88.39ms였습니다. 장시간 복구 응답의 편차와 잔류 메모리는 [검증 결과](docs/windows/VERIFICATION.md)에 기록했습니다.

### 2027-01-01 Windows 후속 검산

- `dfc accuracy`에서 내용과 등급을 같은 정답 파일에 대조합니다. 서로 다른 폴더의 `COPY.BIN` 두 개가 정답표 순서에 따라 잘못 채점되던 문제를 고쳤습니다.
- 파티션, 슬롯 또는 inode, 경로와 FAT 짧은 이름을 확인합니다. 모호하거나 재사용된 항목은 따로 보고하고 미대응 출력에 완전 복구 점수를 주지 않습니다. 파일 수와 고유 해시 수를 분리했습니다.
- 실제 FAT16 두 파티션, FAT32 긴 이름, NTFS 삭제 후 레코드 재사용을 포함한 회귀시험을 추가했습니다. [정답별 검산 결과](docs/TEST_REPORT.md)와 [Windows 실행 기록](docs/windows/VERIFICATION.md)에 시험 범위를 정리했습니다.
- 안정성 측정 도구에 백엔드와 Chromium을 계속 유지하는 `DFC_TEST_CONTINUOUS=1` 모드를 추가했습니다.

### 2027-01-01 Windows 신뢰성 개선

- 짧은 경로와 긴 경로를 같은 기준으로 확인합니다. 기본 시험은 공유 표본과 호스트 저널을 읽지 않습니다.
- 파티션마다 추출 사본을 분리합니다. 도중에 읽기가 끝난 복구물은 `partial_` 사본으로 분리하고, 읽힌 양을 표시합니다. 추출 사본은 읽기가 끝까지 성공해야 등록됩니다. 짧은 쓰기와 동명 파일 충돌 시 기존 자료를 보존합니다.
- 가상환경에서 작업 시간 제한이 만료되면 실제 분석기 프로세스를 종료합니다. 임시 파일 잠금 오류가 원래 원인을 가리는 문제를 고쳤습니다.
- 블록 지도를 그릴 때 한 번만 디렉터리를 순회합니다. 파일 검사기는 앞 256바이트만 요청하고, 20MiB를 넘는 파일의 부분 내보내기에 범위를 표시합니다.
- 삭제 파일 복구에 진행 표시와 중지를 더했습니다. 저장과 형식 검사를 구분하고 긴 결과 목록은 보이는 행 위주로 그립니다. 좁은 화면의 경로 열과 WebKit 표 높이를 고쳤습니다.
- 아카데미는 여러 창에서 바꾼 진도를 순서대로 병합합니다. 손상된 기록은 덮어쓰지 않고 어느 기록인지 알려 줍니다.
- [검증 결과](docs/windows/VERIFICATION.md)와 [개발용 폴더 빌드](docs/windows/BUILD.md)를 기록했습니다.

### 기존 교육 기능

처음 배우는 사람이 차례대로 끝까지 갈 수 있는 과정 **루페 아카데미**를 더했습니다. v0.3.1부터 v0.6.0까지의 사건, 작업 결과, 학습 기록, 화면 설정을 그대로 엽니다. **실제 물리 디스크로는 시험하지 못했습니다. 학생과 함께 해 보지도 못했습니다.**

**새 과정**
- 18단원입니다. 자료와 추정 구분하기에서 시작해 파티션, FAT, NTFS, ext4, 복구, Windows와 Linux의 흔적, 네트워크, 타임라인을 거쳐 보고서로 끝납니다. 한국어와 영어로 같은 내용입니다.
- 단원마다 예상하고, 표본에서 직접 확인하고, 두 문제(18단원은 셋과 보고서)를 풉니다. 틀리면 답이 아니라 다시 볼 자리를 알려 줍니다. 답을 봤으면 다른 문제로 다시 확인합니다.
- 단계를 마치면 이병, 일병, 상병, 병장이 되고, 끝내면 루페가 수료 휘장을 답니다. 계급 장식은 숨길 수 있습니다.
- **잠기는 것은 단원뿐입니다.** 진도가 0이어도 분석 도구, 실습, 조사 사건은 모두 열립니다.
- 화면에 나오는 숫자와 바이트는 실습 이미지에서 읽은 값입니다. 시험이 이미지를 다시 만들어 견줍니다.
- 내 보고서: 17단원에서 쓰고 18단원에서 제출합니다. 자동으로 보는 것과 사람이 읽어야 하는 것을 나눠 적습니다. 인쇄할 수 있습니다.
- 강사용 자료: [수업 안내](docs/academy/TEACHER_GUIDE.md), [활동지](docs/academy/WORKSHEET.md), [관찰 기록지](docs/academy/OBSERVATION.md).

**조사 사건**
- Windows 사용자의 문서 흔적, Linux 서버의 계정과 접속 기록을 더해 셋이 됐습니다. 모두 화면에 보이는 것만으로 풀 수 있는지 시험합니다.
- 새 실습 3개: FAT32의 긴 이름, NTFS와 ext4의 삭제 파일.

**고친 교육 내용** ([어떻게 찾았고 무엇과 견줬는지](docs/LESSONS_v0.7.0.md))
- ‘내부자 유출’ 조사가 **받은 자료를 보낸 것이라고** 가르쳤습니다. 이제 “이 자료로는 확인되지 않는다”가 정답입니다. 전에 받은 점수는 지우지 않고 ‘이전 판’으로 표시합니다.
- FAT에 삭제 시각이 있는 것처럼 물은 것, 해시를 지문에 견준 것, FAT의 시각과 TRIM 뒤의 값을 단정한 것을 고쳤습니다.
- 객관식의 정답이 모두 두 번째였습니다. 이제 보기의 순서를 섞습니다. 채점 방식은 그대로입니다.

**달라진 것**
- 처음 받는 양이 990 KB에서 809 KB로 줄었습니다. 단원이 100개여도 첫 화면이 받는 양은 같습니다([잰 값](docs/PERFORMANCE_v0.7.0.md)).
- ext4 실습 이미지는 어느 운영체제에서 만들어도 inode와 블록의 번호가 같습니다. 전에 만든 것은 지우지 않고, 새 이미지는 `-v2`가 붙은 이름으로 만듭니다.

**업데이트하는 방법:** Linux에서는 새 태그로 옮긴 뒤 `scripts/install.sh`를 다시 실행합니다. Windows에서는 새 ZIP을 새 폴더에 풉니다. 자료 폴더는 그대로 쓰입니다. 과정은 첫 단원부터 시작합니다. 전에 푼 실습과 평가로 단원을 건너뛰지 않습니다.

## 0.6.0 — 2026-12-27 (같은 답을 더 빨리)
파티션 찾기와 카빙을 다시 만들고, 화면이 쓰는 메모리를 줄였습니다. v0.3.1부터 v0.5.2까지의 사건, 작업 결과, 화면 설정을 그대로 엽니다. 어떻게 재고 골랐는지는 [재고, 고치고, 겨룬 이야기](docs/PERFORMANCE_v0.6.0.md)에 있습니다. **실제 물리 디스크로는 시험하지 못했습니다.**

**더 빨리** (Windows PC 한 대에서 만든 이미지로 잰 값)
- 파티션 찾기: 8 GiB에서 36초 → 6초. 거의 디스크에서 읽는 시간만 남았습니다. 이제 진행률이 보이고 도중에 멈출 수 있습니다.
- 카빙: 8 GiB에서 파일 저장까지 58초 → 15초.
- 파일 5,000개를 카빙한 화면의 메모리가 크게 줄었습니다. 보이는 사진만 그리고, 떠난 화면의 결과를 놓아줍니다. 창을 내리면 브라우저의 메모리를 돌려줍니다(Windows).

**더 정확히** (만들 때 적어 둔 정답 목록과 견주어 찾은 v0.5.2의 결함)
- 섬네일이 든 JPEG, 움직이는 GIF, ZIP 안에 ZIP이 든 파일이 중간에서 잘려 나왔습니다. 이제 파일의 구조를 따라가 끝을 찾습니다.
- 읽히지 않는 섹터가 하나만 있어도 카빙과 파티션 찾기가 통째로 실패했습니다. 이제 그곳만 빼고 끝까지 하고, 확인하지 못한 곳을 화면과 보고서에 적습니다.
- NTFS와 FAT32의 백업 부트 섹터를 별개의 파티션으로 보고했습니다. 이제 거기서 진짜 시작을 셈합니다. 앞이 지워지고 백업만 남은 파티션도 찾습니다.
- 홀수 섹터에서 시작하는 ext 파티션을 찾습니다. 슈퍼블록 사본 하나만 남은 후보는 신뢰도를 "낮음"으로 적습니다.
- 같은 파일이 여러 곳에 있으면 다른 위치도 적습니다.
- 프로그램 뒤에 붙은 ZIP(스스로 풀리는 파일)도 멀쩡한 ZIP으로 알아봅니다.
- 복구 화면에서 다른 증거를 고르면, 앞 증거에서 찾은 파티션 후보와 카빙 결과가 새 증거의 것처럼 남아 있었습니다. 이제 그 증거의 화면에서만 보입니다. 새 증거의 목록을 읽는 동안 앞 증거의 목록이 남아 있던 것도 고쳤습니다.
- 증거를 등록한 뒤 해시 계산이 0.3초보다 오래 걸리면, 계산이 끝나도 사건 화면에 `SHA-256 …`로 남아 있었습니다. 이제 해시 작업의 진행이 보이고, 끝나면 값이 나옵니다.
- Easy Center: 지워진 사진을 아직 읽는 중이거나 읽지 못했을 때 "지워진 사진이 보이지 않아요"라고 하던 것, 되살리기가 끝난 직후 확인 단계에서 "먼저 되살리기를 실행하세요"가 잠깐 나오던 것을 고쳤습니다.
- 끝난 작업의 카드가 12초 뒤 사라질 때, 그 사이에 시작한 다른 작업의 카드까지 함께 사라지던 것을 고쳤습니다.
- 저널에서 읽지 못한 곳이 있으면, 그 뒤의 기록으로 서비스의 마지막 상태를 정하지 않습니다.

**끝까지 했는지 알 수 있게**
- 작업 기록과 보고서에 찾은 엔진과 버전, 끝까지 했는지(`completed`), 확인하지 못한 곳이 남습니다.
- 카빙이 도중에 실패하거나 취소되거나 프로그램이 꺼지면, 그때까지 나온 파일 옆에 "완성되지 않음" 표시가 남습니다. 다시 하면 앞의 것을 따로 옮긴 뒤 새 폴더처럼 시작합니다. 전에는 앞의 반쪽 결과와 새 결과가 한 폴더에 섞였습니다.
- 결과가 저장 한도에 닿아 일부만 꺼냈으면 `completed`가 거짓이고, 폴더에 그렇다는 파일을 둡니다.
- DFC의 자료 폴더가 어느 디스크에 있는지 알 수 없으면, 증거를 등록할 때 그렇다고 알립니다.

**API**: `GET /api/cases/{id}`의 작업 결과에는 파일 목록 대신 파일 수(`n_files`)가 들어갑니다. 목록은 `GET /api/cases/{id}/files`와 `GET /api/jobs/{id}`에 있습니다.

**업데이트하는 방법:** Linux에서는 새 태그로 옮긴 뒤 `scripts/install.sh`를 다시 실행합니다. Windows에서는 새 ZIP을 새 폴더에 풉니다. 자료 폴더는 그대로 쓰입니다.

## 0.5.2 — 2026-12-27 (남아 있던 약점)
새 기능은 없습니다. v0.3.1부터 v0.5.1까지의 사건, 작업 결과, 화면 설정을 그대로 엽니다. 약점마다 이야기는 [보안 기록](docs/SECURITY_LESSONS.md#v052-적어-두었던-약점)에 있습니다. **실제 물리 디스크로는 시험하지 못했습니다.**

**조작된 증거**
- 저널의 값이 아주 많거나 길면 결과를 저장하지 못해 분석 전체가 실패했습니다. 이제 저장할 수 있는 만큼 보여 주고 빠진 것을 말합니다. 로그인 기록, 명령 기록, 예약 작업, 꾸러미 기록의 표도 같습니다.
- 네트워크 캡처를 통째로 메모리에 올리지 않고 흘려 읽습니다. 표마다 200,000줄까지입니다. 빠진 것은 네트워크 화면과 타임라인에 나옵니다.
- 레지스트리와 이벤트 로그(EVTX)는 따로 띄운 프로그램이 읽습니다. 30분, 메모리 4 GB를 넘으면 그것만 멈춥니다.
- 아티팩트와 타임라인 작업을 도중에 멈출 수 있습니다. 끝없이 깊은 폴더의 이름이 메모리를 채우지 않습니다.
- `smartctl`도 다른 외부 도구처럼 가두어 실행합니다(Linux).

**증거 읽기**
- 여러 파일로 나뉜 메모리 이미지의 모든 파일을 읽고, 모든 파일의 해시를 적습니다. 전에는 첫 파일만 읽었습니다. 전에 등록한 나뉜 메모리 이미지는 작업을 다시 실행하세요.
- 등록한 뒤에 같은 폴더에 생긴 조각 파일(`.002`, `E02`)을 증거의 일부로 읽지 않습니다. 어느 파일인지 말하고 멈춥니다.
- DFC가 풀지 못하는 가상 디스크(VMDK, VHDX, 동적 VHD, QCOW2, VDI)를 등록하면 그렇다고 말하고, raw로 바꾸는 방법을 알려 줍니다. 전에는 아무 말 없이 빈 디스크처럼 보였습니다.

**증거와 자료 보호**
- DFC의 자료 폴더가 증거 안에 있으면 증거로 받지 않습니다. 전에는 알리기만 했습니다.
- Windows에서 `dfc serve`는 열쇠가 든 주소로만 열립니다. 창으로 여는 프로그램은 전부터 그랬습니다.
- Windows 포터블 폴더의 `DFC-Data`는 켠 계정만 읽을 수 있게 합니다. Windows가 설치된 드라이브에 있을 때입니다.

**시험**
- Windows의 전체 시험도 GitHub Actions의 새 Windows에서 돕니다([작업 파일](.github/workflows/windows.yml)).

**업데이트하는 방법:** Linux에서는 새 태그로 옮긴 뒤 `scripts/install.sh`를 다시 실행합니다. Windows에서는 새 ZIP을 새 폴더에 풉니다. 자료 폴더는 그대로 쓰입니다.

## 0.5.1 — 2026-12-26 (루페의 그림)

마스코트 그림만 바꿨습니다. 기능, 화면의 구성, 자료 형식은 0.5.0과 같습니다.

- 루페를 HackNyang 홈페이지 루페 카드의 둥근 고양이 그림으로 바꿨습니다. 메뉴, 작업대, 말풍선, Easy Center, 결과 옆, Windows 프로그램 아이콘, README의 배너.
- 표정(훑는 중, 찾음, 실패, 생각)은 그림에 따로 없습니다. 결과는 전처럼 옆의 글이 알려 주고, "훑는 중"에는 그림이 살짝 기웁니다.
- 직접 그리던 SVG와 `make_icon.py`를 지웠습니다. 그림의 출처와 SHA-256은 [docs/brand/PROVENANCE.md](docs/brand/PROVENANCE.md).
- 화면 사진은 다시 찍지 않고 마스코트 자리만 바꿨습니다.

## 0.5.0 — 2026-12-25 (디자인 네 가지와 보안 점검)
디자인을 네 가지로 늘리고, 전체를 보안 점검해 찾은 것을 고쳤습니다. v0.3.1부터 v0.4.0까지의 사건, 작업 결과, 화면 설정을 그대로 엽니다. **실제 물리 디스크로는 시험하지 못했습니다.** 시험 결과는 Linux가 [테스트 보고서](docs/TEST_REPORT.md), Windows가 [Windows판 시험 결과](docs/windows/VERIFICATION.md)에 있습니다. 약점마다 어떻게 생겼고 어떻게 막았는지는 [보안 기록](docs/SECURITY_LESSONS.md)에 있습니다.

**업데이트하는 방법:** Linux에서는 새 태그로 옮긴 뒤 `scripts/install.sh`를 다시 실행합니다. Windows에서는 새 ZIP을 새 폴더에 풉니다. 자료 폴더는 그대로 쓰입니다.

**라이선스**
- DFC의 라이선스를 정했습니다. [Apache License 2.0](LICENSE)입니다. 누구나 쓰고, 고치고, 나눠 줄 수 있습니다. HackNyang 이름과 고양이 그림은 들어 있지 않습니다([이름과 그림](BRAND.md)). 다른 사람이 만든 부품은 자기 라이선스를 그대로 따릅니다([NOTICE](NOTICE)).

**디자인**
- HackNyang 공통 디자인을 1.0.0에서 1.3.0으로 올렸습니다. 클래식, 엠버, 아레나, 한 화면 가운데 고르고, 각각 라이트와 다크가 있습니다. 처음에는 전과 가장 가까운 클래식으로 열리고, 전에 고른 디자인, 밝기, 언어, 사건은 그대로 이어집니다.

**증거 보호**
- 접근 시각을 남기지 않는 방법으로 증거를 엽니다(Linux). 실제 매체에서는 여전히 쓰기 방지 장치나 읽기 전용 연결이 먼저입니다. 외부 엔진은 결과 폴더 말고는 쓸 수 없는 상태로 돌고(Linux), 도는 동안 아무도 증거를 쓰기로 열 수 없습니다(Windows).
- 여러 파일로 나뉜 증거(E01과 E02, .001과 .002, VMDK)는 모든 파일의 해시를 적고 확인합니다. 전에 등록한 증거는 첫 번째 확인 때 나머지 파일의 해시를 적습니다. 나뉜 이미지는 첫 파일만 복제되던 문제가 있어 다시 복제하지 않습니다. 그대로 분석하면 됩니다.
- 등록한 다른 증거 디스크, 증거 이미지를 연 폴더(nbd, FUSE)에 결과를 저장하지 않습니다. 증거가 된 실습 이미지는 다시 만들지 않습니다. 임시 사본은 언제나 DFC의 자료 폴더에 만듭니다.
- 증거가 쓰기 가능하게 연결돼 있거나 자료 폴더가 증거 디스크에 있으면, 등록할 때 알립니다.

**조작된 증거**
- 압축 폭탄, 끝없는 뷰, 크기를 속인 파일, 길수록 급하게 느려지는 찾기에 상한을 두었습니다. 상한에 걸리면 무엇이 빠졌는지 알립니다. 읽을 수 없는 파일 하나가 복구 전체를 끝내지 않습니다.
- CSV로 내보낸 증거의 이름이 표 계산 프로그램에서 수식이 되지 않습니다.
- PhotoRec이 500개 넘게 찾아도 모두 목록에 나오고, 시간이 다 되어 멈춰도 찾은 것은 남습니다.

**접속**
- 같은 PC의 다른 계정은 열 수 없습니다(Linux는 계정으로, Windows 프로그램은 전처럼 켤 때마다 만드는 열쇠로 확인). 다른 웹 페이지가 DFC에 일을 시킬 수 없습니다.
- **바뀐 점:** `DFC_HOST=0.0.0.0`은 받지 않습니다. 다른 PC에서 닿는 주소를 정확히 적으면, 켤 때마다 터미널에 나오는 열쇠가 든 주소로만 열립니다.
- **바뀐 점:** 자료 폴더 하나에 DFC 하나만 켜집니다.

**발행하기 전 마지막 검토에서 고친 것** ([이야기](docs/SECURITY_LESSONS.md#발행하기-전-마지막-검토에서-나온-것))
- 같은 PC의 다른 계정이 요청에 한 줄을 덧붙여 계정 확인을 지나갈 수 있던 것(Linux). 이 판을 만드는 동안에만 있던 문제입니다.
- 자료 폴더 안에 `tmp`라는 사용자의 폴더가 있으면 DFC를 켤 때 지워지던 것. **v0.4.0의 `dfc app`(Windows 프로그램 포함)에도 있던 문제입니다.** 이제 `.dfc-tmp`를 씁니다.
- 다 읽은 증거 파일이 한동안 닫히지 않던 것. 증거가 든 디스크를 바로 분리할 수 없었습니다. 이 판을 만드는 동안에만 있던 문제입니다.
- Windows에서 경로가 260자를 넘으면 나뉜 이미지의 첫 파일만 읽던 것
- Volatility를 한 번도 쓴 적 없는 Linux 계정에서 메모리 분석이 실패하던 것. 이 판을 만드는 동안에만 있던 문제입니다.

## 0.4.0 — 2026-12-25 (Linux판과 Windows판을 하나로)
따로 고쳐 온 Linux판 0.3.2와 Windows 개발판을 하나의 코드로 합쳤습니다. 두 운영체제가 같은 버전 번호를 씁니다. 전체 시험은 Windows 11 PC 한 대에서 378 통과, 실패 0([결과](docs/windows/VERIFICATION.md)), Ubuntu 22.04 한 대에서 360 통과, 실패 0입니다([결과](docs/TEST_REPORT.md)). **실제 물리 디스크로는 시험하지 못했습니다.** DFC 자체의 라이선스는 아직 정하지 않았고, Windows판에는 코드 서명이 없습니다. 데이터베이스 구조는 0.3.1, 0.3.2와 같아서 그 사건과 진행 기록을 그대로 엽니다. 무엇을 어떻게 합쳤는지는 [MERGE_0.4.0](docs/MERGE_0.4.0.md), 학생이 읽을 이야기는 [갈라진 두 판을 합치기](docs/LESSONS_v0.4.0.md)에 있습니다.

**합치면서 고친 것**
- Easy 마법사(공통): 확인이 필요한 복제본(해시가 다름, 일부만 비교함, 끝부분을 못 읽음)을 다음 단계의 증거로 자동 등록하지 않습니다. 등록한 증거에는 더 쓰지 않으므로, 전에는 원본을 다시 연결해도 그 복제본을 이어서 채울 수 없었습니다. 두 판을 합칠 때 생긴 문제입니다.
- 디스크 복제(Windows): 복제 도중 원본이 사라졌는지 확인할 때, 그리고 끝난 복제본의 해시를 구할 때 Windows가 메모리에 둔 내용이 아니라 디스크에서 읽습니다. 0.3.2가 Linux에서 고친 것(B10, B13)과 같은 보호입니다.
- 엔진(Windows, 치명): 이름에 `{1}`이나 `[1]`이 들어간 이미지를 ddrescue, E01, TestDisk로 다루면 엔진이 옆의 다른 파일을 열 수 있던 문제를 고쳤습니다. 다른 디스크를 복제하거나 저장 위치 옆의 증거를 덮어쓸 수 있었습니다. 배포한 적 없는 Windows 개발판에만 있던 문제입니다.
- 디스크 복제(공통): E01은 이미 복제본이므로 다시 복제하지 않습니다. 전에는 열 수 없는 `.dd`를 만들고 ‘원본과 해시 일치’로 알렸습니다. 못 읽은 곳이 있는 복제본은 ‘완료’ 대신 ‘완료 · 빠진 항목’으로 보이고, 새 파일로 다시 복제하는 단추가 나옵니다.
- 디스크 복제(공통): 등록한 증거와 진행 기록의 이름이 겹치면 거부합니다. Windows에서는 다른 프로그램이 잠근 원본을 불량으로 적지 않고 멈추며, 진행 기록이 반쪽만 남을 수 있던 길을 막았습니다.
- Windows 분석 화면(공통): v0.3.1 사건에 저장돼 있던 ‘읽지 못한 항목’의 내용을 다시 보여 줍니다. Windows판에는 개수만 보였습니다. 상한이 아닌 것까지 ‘상한’이라고 부르던 이름표도 ‘빠진 부분’으로 바로잡았습니다.
- 원본 보호(Windows, 높음): Windows에 연결해 둔 증거 이미지(VHD, VHDX 등) 안의 폴더를 저장 위치로 고르면 **증거 이미지 안에 결과가 저장될 수 있던 문제**를 고쳤습니다. 이제 폴더 뒤의 이미지 파일을 Windows에 물어 등록한 증거면 거부하고, 무엇이 뒤에 있는지 알 수 없는 디스크면 다른 폴더를 고르도록 안내합니다. 배포한 적 없는 Windows 개발판에만 남아 있던 문제입니다(Linux는 0.3.2의 A6에서 고침). [어떻게 찾고 고쳤나](docs/LESSONS_v0.4.0.md#9-결과가-증거-안에-저장될-수-있었습니다)
- 메모리(Windows): 포터블 ZIP에 Volatility 3를 넣지 않습니다. 필요한 사람이 라이선스를 읽고 `dfc.cmd volatility`로 따로 받습니다. 받기 전에는 프로세스 분석만 ‘준비 안 됨’으로 보이고, IOC 검색과 다른 기능은 그대로 됩니다.
- 이름(Windows): ‘Windows dev build’ 대신 ‘DFC 루페 0.4.0 (Windows)’로 표시합니다.
- 포장(Windows): 저장소가 사용자 폴더 안에 있어도 포터블 ZIP을 만들 수 있습니다.
- 소스 받기: 어느 PC에서 받아도 줄바꿈이 같습니다(`.gitattributes`). Windows의 기본 git 설정으로 받으면 엔진 빌드 스크립트와 패치가 깨졌습니다.

**Windows 개발판에서 온 것** (0.3.2와 겹치는 수정은 0.3.2에 적었습니다)
- Windows: Python·Node.js 설치 없이 실행하는 포터블 ZIP과 전용 창, 실행·정지·상태·시험·빌드 스크립트(`scripts/windows/`), 한글·공백·260자 넘는 경로, 장치 이름·정션·하드 링크·대체 스트림을 이용한 증거 덮어쓰기 차단. 이름 옆에 `WIN` 표시가 붙습니다. 실제 디스크 분석은 꺼 두었습니다.
- 분석(공통): 손상된 파일 하나 때문에 아티팩트 분석이나 사건 검색 전체가 실패하지 않습니다. 읽지 못한 항목과 상한에 걸린 항목의 수를 작업 상태, 사건 화면, 보고서에 표시합니다. 저장 공간 부족은 작업 실패로 끝납니다.
- 시간(공통): 시간대가 없는 기록(FAT, syslog, dpkg)을 어떻게 읽었는지 화면과 보고서에 표시합니다. 메모리 프로세스 시작 시각은 항상 UTC로 읽습니다. 1970년 이전 시각도 타임라인에 나옵니다.
- 메모리(공통): IP·URL·메일 주소는 200개까지 보여 주고, 더 있으면 전체 개수를 함께 표시합니다.
- 화면(공통): Easy 마법사의 ‘USB 구조’ 경로 상태와 Visual Lab TRIM 되감기 뒤 내보내기를 고쳤습니다. 긴 표는 스크롤한 만큼만 그립니다. Linux 분석의 무차별 대입 경고 아이콘이 화면을 덮을 만큼 크게 나오던 문제, 화면을 옮길 때 ‘작업할 사건을 고르세요’가 잠깐 보이던 문제를 고쳤습니다. 무차별 대입 주소가 많으면 로그인에 성공한 주소와 시도가 많은 주소를 먼저 5개 보여 줍니다.
- 정확성(공통): 무작위 데이터가 ext4 표시와 우연히 같을 때 파티션 스캔이 실패하던 문제를 고쳤습니다. 백업 슈퍼블록만 남아도 파일시스템의 실제 시작 위치를 계산합니다. 삭제된 파일의 내용이 전부 0이면 A 대신 B(지워졌거나 TRIM된 가능성)로 매깁니다. 복제본 비교는 읽지 못한 곳이 있으면 해시가 같아도 그 사실을 먼저 알립니다.
- 교육(공통): Visual Lab에서 내보낸 실습 이미지가 파일 이름에 맞는 실제 형식(JPG, PNG, PDF 등)으로 만들어져, 화면의 등급과 분석 결과의 등급이 같습니다. 채점 방식은 그대로입니다.
- 안정성(공통): 디스크가 가득 차서 작업이 끝난 상태를 저장하지 못하면 작업이 계속 ‘실행 중’으로 남던 문제를 고쳤습니다. 실패를 바로 보여 주고, 공간이 생기면 기록합니다. 타임라인을 다시 만들다 저장에 실패해도 이전 타임라인이 남습니다. 작업이 끝날 때마다 시스템 자원이 하나씩 남던 문제를 고쳤습니다.
- 원본 보호(Linux): `dfc app`이 만드는 파일은 본인만 읽을 수 있습니다.
- 손상 자료(공통): 중간에 잘린 이미지에서도 남은 파일을 보여 주고 복구합니다. 내용이 이미지 밖에 있으면 D, 일부만 있으면 B로 매깁니다. 이벤트 로그에서 빠진 기록의 수를 정확히 셉니다. 손상된 ext4에서 블록 맵이 끝나지 않던 문제를 고쳤습니다.
- 이름과 검색(공통): 긴 한글 파일 이름도 복구합니다(Linux). 사건 검색에서 `%`와 `_`를 글자 그대로 찾고, 이벤트가 200개를 넘으면 그렇다고 알립니다. 타임라인 CSV 단추가 화면을 글자로 바꾸지 않고 파일로 저장합니다.
- 디스크 복제(Windows): 복제를 멈춘 사이 원본 파일이 이름, 크기, 수정 시각이 같은 다른 파일로 바뀐 것을 알아채지 못하던 문제를 고쳤습니다.
- 실습 이미지(Linux): `gdisk` 없이 만들어지고, 시스템에 설치한 libfaketime을 찾아 언제 만들어도 같은 이미지가 됩니다.
- 상태 표시(공통): 자동 시험을 더해 미디어 복구, 타임라인, 보고서, 사건 작업공간, Easy, Investigation을 ‘검증’으로 바꿨습니다.
- 시험(Linux): 응답이 없는 디스크를 흉내 내는 root 시험이 커널 6.8에서는 오류 대신 0을 받아 실패하던 것을 고쳤습니다. 시험만 바뀌었고 DFC의 동작은 그대로입니다.
- 시험(공통): 시험이 끝나면 임시 자료를 스스로 지웁니다. 전에는 한 번 돌릴 때마다 수 GB가 남았습니다.
- 속도(공통): 사건을 열 때 분석 결과 전체를 매번 다시 받지 않습니다. 파일 2만 개와 로그 3만 줄이 있는 사건에서 화면이 뜨는 시간이 2.4~3.6초에서 1초 안쪽으로 줄었습니다.

## 0.3.2 — 2026-12-23 (Linux 결함 수정)
**v0.3.1을 쓰고 있으면 업데이트를 권합니다.** 원본 디스크에 쓰거나 틀린 복제본을 정상으로 보고할 수 있던 치명 결함 5건이 들어 있습니다.

v0.3.1에 있던 원본 보호, 디스크 복제, 손상 파일 처리 결함 31건을 고칩니다. 새 기능과 데이터베이스 구조 변경은 없습니다. 상황과 심각도는 [DEFECTS_v0.3.2](docs/DEFECTS_v0.3.2.md)에 있습니다. 학생이 읽을 수 있는 해설은 [LESSONS_v0.3.2](docs/LESSONS_v0.3.2.md)입니다. **실제 물리 디스크, USB, LVM, LUKS, RAID에서는 시험하지 못했습니다.**

**v0.3.1로 고장 나는 디스크를 DFC 이미저로 복제한 적이 있으면** 원본을 연결하고 같은 증거로 복제를 다시 시작해 확인하세요. 못 읽은 곳이 ‘확보’로 적혀 있을 수 있습니다(B1). 증거가 실제 디스크이면 이미징 화면이 아니라 Easy Center의 ‘디스크 이미지 안전하게 만들기’에서 합니다. 순서는 [DEFECTS_v0.3.2](docs/DEFECTS_v0.3.2.md)의 ‘v0.3.1을 쓰던 사람이 확인할 것’에 있습니다. ddrescue로 만든 복제본은 해당하지 않습니다. E01은 못 읽은 섹터를 알리지 않았으므로 `ewfinfo`로 확인하세요(B9).
- 원본 보호: btrfs·LVM·LUKS·RAID·루프 장치·overlay 아래의 실제 디스크까지 확인해, 원본과 같은 디스크에는 결과를 저장하지 않습니다(A1, 치명). 아티팩트 분석이 꺼낸 파일도 같습니다(A5, 치명). 마운트해 둔 증거 이미지 안에도 저장하지 않습니다(A6). 등록한 증거, DFC 데이터베이스, 사용자의 다른 파일을 덮어쓰지 않습니다(A2). TestDisk는 증거를 쓰기 가능으로 열 수 없습니다(A3, Linux 5.13 이상). 증거 자리에 놓인 링크는 따라가지 않습니다(A4).
- 디스크 복제의 정확성: 덜 읽힌 구역을 정상으로 적지 않습니다(B1, 치명). 다른 디스크의 복제본을 이어서 쓰거나 ‘완료’로 돌려주지 않습니다(B2, 치명). 디스크에 실제로 쓰인 것만 진행과 완료로 적습니다. DFC 이미저, GNU ddrescue, E01 모두 같습니다(B7, B10 치명). 복제 도중 원본의 연결이 끊어지면 남은 곳을 불량으로 적지 않고 멈추며, 다시 연결하면 이어서 합니다. 끝부분이 통째로 읽히지 않은 복제본은 그렇다고 알리고, 다시 시작했을 때 읽히면 이어서 합니다(B13). 한 파일에 두 작업이 동시에 쓰지 않습니다(B14). E01에서 읽지 못한 섹터를 알립니다(B9). ddrescue 복제본의 길이를 원본에 맞춥니다(B12).
- 디스크 복제가 멈췄을 때: 진행을 5초마다 저장합니다(B7). 복제본이 지워졌으면 다시 복제합니다(B3). 진행 기록이 망가졌으면 옛 복제본을 그대로 두고 새 이름으로 복제합니다(B6). 디스크가 가득 차면 실패를 바로 보이고, 공간을 비운 뒤 이어서 할 수 있습니다(B4, B5, B11).
- 손상 파일: 잘린 이미지, 손상된 폴더·파일·이벤트 로그가 있어도 나머지를 끝까지 처리하고, 빠진 것을 ‘완료 · 빠진 항목 N’과 보고서에 적습니다(C1–C4). 파티션 찾기, 블록 맵, 사건 검색이 손상된 데이터에서 실패하거나 끝나지 않던 문제를 고쳤습니다(C5, C8–C10). 다시 만들기에 실패해도 이전 타임라인이 남고, 반쪽만 저장된 파일을 증거로 등록하지 않습니다(C6, C7).
- 달라지는 동작
  - 저장 위치가 어느 디스크인지 알 수 없으면(예: ZFS, Docker 안) 실제 장치의 결과 저장을 거부합니다. 다른 디스크를 `DFC_DATA_DIR`로 지정하세요.
  - ddrescue 복제본의 이름은 `ev<번호>.ddrescue.dd`입니다. v0.3.1에서 만든 `ev<번호>.dd`는 그대로 두고, 끊긴 것은 그 파일에 이어서 씁니다.
  - 이어 쓸 수 없는 복제본은 지우거나 덮어쓰지 않습니다. 새 파일(`ev<번호>.dfc.dd`, `ev<번호>.dfc2.dd` 등)로 처음부터 복제하고, 남겨 둔 파일과 이유를 화면에 보입니다. 옛 파일만큼 공간이 더 듭니다.
  - v0.3.1에서 만든 복제본으로 다시 시작하면 먼저 복사한 부분 전체를 원본과 한 번 비교합니다. 그만큼 다시 읽습니다.
  - 다 읽은 복제본은 등록할 때의 해시와 비교해 ‘원본과 해시 일치’나 ‘원본과 해시 다름’을 보입니다. 이어서 한 복제본에 불량 섹터가 있어 비교할 수 없으면, 일부만 확인했다고 알립니다.
  - E01도 등록할 때의 MD5와 비교하고, 다르면 ‘확인 필요’로 알립니다.
  - 이어 하기를 거부하거나, 복제본의 해시가 다르거나, E01이 이미 있으면 ‘새 파일로 처음부터 복제’ 버튼이 나옵니다(B15). 옛 파일은 그대로 두고, 그 디스크를 다시 연결하면 그 파일에 이어서 합니다. 이 버튼과 복제본의 경고는 Easy Center에도 보입니다.
- 업데이트: 체크아웃을 옮기고 `./scripts/install.sh`를 다시 실행합니다. `data/`는 바뀌지 않습니다. 방법은 README의 ‘업데이트’에 있습니다.
- 문서: 결함 31건 해설([LESSONS_v0.3.2](docs/LESSONS_v0.3.2.md)), [로드맵](docs/ROADMAP.md), [개발 기록](docs/DEVLOG.md)을 더했습니다. 설치 가이드에 빠져 있던 `gdisk`와 최소 설치 이미지에 필요한 꾸러미를 적었습니다.
- 시험: 회귀 시험 187개를 더했습니다(`test_linux.py`, `test_interrupted.py`, `test_output_protection.py`, `test_partial_results.py`, `test_update_from_v031.py` 등). 독립 재검토를 네 번 했고, 앞의 세 번에서 나온 문제를 모두 고친 뒤 네 번째에서 릴리스를 막는 문제가 나오지 않았습니다. 결과는 [TEST_REPORT](docs/TEST_REPORT.md)에 있습니다.

## 0.3.1 — 2026-12-22 (결함 수정·안정화·HackNyang 공통셋 적용)
새 기능은 없습니다. 교육 채점 방식, 루페 마스코트, 앰버 브랜드는 그대로입니다. 실제 물리 장치와 Ubuntu 24.04에서는 확인하지 않았습니다([TEST_REPORT](docs/TEST_REPORT.md)).
- 무결성: 재검증에서 증거를 읽지 못하면 이전의 ‘해시 일치’를 지우고 ‘확인 못 함’으로 표시합니다(화면·HTML 보고서). 첫 해시 실패는 ‘해시 실패’로 보입니다. 연속성 기록에 실패를 남깁니다.
- 작업: 중지 버튼은 실제로 멈출 수 있는 작업(해시, DFC 카버, DFC 이미저)에만 보입니다. 해시는 중지하면 아무것도 기록하지 않습니다. 멈추지 못하고 끝난 작업은 ‘취소됨’이 아니라 ‘완료’입니다. 같은 작업을 두 번 누르면 실행 중인 작업을 돌려줍니다. 재개 뒤에도 화면이 진행 상태를 계속 갱신합니다.
- 엔진: 사용자 영역 TShark로 네트워크 분석이 동작합니다(`scripts/fetch-tools.sh`에 TShark 추가). 증거 경로가 길 때 TestDisk 교차 확인이 실패하던 문제를 고치고, 실패하면 화면에 그대로 보입니다.
- 입력: 폴더·읽기 권한 없는 파일·이름 없는 사건·없는 사건의 메모·없는 작업의 중지/재개가 설명 없는 500 대신 400/403/404/409와 이유를 돌려줍니다.
- 결과 정확성: 타임라인 CSV·JSON 내보내기가 5,000개에서 잘리지 않습니다. 화면은 20,000개를 넘으면 잘렸다고 알립니다. 타임라인 검색 결과가 없어도 검색창이 남습니다. 메모리 분석에서 pslist·psscan 중 하나가 실패하면 ‘숨김 프로세스’를 계산하지 않고 그렇다고 표시합니다. 브라우저 기록이 아닌 SQLite 파일이 브라우저 화면을 멈추게 하지 않습니다.
- 보호: 복구 결과 미리보기는 사건 폴더 안의 결과만 엽니다. 데이터 디렉터리의 다른 파일은 열리지 않습니다.
- 화면 상태: 다른 증거·파일의 결과를 읽지 못하면 이전 결과를 지우고 오류를 보입니다(같은 화면의 새로고침이 실패하면 결과를 오류와 함께 둡니다). 엔진 화면·조사 시나리오는 읽기 실패를 ‘불러오는 중’ 대신 오류로 보입니다.
- 가벼움: 작업 진행 조회를 작업당 하나로 합치고 숨긴 탭에서는 멈춥니다(실행 중 6초당 요청 24 → 12, 숨긴 탭 22 → 0).
- 디자인: HackNyang Shared Foundation 1.0.0 토큰을 적용했습니다(`frontend/src/vendor/hn`, `brand/hn-brand.css`). 네 모드(Ember·Classic × 밝게·어둡게)와 사이드 메뉴 하단의 디자인 전환이 생겼고, 처음 열면 Classic입니다. Classic 라이트의 사이드 메뉴는 밝은 색이고, v0.3.0의 어두운 레일은 Ember에 있습니다. 밝은 모드의 브랜드 표시(포커스 링, 선택 표시)는 대비 3:1을 넘도록 진한 앰버 `#B97F10`을 씁니다. 주 버튼은 DFC 앰버 그대로입니다. 루페·등급 색·렌즈 패널도 그대로이고, HSF 공통 셸(Ember 떠 있는 레일)은 도입하지 않았습니다. 엔진 화면의 1280 px 가로 넘침을 고쳤습니다.
- 설치: `scripts/fetch-tools.sh`가 TShark와 필요한 라이브러리를 함께 받습니다. README의 저장소 주소를 현재 이름으로 고쳤습니다.
- 시험: `tests/test_stability.py`(회귀 시험), `tests/test_status_sync.py`(화면 상태 칩 = PROJECT_STATUS). `scripts/test.sh`는 세 검사를 모두 돌리고 실패한 것을 알려 줍니다. TShark가 없으면 네트워크 시험은 건너뜁니다.

## 0.3.0 — 2026-12-06
- 공개 검수에서 이미징 대상과 맵 파일의 원본 경로·링크 검사를 보강하고, 로컬 HTTP 요청과 복구 파일 미리보기에 브라우저 보호를 추가했습니다.
- Pillow 13을 적용하고 설치 기준을 Python 3.12로 올렸습니다. Ubuntu 설치 가이드와 합성 실습 데이터로 촬영한 한국어 화면을 추가했습니다.
- 디스크 탐색기의 중간 너비 분할 패널과 디스크 탐색기·삭제 복구의 모바일 블록 맵이 가로로 넘치는 문제를 수정했습니다.
- Brand & design system (docs/DESIGN.md): DFC cat "루페" (HackNyang silhouette, slate tabby, loupe-lens visor with
  moods idle/scan/found/lost/think, amber evidence tag), DFC icon set, Pretendard + JetBrains Mono (bundled),
  amber/slate tokens, dark "lens" panels in both themes, evidence-tape read-only seal, hand-tuned light/dark.
- Shell: grouped sidebar with Easy/Learning tiles and honest status tags, breadcrumb, global case/evidence switcher,
  Ctrl+K palette (features, concepts, labs), Learn Mode, global job dock (progress, ETA, stop/resume).
- Recovery UX: Disk Lens (partition bar + block allocation map from `blkls`, file runs and grades, hover loupe,
  click-to-filter, zoom to used extent), three-pane Disk Explorer with inspector, Deleted Recovery with grade filters,
  meters and map highlight, partition ghosts with TestDisk agreement, carving engine choice + disk positions,
  media lightbox, imaging engine choice incl. E01 with ewfverify result, Hex jump chips.
- Forensics UX: Windows tabs (EVTX by event ID, Prefetch/LNK, Recycle Bin, $SI/$FN plot, derived evidence), Linux
  stats/brute-force cards/inferred-year markers, Memory process tree + IPv4 confidence toggle, Network bipartite
  graph filtering every table, Timeline swimlanes + brush + activity bursts, Evidence map + custody timeline.
- Education: concept map, lesson layout, Easy wizards guided by Loupe, Visual Lab challenges, Practice flow
  understand → practise → verify → **explain** (self-explanation graded by rubric, saved as case finding),
  Investigation case board with citation chips, Assessment radar.
- Verification: E01 (ewfacquire/ewfverify round trip + Plaso E01 vs fls), Prefetch/LNK vs Plaso, Deleted screen =
  engine = icat, block map = grades, syslog year from mtime, IPv4 confidence instead of dropping hits.
- Backend: `/blockmap` (+ start/end zoom, used_end), standalone `lnk`/`prefetch` evidence kinds, `/api/edu/practice/{id}/explain`,
  content API no longer exposes scenario answers or rubrics, index.html served no-cache.
- Bilingual learning content: concepts, glossary, practice, assessment, scenario, Visual Lab text and grading/triage
  feedback now come as {ko, en} (test keeps it that way); only grading keywords stay as matching patterns.
- Bilingual engine output: EVTX event meanings, $SI/$FN and Linux account flags, syslog-year assumptions and IOC
  reasons are {ko, en}; stored timeline text carries both ('Logon success (로그온 성공)') so search works in either.
- Analysis screens offer matching evidence from other cases when the current case has none; Memory flags results
  made before IP confidence scoring and asks for a re-run.
- Requirements changes: none.

## 0.2.0 — 2026-12-06
- Multi-FS labs: FAT32/GPT (mtools, sgdisk), NTFS (mkntfs + ntfscp + own MFT delete), ext4 (debugfs), all deterministic
  via libfaketime; new grade classes (resident, metadata_reused, carve_only, lost_fragmented). 12 lab recipes.
- User-level engines without sudo (`scripts/fetch-tools.sh` → `tools/root`): PhotoRec, TestDisk, ddrescue, smartctl,
  ExifTool, TSK CLI, foremost. Adapters with provenance; PhotoRec column in the accuracy report.
- Windows: EVTX, registry (regipy), LNK, Prefetch, `$I`, `$SI/$FN` timestomp detection, derived-evidence extraction.
- Linux: accounts, auth.log brute force/sudo/useradd, cron/systemd persistence, shell history, dpkg, own systemd
  journal parser (identical to journalctl on real journals).
- Browser & metadata: Chrome/Firefox history and downloads, EXIF/GPS, OOXML, PDF; ExifTool side by side.
- Memory: Volatility 3 adapter (separate process), process tree, pslist/psscan diff, IOC scan.
- Public datasets fetched on demand with pinned SHA-256 and license records (regipy, python-evtx, Digital Corpora M57).
- UI: Memory, Windows, Linux, Browser & Metadata pages replace the planned placeholders; timeline shows all sources.
- Docs: ADMIN_INSTALL.md (sudo commands for an administrator).
- Requirements changes: none.

## 0.1.0 — 2026-12-06
- Core: TSK disk layer (raw/E01/device read-only), recoverability grading A–D with reasons, recovery with output
  safety guard, signature carver, lost-partition scanner + overlay preview, ddrescue-style imager with resumable map,
  jobs with provenance, case/evidence/chain of custody/audit, timeline, case search, HTML/JSON/CSV reports, TShark network.
- Lab Image Factory: deterministic FAT16 images + answer manifests (6 recipes), scenario PCAP generator, accuracy CLI.
- Education: content graph (11 concepts, 22 terms, 3 visual labs, 5 practice tasks, 1 scenario, 10 assessment items,
  3 Easy wizards), manifest grading, progress + weakness recommendations.
- UI: React workbench with all 16 areas + 6 centers, Learn Mode, Ctrl+K palette, ko/en, light/dark.
- Requirements changes: none (REQUIREMENTS.md is verbatim).
