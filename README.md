# HackNyang DFC · Loupe · 루페

**디스크 이미지에서 삭제 흔적을 찾고 복구 결과를 검산합니다.**

[다운로드 v0.7.0](https://github.com/hacknyang-back/Data-Recovery-and-Digital-Forensics-Center-DFC/releases/tag/v0.7.0)　·　Windows x64 · Ubuntu　·　[English](README.en.md)

**빠른 시작**　Windows 실행 ZIP을 새 폴더에 풀고 HackNyang DFC.exe를 실행합니다. Ubuntu는 압축을 풀고 scripts/install.sh와 scripts/run.sh를 순서대로 사용합니다.

18단원 중 한 실습을 골라 완전 복구와 부분 복구를 구분하고 보고서와 대조하세요.

<p align="center"><img src="https://raw.githubusercontent.com/hacknyang-back/Data-Recovery-and-Digital-Forensics-Center-DFC/1f682a42646f5f21043d7ca4a102383d34197aff2493914737ae9f1c3b8b719e/docs/screenshots/academy-lesson.webp" width="620" alt="HackNyang DFC · Loupe · 루페 — 디스크 이미지에서 삭제 흔적을 찾고 복구 결과를 검산합니다."></p>

<details>
<summary><strong>설치 파일과 SHA-256</strong></summary>

#### [v0.7.0](https://github.com/hacknyang-back/Data-Recovery-and-Digital-Forensics-Center-DFC/releases/tag/v0.7.0) · 2027-01-01 UTC

- [dfc-loupe-v0.7.0.tar.gz](https://github.com/hacknyang-back/Data-Recovery-and-Digital-Forensics-Center-DFC/releases/download/v0.7.0/dfc-loupe-v0.7.0.tar.gz)  
  SHA-256 `87c1c32e65fbd97c6d62485cca109b54fd272841af86f481fe84cb02a08e0935`
- [HackNyang-DFC-0.7.0-windows-x64-engine-sources.zip](https://github.com/hacknyang-back/Data-Recovery-and-Digital-Forensics-Center-DFC/releases/download/v0.7.0/HackNyang-DFC-0.7.0-windows-x64-engine-sources.zip) · 엔진 소스만  
  SHA-256 `b48807a65fc053e89ecd26b16e7b0aab7b8f46b191cca8f45ae24e348bafe1ba`
- [HackNyang-DFC-0.7.0-windows-x64.zip](https://github.com/hacknyang-back/Data-Recovery-and-Digital-Forensics-Center-DFC/releases/download/v0.7.0/HackNyang-DFC-0.7.0-windows-x64.zip)  
  SHA-256 `6778e922094f7e0e351ccda567c4f9dd0ad61c5c0d85d5a3c362f0e1a2f4a52f`

[dfc-loupe-v0.7.0.tar.gz.sha256](https://github.com/hacknyang-back/Data-Recovery-and-Digital-Forensics-Center-DFC/releases/download/v0.7.0/dfc-loupe-v0.7.0.tar.gz.sha256) · [SHA256SUMS-v0.7.0.txt](https://github.com/hacknyang-back/Data-Recovery-and-Digital-Forensics-Center-DFC/releases/download/v0.7.0/SHA256SUMS-v0.7.0.txt) · [SHA256SUMS.txt](https://github.com/hacknyang-back/Data-Recovery-and-Digital-Forensics-Center-DFC/releases/download/v0.7.0/SHA256SUMS.txt)

실행 전 받은 파일의 SHA-256을 위 값과 대조하세요.

</details>

<details>
<summary><strong>검증 결과와 한계 · 개발 기록</strong></summary>

Windows 안전 회귀 690건 통과·39건 제외. 합성 이력 3천 건의 작업공간 서버 처리 중앙값은 198.65→1.97ms였습니다. 실물 디스크의 복구율은 확인하지 않았습니다.

[설치·사용](https://github.com/hacknyang-back/Data-Recovery-and-Digital-Forensics-Center-DFC/blob/1f682a42646f5f21043d7ca4a102383d34197aff2493914737ae9f1c3b8b719e/README.md) · [검증](https://github.com/hacknyang-back/Data-Recovery-and-Digital-Forensics-Center-DFC/blob/1f682a42646f5f21043d7ca4a102383d34197aff2493914737ae9f1c3b8b719e/docs/TEST_REPORT.md) · [개발 기록](https://github.com/hacknyang-back/Data-Recovery-and-Digital-Forensics-Center-DFC/blob/1f682a42646f5f21043d7ca4a102383d34197aff2493914737ae9f1c3b8b719e/CHANGELOG.md) · [계획·남은 검증](https://github.com/hacknyang-back/Data-Recovery-and-Digital-Forensics-Center-DFC/blob/1f682a42646f5f21043d7ca4a102383d34197aff2493914737ae9f1c3b8b719e/docs/ROADMAP.md)

</details>

---

> **기본 브랜치의 상세 기록 · 이전 버전 예제가 포함돼 있습니다. v0.7.0 설치에는 위 다운로드와 발행판 안내를 사용하세요.**

<div align="center">
  <img src="docs/screenshots/banner.webp" alt="HackNyang DFC 배너. 돋보기를 든 고양이 마스코트 루페와 Data Recovery & Digital Forensics Center 제목, 그리고 Learning Center와 Visual Lab 화면이 겹쳐 있다.">
  <p>
    <a href="https://github.com/hacknyang-back/Data-Recovery-and-Digital-Forensics-Center-DFC/releases/tag/v0.7.0"><img src="https://img.shields.io/badge/release-v0.7.0-F2B233" alt="릴리스 v0.7.0"></a>
    <a href="LICENSE"><img src="https://img.shields.io/badge/license-Apache--2.0-F2B233" alt="라이선스 Apache-2.0"></a>
    <img src="https://img.shields.io/badge/Ubuntu-24.04_%2F_22.04-E95420?logo=ubuntu&logoColor=white" alt="Ubuntu 24.04 / 22.04">
    <img src="https://img.shields.io/badge/Python-3.12+-3776AB?logo=python&logoColor=white" alt="Python 3.12 이상">
    <img src="https://img.shields.io/badge/FastAPI-React_%2B_Vite-009688?logo=fastapi&logoColor=white" alt="FastAPI와 React + Vite">
    <img src="https://img.shields.io/badge/한국어_%2F_English-디자인_4가지_×_Light_%2F_Dark-F2B233" alt="한국어와 영어, 디자인 네 가지와 라이트·다크 테마">
    <img src="https://img.shields.io/badge/evidence-read--only-5B6B7C" alt="증거는 읽기 전용">
    <img src="https://img.shields.io/badge/bind-127.0.0.1%3A8760-555" alt="기본 주소 127.0.0.1:8760">
  </p>
  <p><a href="#무엇을-하나요">소개</a> · <a href="#v070-루페-아카데미">v0.7.0</a> · <a href="#화면-둘러보기">화면 둘러보기</a> · <a href="#원본-보호와-사용-범위">원본 보호</a> · <a href="#빠른-시작">빠른 시작</a> · <a href="#기능-전체-목록">기능 전체 목록</a> · <a href="#검증-결과와-한계">검증</a> · <a href="#개발-진행도와-로드맵">로드맵</a></p>
</div>

## 무엇을 하나요

HackNyang DFC는 디스크 이미지 복구, 디지털 포렌식 분석, 실습을 한 작업공간에서 제공하는 Ubuntu·Windows용 로컬 도구입니다. 사건을 만들고 증거를 등록한 뒤 해시와 분석 엔진 정보를 확인하고, 결과를 타임라인과 보고서로 정리합니다. 마스코트 **루페**가 Easy Center와 각 화면의 안내를 맡고, 인터페이스와 학습 콘텐츠는 한국어와 영어를 모두 지원합니다.

<table>
  <tr>
    <td width="50%" valign="top">
      <h3>🔒 원본은 건드리지 않습니다</h3>
      증거는 읽기 전용으로 열고, 복구 데이터와 이미징 결과는 원본이 아닌 별도 경로에 씁니다. 손실 파티션은 메모리 오버레이로만 미리 확인합니다. 상단 바의 <b>읽기 전용 · 원본 보호</b> 표시가 모든 화면에 남아 있습니다.
    </td>
    <td width="50%" valign="top">
      <h3>🔍 복구와 분석을 한곳에서</h3>
      RAW·E01 이미지의 파티션과 파일시스템 탐색, FAT·NTFS·ext4 삭제 파일 분석, 시그니처 카빙, Windows·Linux·브라우저·메모리·PCAP 아티팩트 분석을 사건 단위로 묶어 다룹니다.
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <h3>🎓 원리부터 실습까지</h3>
      개념 지도로 원리를 배우고, Visual Lab에서 직접 조작해 보고, 정답이 있는 실습 이미지로 복구한 뒤, 사건 시나리오와 역량 평가로 마무리하는 학습 흐름이 들어 있습니다.
    </td>
    <td width="50%" valign="top">
      <h3>🏷️ 상태를 솔직하게 표시합니다</h3>
      모든 화면 제목 옆에 <b>검증됨</b>, <b>구현</b>, <b>시뮬레이션</b> 중 하나가 붙습니다. 시뮬레이션은 "실제 디스크 아님"으로 표시하고, 설치되지 않은 엔진은 <b>엔진 상태</b>에서 설치 방법과 함께 보여 줍니다.
    </td>
  </tr>
</table>

## v0.7.0: 루페 아카데미

> [!IMPORTANT]
> **실제 물리 디스크로는 시험하지 못했습니다.** 이미지 파일과 루프 장치로만 시험했습니다. **학생과 함께 과정을 해 보지도 못했습니다.** Linux 파일과 Windows ZIP은 [v0.7.0 릴리스](https://github.com/hacknyang-back/Data-Recovery-and-Digital-Forensics-Center-DFC/releases/tag/v0.7.0)에 있습니다.

포렌식을 처음 배우는 사람이 **차례대로 끝까지 갈 수 있는 과정**을 더했습니다. 왼쪽 메뉴 맨 위의 **루페 아카데미**에서 큰 버튼 하나를 누르면 시작합니다.

[![05단원의 앞부분. 디렉터리 항목의 바이트를 눌러 이름, 크기, 시작 클러스터를 읽는 화면](docs/screenshots/academy-lesson.webp)](docs/screenshots/academy-lesson.webp)

| 틀리면 다시 볼 자리를 알려 줍니다 | 끝내면 루페가 수료 휘장을 답니다 |
| --- | --- |
| [![08단원의 문제 B에서 틀린 답을 고르자 답 대신 다시 볼 자리를 알려 주는 화면](docs/screenshots/academy-check.webp)](docs/screenshots/academy-check.webp) | [![18단원을 마친 화면. 루페가 병장 모자를 쓰고 수료 휘장을 달았다](docs/screenshots/academy-finish.webp)](docs/screenshots/academy-finish.webp) |

- **18단원.** 자료와 추정을 구분하는 데서 시작해 FAT, NTFS, ext4, 복구, Windows와 Linux의 흔적, 네트워크를 거쳐, 다른 사람이 다시 확인할 수 있는 보고서로 끝납니다. 이병에서 병장까지 올라갑니다.
- **화면의 값은 모두 실습 이미지에서 읽었습니다.** 시험이 이미지를 다시 만들어 견줍니다.
- **잠기는 것은 단원뿐입니다.** 분석 도구, 실습, 조사 사건은 처음부터 모두 열려 있습니다.
- **조사 사건이 셋이 됐습니다.** 답이 “이 자료로는 모른다”인 질문도 있습니다.
- **가르치던 것 가운데 틀린 것을 고쳤습니다.** 받은 자료를 보냈다고 가르치던 조사가 있었습니다. 어떻게 찾고 무엇과 견줘 고쳤는지 [가르치는 글도 틀린다](docs/LESSONS_v0.7.0.md)에 적었습니다.

가르치는 분은 [수업 안내](docs/academy/TEACHER_GUIDE.md)와 [활동지](docs/academy/WORKSHEET.md)를 보세요. 다른 제품에 같은 과정을 만들려면 [공통 규격](docs/ACADEMY_CONTRACT.md)이 있습니다.

## v0.6.0에서 바뀐 것

만든 8 GiB 이미지로 Windows PC 한 대에서 쟀습니다.

- **파티션 찾기가 36초에서 6초로, 카빙이 58초에서 15초로** 줄었습니다. 언어를 바꾸지 않고 읽는 법과 찾는 법을 고쳤습니다.
- **더 정확합니다.** 미리보기가 든 사진과 ZIP 안의 ZIP을 중간에서 자르지 않습니다. 읽히지 않는 섹터가 있어도 끝까지 확인하고, 못 본 곳을 말합니다.
- **반쪽 결과를 구별합니다.** 도중에 실패하거나 꺼진 카빙의 결과에는 "완성되지 않음" 표시가 남습니다.

어떻게 재고, 고치고, 골랐는지는 [재고, 고치고, 겨룬 이야기](docs/PERFORMANCE_v0.6.0.md)에 있습니다. v0.5.2에서는 [남아 있던 약점](docs/SECURITY_LESSONS.md#v052-적어-두었던-약점)을 고쳤습니다.

## v0.5.0에서 바뀐 것

- **디자인이 네 가지가 됐습니다.** 클래식, 엠버, 아레나, 한 화면 가운데 사이드 메뉴 맨 아래에서 고릅니다. 처음에는 전과 가장 가까운 클래식으로 열리고, 전에 고른 설정은 그대로입니다.
- **전체를 보안 점검했습니다.** Linux에서는 접근 시각을 남기지 않는 방법으로 증거를 열고, 외부 엔진이 증거에 쓸 수 없게 가두었습니다. 그래도 실제 매체에서는 쓰기 방지 장치나 읽기 전용 연결이 먼저입니다. 조작된 증거와 다른 계정의 접속도 막았습니다. 여러 파일로 나뉜 증거는 이제 모든 파일의 해시를 확인합니다. **약점마다 어떻게 생겼고 어떻게 막았는지는 [보안 기록](docs/SECURITY_LESSONS.md)에 있습니다.**
- **라이선스를 정했습니다.** [Apache-2.0](LICENSE)입니다. 누구나 쓰고, 고치고, 나눌 수 있습니다.
- v0.3.1부터 v0.4.0까지의 사건과 진행 기록을 그대로 엽니다. **v0.4.0을 쓰고 있다면 업데이트하세요.** Linux에서는 `scripts/install.sh`를 다시 실행해야 합니다. 달라진 동작은 [CHANGELOG](CHANGELOG.md)에 있습니다.

## v0.4.0에서 바뀐 것

따로 고쳐 온 Ubuntu판 v0.3.2와 Windows 개발판을 하나의 코드로 합쳤습니다. 긴 한글 파일 이름 복구, 상한과 시간대 가정의 표시, 큰 사건의 속도처럼 Windows판에서 고친 것이 Ubuntu판에도 들어왔습니다. 합치면서 한쪽에만 있던 수정을 모두 대조했습니다. [무엇이 어디에 있는지](docs/MERGE_0.4.0.md) · [갈라진 두 판을 합칠 때 배운 것](docs/LESSONS_v0.4.0.md)

## v0.3.2에서 바뀐 것

> [!WARNING]
> **v0.3.1을 쓰고 있다면 업데이트하세요.** 원본 디스크에 결과를 쓰거나, 덜 읽힌 디스크 복제본을 정상으로 보고할 수 있던 결함을 고쳤습니다. v0.3.1의 ‘DFC 이미저’로 고장 나는 디스크를 복제한 적이 있으면 [복제본을 다시 확인하세요](docs/DEFECTS_v0.3.2.md#v031을-쓰던-사람이-확인할-것).

> [!IMPORTANT]
> **실제 물리 디스크로는 시험하지 못했습니다.** 이미지 파일과 루프 장치로 시험했습니다. USB 장치와 실제 LVM·LUKS·RAID에서도 확인하지 못했습니다.

v0.3.2는 v0.3.1에 있던 원본 보호, 디스크 복제, 손상 파일 처리의 결함 31건을 고친 Linux용 릴리스입니다. 새 기능은 없습니다.

- **원본과 같은 디스크에 저장하지 않습니다.** btrfs, LVM, 암호화 볼륨, RAID, 루프 장치 아래의 실제 디스크까지 확인하고, 알 수 없으면 거부합니다. 등록한 다른 증거와 내 파일도 덮어쓰지 않습니다.
- **복제본을 정직하게 보고합니다.** 덜 읽힌 곳, 바뀐 디스크, 저장 디스크가 잃은 데이터, 도중에 뽑힌 원본을 알아채고 알립니다. 끝난 복제본은 등록할 때의 해시와 비교합니다. 남은 한계는 [여기](docs/DEFECTS_v0.3.2.md#알고-있는-한계)에 있습니다.
- **손상된 자료도 끝까지 읽습니다.** 잘린 이미지, 깨진 폴더나 파일이 있어도 나머지를 처리하고, 못 읽은 것은 ‘완료 · 빠진 항목 N’으로 보여 줍니다.

**배우고 싶다면** [결함 31건으로 배우는 디스크 포렌식](docs/LESSONS_v0.3.2.md)을 읽어 보세요. 결함마다 어떻게 찾았고, 무엇이 문제였고, 어떻게 고쳤는지와 따라 해 볼 실습이 있습니다. 목록과 심각도는 [DEFECTS_v0.3.2](docs/DEFECTS_v0.3.2.md)에 있습니다.

### v0.3.1에서 바뀐 것

v0.3.1은 결함 수정과 안정화 릴리스입니다. 새 기능은 없고, 교육 채점 방식·루페 마스코트·앰버 브랜드는 그대로입니다. 자세한 목록은 [CHANGELOG](CHANGELOG.md)에 있습니다.

- **결과를 솔직하게 표시합니다.** 증거를 읽지 못한 재검증은 ‘해시 일치’가 아니라 ‘확인 못 함’으로, 멈추지 못한 작업은 ‘취소됨’이 아니라 ‘완료’로 보입니다. 중지 버튼은 실제로 멈출 수 있는 작업에만 있습니다.
- **엔진이 실제로 동작합니다.** `scripts/fetch-tools.sh`로 받은 TShark로 네트워크 분석이 되고, 긴 경로에서도 TestDisk 교차 확인이 됩니다. 실패하면 이유가 화면에 남습니다.
- **같은 작업이 두 번 돌지 않습니다.** 두 번 누르거나 재개하면 실행 중인 작업을 돌려줍니다. 잘못된 입력에는 이유가 붙은 오류를 돌려줍니다.
- **결과 미리보기는 사건 폴더 안의 결과만 엽니다.** 타임라인 내보내기는 잘리지 않습니다.
- **작업 진행 조회가 줄었습니다.** 실행 중 조회가 절반으로 줄고 숨긴 탭에서는 멈춥니다. 대신 공통 디자인 토큰이 들어가 번들(gzip)이 JS 1.4 kB·CSS 1.9 kB 커지고 첫 화면 요청이 17개에서 19개로 늘었습니다. 첫 화면 시간은 차이가 측정 잡음 범위였습니다.
- **HackNyang 공통 디자인(HSF 1.0.0)을 적용했습니다.** Classic·Ember × 라이트·다크 네 모드를 사이드 메뉴 하단에서 고릅니다. 적용 범위는 [디자인 시스템](docs/DESIGN.md)에 있습니다.

## 화면 둘러보기

> 아래 화면은 v0.3.0을 실행해 촬영했습니다. v0.3.1에서는 사이드 메뉴와 표면 색이 고른 디자인 모드를 따릅니다(맨 아래 네 모드 화면은 v0.3.1). 사건과 증거가 열려 있어야 내용이 보이는 분석 화면(디스크 탐색기, 삭제 파일 복구, 카빙, Hex, 타임라인 등)은 이번 촬영에서 제외했습니다.

### Visual Lab: 직접 조작하는 시뮬레이션

FAT 할당, 해시의 눈사태 효과, 손상 디스크 이미징 전략을 브라우저 안에서 단계별로 조작합니다. 화면마다 <code>시뮬레이션 · 실제 디스크 아님</code> 표시가 붙어 실제 분석 결과와 구분됩니다.

[![FAT 파일 생성·삭제·덮어쓰기 실험실. 세 파일을 만든 뒤 클러스터 맵, FAT 체인, 디렉터리 엔트리가 함께 바뀐 모습](docs/screenshots/visual-fat.webp)](docs/screenshots/visual-fat.webp)

| 1비트 변경과 해시 | 손상 디스크 이미징 전략 |
| --- | --- |
| [![입력 1비트를 뒤집자 SHA-256 출력 비트의 약 절반이 바뀐 것을 보여 주는 해시 시뮬레이션](docs/screenshots/visual-hash.webp)](docs/screenshots/visual-hash.webp) | [![1단계 빠른 복사와 2단계 섹터 재시도를 블록 맵 색으로 보여 주는 이미징 시뮬레이션](docs/screenshots/visual-imaging.webp)](docs/screenshots/visual-imaging.webp) |

### Practice Lab: 정답이 있는 실제 이미지

난이도별 실습은 실제 디스크 이미지를 만들어 사건으로 열고, 결과를 자동 채점합니다. 각 실습은 상황 이해 → 도구로 풀기 → 결과 검증 → 설명하기 순서로 진행됩니다.

| 실습 목록 | 실습 단계 |
| --- | --- |
| [![삭제 파일, 덮어쓰기, 파티션, 카빙, 불량 섹터 실습 카드가 난이도와 함께 놓인 Practice Lab](docs/screenshots/practice.webp)](docs/screenshots/practice.webp) | [![방금 지운 파일 되살리기 실습의 네 단계와 이어서 볼 개념 목록](docs/screenshots/practice-step.webp)](docs/screenshots/practice-step.webp) |

### Learning · Easy Center: 원리와 안내

Learning Center는 입문에서 심화까지 개념을 지도로 잇고, 각 개념에서 관련 실험실과 실습으로 바로 이동합니다. Easy Center에서는 루페가 대상 선택부터 확인까지 여섯 단계로 실제 복구를 안내합니다.

| 개념: FAT 파일시스템 구조 | Easy Center |
| --- | --- |
| [![FAT 파일시스템 구조 개념 설명과 루페의 말풍선, 이어서 볼 실험실·실습 링크](docs/screenshots/concept.webp)](docs/screenshots/concept.webp) | [![실수로 지운 사진 되살리기를 여섯 단계로 안내하는 Easy Center와 마스코트 루페](docs/screenshots/easy.webp)](docs/screenshots/easy.webp) |

### Investigation Lab · Skill Assessment: 사건으로 마무리

| 사건 시나리오 | 역량 평가 |
| --- | --- |
| [![반납된 USB와 외부 통신 기록 시나리오의 사건 개요, 증거 보드, 통신 기록 발췌, 조사 질문](docs/screenshots/investigation.webp)](docs/screenshots/investigation.webp) | [![FAT 삭제, 부분 복구, 카빙 결과에 관한 객관식과 서술형 문항이 있는 Skill Assessment](docs/screenshots/assessment.webp)](docs/screenshots/assessment.webp) |

### 어디서나 찾고, 엔진을 확인하고

**Ctrl K** 명령 팔레트로 기능, 개념, 실습을 함께 검색합니다. 엔진 상태 화면은 각 엔진의 사용 가능 여부, 버전 또는 설치 방법, 라이선스와 통합 방식, 해당 엔진을 쓰는 기능을 보여 줍니다.

| 명령 팔레트 | 엔진 상태 |
| --- | --- |
| [![카빙을 검색해 파일 카빙 기능, 개념, 실습이 함께 나온 명령 팔레트](docs/screenshots/palette.webp)](docs/screenshots/palette.webp) | [![The Sleuth Kit, libewf, Volatility 3 등 사용 가능한 엔진과 설치 안내가 표시된 미설치 엔진 목록](docs/screenshots/engines.webp)](docs/screenshots/engines.webp) |

### 한국어 / English · 디자인 네 가지 · Light / Dark

모든 화면은 한국어와 영어를 전환할 수 있습니다. 디자인(클래식, 엠버, 아레나, 한 화면)과 테마(라이트, 다크)를 조합해 고를 수 있습니다. 아레나와 한 화면은 v0.5.0에서 더했고, 아래 그림에는 아직 없습니다. 처음 열면 Classic과 시스템 테마를 씁니다. Classic 라이트에서는 v0.3.0의 어두운 사이드 메뉴 대신 밝은 사이드 메뉴가 보이고, 어두운 레일은 Ember에서 볼 수 있습니다. 블록 맵이나 개념 지도처럼 데이터를 보여 주는 "렌즈" 패널은 모든 모드에서 어두운 배경을 유지합니다.

![v0.3.1의 같은 사건 작업공간 화면을 네 모드로 보여 주는 2×2 화면. 왼쪽 위 Classic 라이트, 오른쪽 위 Classic 다크, 왼쪽 아래 Ember 라이트(어두운 사이드 레일), 오른쪽 아래 Ember 다크. 주 버튼은 모두 앰버](docs/screenshots/modes.webp)

v0.3.0에서 촬영한 한국어 라이트 / 영어 다크 화면:

![같은 Learning Center 화면을 대각선으로 나누어 왼쪽은 한국어 라이트 테마, 오른쪽은 영어 다크 테마로 보여 주는 화면](docs/screenshots/themes.webp)

## 원본 보호와 사용 범위

- 증거는 읽기 전용으로 열고, 복구 데이터와 이미징 결과는 별도 경로에 기록합니다. 출력 경로가 원본 장치 위에 있거나 어느 디스크인지 알 수 없으면 거부합니다. DFC의 데이터 폴더(`data/`)도 원본과 다른 디스크에 두세요.
- 실제 매체를 다룰 때에는 하드웨어 쓰기 방지 장치를 사용하고, 검증한 작업 복제본에서 분석하세요. 결과는 전용 대상 디스크나 별도 디렉터리에 저장하세요.
- DFC는 한 사람이 자기 PC에서 쓰는 도구입니다. 비밀번호 대신 접속한 계정(Linux)이나 켤 때마다 새로 만드는 열쇠(Windows 프로그램)로 확인합니다. 일반 사용자 권한으로 실행하고, 포트 포워딩과 공용 네트워크 노출을 피하세요.
- 선택 엔진이 설치되어 있어야 관련 기능을 사용할 수 있습니다. 실제 물리 장치, 10 GB 이상 이미지, Linux 메모리 분석은 아직 확인하지 못했습니다.

## 빠른 시작

Python 3.12 이상과 Node.js 22.12 이상 또는 20.19 이상인 20.x, npm이 필요합니다. 아래 명령은 기본 Python이 3.12인 Ubuntu 24.04 기준입니다. Ubuntu 22.04에서는 [설치 가이드](docs/ADMIN_INSTALL.md)에 따라 DFC 전용 Python 3.12를 지정하세요.

```bash
sudo apt-get update
sudo apt-get install -y git ca-certificates python3 python3-venv python3-dev build-essential

git clone --branch v0.7.0 https://github.com/hacknyang-back/Data-Recovery-and-Digital-Forensics-Center-DFC.git
cd Data-Recovery-and-Digital-Forensics-Center-DFC
./scripts/install.sh
./scripts/run.sh
```

브라우저에서 **http://127.0.0.1:8760** 을 엽니다. 실제 증거 없이 시작하려면 **Practice Lab**에서 FAT 실습을 고르세요. **엔진 상태**에서 선택 기능의 사용 가능 여부를 확인할 수 있습니다.

| 할 일 | 방법 |
| --- | --- |
| 시작 | `./scripts/run.sh` |
| 종료 | 서버를 실행한 터미널에서 **Ctrl+C** |
| 포트·저장소 변경 | `DFC_PORT=8761 DFC_DATA_DIR="$PWD/data" ./scripts/run.sh` |
| 선택 엔진 (사용자 영역) | `./scripts/fetch-tools.sh` — TestDisk·PhotoRec·ddrescue·TSK·ExifTool·TShark 등을 `./tools/root`에 풉니다(Ubuntu 22.04 패키지). 시스템 설치는 [설치 가이드](docs/ADMIN_INSTALL.md) |
| 회귀 테스트·복구 정확도 측정 | `./scripts/test.sh` |

### 업데이트

서버를 끄고 `data/`를 백업한 뒤, 설치한 폴더에서 새 버전 태그로 옮기고 설치 스크립트를 다시 실행합니다. 사건과 결과는 `data/`에 그대로 남습니다. 버전마다 확인할 점은 [CHANGELOG](CHANGELOG.md)에 있습니다.

```bash
git fetch --tags
git checkout <새 버전 태그>
./scripts/install.sh
./scripts/run.sh
```

기본 데이터 디렉터리 `./data`에는 사건 DB, 증거 경로, 실습 이미지, 결과물이 저장됩니다. 접근 권한을 제한하고 별도로 백업하세요. 보고서와 내보내기에는 사건 정보, 증거 경로, 분석 결과가 들어갈 수 있습니다.

## Windows판

**Windows v0.7.0**은 18단원 교육과정과 공통 복구 등급을 지원합니다. [개발판 실행 방법](docs/windows/BUILD.md)과 [Windows 시험 기록](docs/windows/VERIFICATION.md)을 먼저 확인하세요. 파일 목록에서 경로·크기·수정 시각으로 정렬할 수 있고, 복구 결과의 저장 건수와 구조 검사 통과 건수를 따로 표시합니다. 일부만 읽힌 복구 파일은 `partial_`로 시작합니다. 원본과 완전히 일치하는지는 알고 있는 원본 바이트나 SHA-256으로 확인하세요.

사건 작업공간에서 작업은 최신순으로 50개씩 열립니다. 감사 탭에서는 최근 200건을 확인하고 **보고서 → JSON 내보내기**에서 전체 기록을 저장할 수 있습니다. 내보낸 파일에 증거 경로와 분석가 메모가 들어가므로 공유 전에 내용을 확인하세요.

> [v0.7.0 릴리스](https://github.com/hacknyang-back/Data-Recovery-and-Digital-Forensics-Center-DFC/releases/tag/v0.7.0)에서 `HackNyang-DFC-0.7.0-windows-x64.zip`을 받습니다. 풀기 전에 `SHA256SUMS.txt`로 체크섬을 확인하세요. **코드 서명이 없어** 내려받아 실행하면 게시자를 확인할 수 없다는 경고가 뜹니다.

Linux판과 같은 코드로 만든 Windows 10/11 x64용 포터블판입니다. 화면과 분석 기능, 교육 콘텐츠는 Ubuntu판과 같고 이름 옆에 `WIN` 표시가 붙습니다. Windows 11 PC 한 대에서만 시험했습니다. **실제 디스크와 USB 분석은 꺼 두었고** RAW·E01 이미지 파일로 분석합니다. foremost, Plaso, bulk_extractor는 Windows에서 쓸 수 없습니다. 메모리의 프로세스 분석에 쓰는 Volatility 3는 라이선스를 읽고 [따로 받습니다](docs/windows/INSTALLATION.md).

[만드는 방법](docs/windows/BUILD.md) · [설치와 사용](docs/windows/INSTALLATION.md) · [엔진 호환표](docs/windows/ENGINE_COMPATIBILITY.md) · [시험 결과와 한계](docs/windows/VERIFICATION.md) · [로드맵](docs/windows/ROADMAP.md) · [작업 정리](docs/windows/WORKLOG-2026-12-23.md)

## 기능 전체 목록

| 영역 | 할 수 있는 작업 |
| --- | --- |
| 사건과 증거 | 사건별 증거 등록, MD5·SHA-1·SHA-256 계산 및 재검증, 인수인계 기록과 메모, 타임라인 탐색, HTML·JSON·CSV 내보내기 |
| 데이터 복구 | RAW·E01 이미지의 파티션·파일시스템·섹터 탐색, FAT·NTFS·ext4 실습 이미지의 삭제 파일 분석, 복구 가능성 등급과 근거 표시, 시그니처 카빙 |
| 디스크 이미징 | RAW 복제와 불량 섹터 기록, 손실 파티션의 읽기 전용 미리보기, 선택 엔진을 통한 ddrescue·E01 작업 |
| 포렌식 | Windows EVTX·레지스트리·LNK·Prefetch, Linux 인증·계정·저널, 브라우저 기록과 EXIF, PCAP과 메모리 분석 |
| 교육 | 루페 아카데미(18단원 과정), Learning Center, Easy Center, Visual Lab 시뮬레이션, Practice Lab 실습 이미지, Investigation Lab 시나리오, Skill Assessment |

각 기능의 검증 범위와 결과는 [테스트 보고서](docs/TEST_REPORT.md)에 정리되어 있습니다.

## 검증 결과와 한계

v0.7.0의 전체 시험은 GitHub Actions의 새 Ubuntu 24.04와 22.04에서 각각 **662 통과, 실패 0**(root 시험 207 통과), 새 Windows Server 2025에서 **626 통과, 43 건너뜀, 실패 0**입니다. Windows의 건너뜀 가운데 15개는 공개 표본을 받지 않아서입니다. 과정은 프로그램이 처음부터 끝까지 눌러 확인했고, 학생과는 해 보지 못했습니다. 아래 표는 v0.5.0의 검증(2026-12-25)입니다. 자세한 내용은 [테스트 보고서](docs/TEST_REPORT.md)와 [Windows판 시험 결과](docs/windows/VERIFICATION.md)에 있습니다.

| 검사 | 결과 |
| --- | --- |
| 전체 시험, 새로 받은 Ubuntu 24.04 (GitHub Actions) | pytest **484 통과, 실패 0**, 107 건너뜀 |
| 전체 시험, 새로 받은 Ubuntu 22.04 (GitHub Actions) | pytest **484 통과, 실패 0**, 107 건너뜀 |
| 루프 장치·다른 계정 시험, root | 두 판 모두 **187 통과, 실패 0**, 2 건너뜀 |
| 전체 시험, Windows 11 | pytest **478 통과, 실패 0**, 28 건너뜀. 타입 검사와 복구 정확도 통과 |
| 증거 원본 | 두 운영체제 모두 작업 앞뒤의 해시가 같음. 공개 표본 17개도 시험 앞뒤가 같음 |
| 업데이트 | 발행한 v0.4.0 프로그램이 만든 사건 2개(작업 38개, 증거 8개)를 그대로 엶 |
| 네 디자인 | Edge에서 라이트와 다크, 휴대폰 폭까지 눈으로 확인. 화면 25개를 여덟 가지 모습으로 여는 자동 시험 통과 |

아래는 합치기 전 v0.3.2의 검증(2026-12-23, 클라우드 컨테이너)입니다.

| 검사 | 결과 |
| --- | --- |
| 전체 시험, Ubuntu 24.04 | pytest **244 통과, 실패 0**, 21 건너뜀(19개는 root로 따로 돌려 통과, 2개는 표본 없음), 타입 검사와 복구 정확도 통과 |
| 전체 시험, Ubuntu 22.04 컨테이너 | `fetch-tools.sh` 엔진: **244 통과, 실패 0**. 시스템 엔진: 243 통과, **실패 1**(실습 이미지가 만들 때마다 조금 달라지는 문제, v0.3.1도 같음) |
| 새 회귀 시험 | 187개. 이 가운데 161개는 v0.3.1에서 통과하지 못함 |
| 업데이트 | v0.3.1에서 올리기와 v0.3.1로 되돌리기에서 사건, 메모, 타임라인, 증거 해시가 그대로 |
| 독립 재검토 | 네 번. 앞의 세 번에서 나온 문제를 고쳤고, 네 번째에서 릴리스를 막는 문제 없음 |

**확인하지 않은 것.** 학생이 과정을 하는 모습, 실제 물리 디스크와 USB 장치, 실제 LVM·LUKS·RAID(흉내 낸 장치 정보로만 확인), Ubuntu 22.04의 커널 5.15(6.8 이상에서만 확인), 실제 데이터 10 GB 이상 이미지, Windows 10과 다른 Windows PC, Firefox와 Safari, 화면 낭독기. 사용자 영역 TestDisk는 E01을 읽지 못하며 그 이유를 화면에 보여 줍니다. 실제 매체는 쓰기 방지 장치와 검증한 복제본으로 다루세요.

## 개발 진행도와 로드맵

화면 제목 옆 상태 칩과 [프로젝트 현황](docs/PROJECT_STATUS.md)은 시험으로 서로 맞춰집니다.

| 구분 | 검증됨 | 구현 | 시뮬레이션 |
| --- | --- | --- | --- |
| 전문 기능 16개 | 16 | — | — |
| 교육 센터 7개 | 3 (Practice, Easy, Investigation) | 3 (루페 아카데미, Learning, Assessment) | 1 (Visual Lab, 이미지 내보내기는 검증) |

다음 순서(확정된 일정은 아닙니다). 전체 계획은 [로드맵](docs/ROADMAP.md)에, 지금까지 한 일은 [개발 기록](docs/DEVLOG.md)에 있습니다.
1. 실제 물리 디스크와 USB, 실제 LVM·LUKS·RAID에서 복제와 원본 보호 확인
2. 깨끗한 Windows 10과 11에서 확인, Windows판 코드 서명 정하기
3. 알고 있는 결함: NTFS 파티션이 두 개인 이미지의 같은 이름 파일, 잘린 PCAP
4. 10 GB 이상 이미지 성능 시험
5. 학생이 과정을 해 보는 것을 관찰하고 막힌 곳 고치기
6. 해시 세트·YARA, Hex 책갈피

## 라이선스

[Apache License 2.0](LICENSE)입니다. 누구나 무료로 쓰고, 고치고, 나눠 줄 수 있습니다. 나눠 줄 때는 `LICENSE`와 [NOTICE](NOTICE)를 함께 넣고, 고친 파일에는 고쳤다고 적어 주세요. 함께 쓰는 엔진, 글꼴, 공통 틀은 자기 라이선스를 그대로 따릅니다([NOTICE](NOTICE), [엔진 및 라이선스](docs/ENGINES.md)). HackNyang 이름과 고양이 그림은 이 라이선스에 들어 있지 않습니다([이름과 그림](BRAND.md)).

<div align="center">
  <br>
  <a href="docs/LESSONS_v0.7.0.md">가르치는 글도 틀린다</a> · <a href="docs/SECURITY_LESSONS.md">보안 기록</a> · <a href="docs/PERFORMANCE_v0.6.0.md">재고, 고치고, 겨룬 이야기</a> · <a href="docs/LESSONS_v0.3.2.md">결함으로 배우기</a> · <a href="docs/LESSONS_v0.4.0.md">두 판 합치기</a> · <a href="docs/ROADMAP.md">로드맵</a> · <a href="docs/DEVLOG.md">개발 기록</a> · <a href="docs/TEST_REPORT.md">테스트 보고서</a> · <a href="docs/ENGINES.md">엔진 및 라이선스</a> · <a href="docs/ARCHITECTURE.md">아키텍처</a> · <a href="docs/DESIGN.md">디자인 시스템</a> · <a href="CHANGELOG.md">변경 이력</a>
  <br><br>
  <sub>by HackNyang</sub>
</div>
