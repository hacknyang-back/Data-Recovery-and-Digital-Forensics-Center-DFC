# 로드맵

v0.7.0(2026-12-31) 기준입니다. 순서는 위험이 큰 것부터 정했고 **확정된 일정은 아닙니다.** 지금 되는 것은 [프로젝트 현황](PROJECT_STATUS.md)에, 지금까지 한 일은 [개발 기록](DEVLOG.md)에 있습니다.

## 0. 끝난 것

| 버전 | 무엇을 | 더 읽기 |
| --- | --- | --- |
| v0.1.0 – v0.3.0 | 복구와 분석의 핵심, 교육 센터, 한국어와 영어 | [개발 기록](DEVLOG.md) |
| v0.3.1, v0.3.2 | 원본 보호와 복제의 결함 고치기 | [결함 31건으로 배우기](LESSONS_v0.3.2.md) |
| v0.4.0 | Linux판과 Windows판을 하나의 코드로 | [두 판 합치기](LESSONS_v0.4.0.md) |
| [v0.5.0](https://github.com/hacknyang-back/Data-Recovery-and-Digital-Forensics-Center-DFC/releases/tag/v0.5.0) | 디자인 네 가지, 전체 보안 점검, Apache-2.0 라이선스, 우분투 두 판의 자동 시험, 발행 문 | [보안 기록](SECURITY_LESSONS.md) |
| [v0.5.1](https://github.com/hacknyang-back/Data-Recovery-and-Digital-Forensics-Center-DFC/releases/tag/v0.5.1) | 루페의 그림을 홈페이지 카드의 고양이로 | [CHANGELOG](../CHANGELOG.md) |
| [v0.5.2](https://github.com/hacknyang-back/Data-Recovery-and-Digital-Forensics-Center-DFC/releases/tag/v0.5.2) | 점검 뒤에 남겨 둔 약점, Windows의 자동 시험 | [보안 기록](SECURITY_LESSONS.md#v052-적어-두었던-약점) |
| [v0.6.0](https://github.com/hacknyang-back/Data-Recovery-and-Digital-Forensics-Center-DFC/releases/tag/v0.6.0) | 파티션 찾기와 카빙을 다시 만들어 더 빠르고 정확하게, 화면 메모리 줄이기 | [재고, 고치고, 겨룬 이야기](PERFORMANCE_v0.6.0.md) |
| [v0.7.0](https://github.com/hacknyang-back/Data-Recovery-and-Digital-Forensics-Center-DFC/releases/tag/v0.7.0) | 18단원 과정 ‘루페 아카데미’, 조사 사건 셋, 강사용 자료, 틀린 교육 내용 고치기 | [가르치는 글도 틀린다](LESSONS_v0.7.0.md), [과정의 설계표](ACADEMY_MATRIX.md) |

## 1. 그다음: 실제 장비에서 확인

v0.7.0도 이미지 파일과 루프 장치로만 시험했습니다. **실제 물리 디스크로는 한 번도 시험하지 못했습니다.** 복제와 원본 보호는 이 도구에서 가장 중요한 부분이므로 새 기능보다 먼저 확인합니다.

| 확인할 것 | 왜 | 필요한 것 |
| --- | --- | --- |
| 정상 USB와 하드디스크의 복제 | 복제본의 SHA-256이 다른 도구의 결과와 같은지 | 잃어도 되는 디스크, 쓰기 방지 장치 |
| 불량 섹터가 있는 디스크의 복제 | 불량을 만난 커널과 디스크가 실제로 어떻게 답하는지, 얼마나 걸리는지(B1) | 이미 고장 나기 시작한 디스크 |
| 복제 도중 원본 USB 뽑기 | 뽑힌 것을 알아채고, 다시 꽂으면 이어서 하는지(B13) | 잃어도 되는 USB |
| 저장 디스크가 가득 차거나 뽑힐 때 | ‘완료’로 잘못 보고하지 않는지(B4, B10) | 저장용 USB |
| 복제 도중 PC 전원 끄기 | 이어서 한 복제본이 원본과 같은지(B7) | 꺼도 되는 PC |
| 실제 LVM, LUKS, RAID | 저장 위치 아래의 디스크를 바르게 찾는지(A1). 지금은 흉내 낸 장치 정보로만 확인 | device-mapper가 있는 Linux |
| Ubuntu 22.04의 커널 5.15 | 22.04 시험은 커널 6.18(컨테이너)과 6.8에서 했음. 커널마다 고장 난 장치에 답하는 방식이 달랐음 | 22.04를 설치한 PC나 VM |
| 진짜 PC의 Ubuntu 24.04에 설치 | 설치 가이드만 보고 끝까지 되는지. 새로 받은 24.04와 22.04의 설치와 전체 시험은 GitHub Actions에서 통과 | 새 VM이나 PC |

원본으로 쓰는 디스크에는 쓰지 않습니다. 쓰기 방지 장치를 거쳐 연결하고, 시험 전과 후의 해시를 DFC가 아닌 도구로 비교합니다.

## 2. 알고 있는 결함

| 결함 | 상태 |
| --- | --- |
| 이전 판에서 이름과 MFT 번호가 같은 NTFS 파일의 추출 사본이 파티션 사이에서 혼동됨 | 개발판은 파티션 오프셋을 구분함. 기존 사본은 그대로 보존하므로 원본 파티션과 다시 대조할 것 |
| 잘린 PCAP은 네트워크 분석 전체가 실패(이유는 화면에 나옴) | 수정 없음 |

v0.3.2에 남아 있던 긴 한글 파일 이름, 내용이 모두 0인 파일의 등급, 상한과 시간대 표시, Easy ‘USB 구조’의 단계, Visual Lab TRIM 되감기, `gdisk` 문제는 v0.4.0에서 고쳤습니다.

나머지는 [DEFECTS_v0.3.2의 ‘넣지 않은 것’](DEFECTS_v0.3.2.md#넣지-않은-것)에 있습니다. 복제에 남은 한계는 [DEFECTS_v0.3.2의 ‘알고 있는 한계’](DEFECTS_v0.3.2.md#알고-있는-한계)에 있습니다. 그중 먼저 줄이고 싶은 것은 두 가지입니다.

- 화면에서도 실제 디스크를 GNU ddrescue로 복제할 수 있게 하기. 불량 섹터 주변을 DFC 이미저보다 훨씬 적게 잃지만 지금은 API로만 됩니다.
- ddrescue와 E01 작업을 도중에 멈추기, 멈춘 E01을 이어 하기

## 3. 배움

**먼저 할 것: 처음 배우는 학생이 과정을 하는 것을 옆에서 봅니다.** v0.7.0은 만든 쪽(AI)이 끝까지 풀어 본 것이 전부입니다. 어디에서 막히고, 얼마나 걸리고, 무엇을 잘못 이해하는지는 아직 모릅니다. [관찰 기록지](academy/OBSERVATION.md)에 적을 자리를 만들어 뒀습니다. 나온 것을 고친 다음에 단원을 늘립니다.

- 17·18단원의 넓은 화면 복습에서 자료와 문항을 나란히 배치했습니다. [로컬 실측](TEST_REPORT.md#pr-7-로컬-재검증)에서는 목표를 충족했습니다. 학생이 근거를 다시 찾고 보고서를 쓰는 동안 어디에서 막히는지 관찰합니다.
- 개념 글: EVTX 로그온, 저널, 메모리. NTFS와 ext4의 구조는 07과 08단원에 있습니다.
- 메모리 표본: 공개 표본이 커서 과정에는 기록을 읽는 것만 넣었습니다. 작은 표본을 만들 수 있으면 실습으로 바꿉니다.
- Windows 표본에 휴지통의 `$R` 파일 넣기. 지금은 `$I`만 있습니다.
- Visual Lab: NTFS MFT, ext4 아이노드, GPT, 카빙, 짧은 읽기와 페이지 캐시([결함 해설](LESSONS_v0.3.2.md)의 B1과 B10)
- [보안 기록](SECURITY_LESSONS.md)의 실습 넓히기: 접근 시각, 읽기 전용 마운트, 압축 폭탄을 직접 만든 파일로 해 보기
- 학생이 결함 해설을 읽고 막힌 곳을 모아 글 고치기

채점 방식은 그대로 둡니다(2026-12-22 결정).

## 4. 기능

1. 해시 세트와 YARA 검사, 파일 내용 검색, Hex 책갈피, 사건 태그
2. Linux 메모리 분석 검증, 실제로 쓰던 브라우저 기록 표본, Plaso와 bulk_extractor 연결 확인
3. 10 GB가 넘는 실제 데이터의 성능. 만든 8 GiB까지는 v0.6.0에서 쟀음
4. 카빙을 더 빠르게 해야 할 때: 겨뤄서 진 Rust 모듈이 가지 [`candidate/rust-scan`](https://github.com/hacknyang-back/Data-Recovery-and-Digital-Forensics-Center-DFC/tree/candidate/rust-scan)에 있음. Linux 설치가 어려워지지 않는 방법이 먼저

## 5. Windows판

개발판의 [합성 자료 검증](windows/VERIFICATION.md)에 이어 실제 배율과 키보드·화면 낭독기, 고밀도 대형 파일시스템의 디렉터리와 브라우저 메모리, 구판 추출 사본의 출처 재확인을 점검합니다. 실제 학생의 이해도와 교육 효과는 별도 관찰이 필요합니다.

v0.4.0부터 Linux판과 같은 코드, 같은 버전 번호를 씁니다. **실제 디스크와 USB 분석은 꺼 두었습니다.** 코드 서명, 깨끗한 Windows에서의 확인이 남았습니다. 자세한 것은 [Windows판 로드맵](windows/ROADMAP.md)에 있습니다.

## 하지 않는 것

- 원본 디스크에 쓰는 기능(파티션 표 되돌리기, 파일시스템 수리)
- 인터넷에 공개하는 서버. DFC는 한 사람이 자기 PC에서 쓰는 도구입니다.
- 검증하지 않은 것을 ‘검증됨’으로 표시하는 일
