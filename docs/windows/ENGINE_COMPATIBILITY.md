# 엔진 호환표 (Windows 10/11 x64)

기준: 2026-12-23, Windows 11 Home 26300, 포터블 개발판 안에서 `dfc.cmd engines`로 확인. 23개 중 20개 사용 가능했고, Volatility 3를 뺀 지금 ZIP은 **23개 중 19개**(따로 받으면 20개)다.
관리자 권한과 WSL, Docker는 어느 엔진에도 필요 없다. 모든 외부 엔진은 별도 프로세스로만 실행한다.

## 외부 프로그램

| 엔진 | 버전 | 라이선스 | 구한 곳 | Windows 지원 | 실제 실행 확인 |
|---|---|---|---|---|---|
| TestDisk / PhotoRec | 7.2 | GPL-2.0+ | cgsecurity.org 공식 Windows 빌드 | 공식 | 파티션 교차 확인, 카빙 |
| ExifTool | 13.70 | Artistic / GPL-1.0+ | exiftool.org 공식 Windows 빌드 | 공식 | 메타데이터 교차 확인 |
| The Sleuth Kit 명령줄 | 4.15.0 | CPL / IPL, 일부 GPL-2.0+ | GitHub 공식 릴리스 | 공식 | `fls`, `icat`, `mmls`, `blkls` 비교 |
| TShark (Wireshark) | 5.0.1 | GPL-2.0+ | wireshark.org 공식 MSI에서 필요한 파일만 추출 | 공식 | PCAP 분석. Npcap은 넣지 않아 실시간 캡처는 없음 |
| ntfsprogs (NTFS-3G) | 2026.12.17 | GPL-2.0+ | 공식 소스를 직접 빌드 | 공식 바이너리 없음 | NTFS 실습 이미지 생성 |
| GNU mtools | 4.0.50 | GPL-3.0+ | ftp.gnu.org 소스를 직접 빌드 | 공식 바이너리 없음 | FAT32 실습 이미지 생성 |
| e2fsprogs | 1.47.4 | GPL-2.0, 일부 LGPL/BSD/MIT | kernel.org 소스를 직접 빌드 | 공식 바이너리 없음 | ext4 실습 이미지 생성 |
| libewf 도구 (ewfacquire, ewfverify) | 20260924 | LGPL-3.0+ | GitHub 공식 소스를 직접 빌드 | 공식 바이너리 없음 | E01 생성과 검증, 1바이트 손상 검출 |
| GNU ddrescue | 1.30 | GPL-2.0+ | Cygwin 배포판 | 공식 바이너리 없음 | 이미징과 맵 파일 |
| smartmontools | 7.5 | GPL-2.0+ | Cygwin 배포판 | 공식 설치본 있음, 포터블에는 Cygwin판 사용 | 버전 확인만. 실제 장치 기능이 꺼져 있어 SMART 조회는 **미검증** |

직접 빌드한 엔진과 Cygwin판은 `cygwin1.dll`이 필요하고, 배포본에 함께 들어 있다. NTFS-3G에는 실습 이미지가 매번 같은
내용으로 나오도록 시각을 고정하는 작은 패치를 적용했다 (`packaging/windows/patches/`).

## Python 엔진

| 엔진 | 버전 | 라이선스 | 비고 |
|---|---|---|---|
| pytsk3 (The Sleuth Kit) | 20260715 (TSK 4.15.0) | Apache-2.0 | 공식 휠 |
| libewf-python, liblnk-python, libscca-python | 20260924, 20260525, 20260527 | LGPL-3.0+ | 공식 휠 |
| Volatility 3 | 2.28.2 | VSL 1.0 | **ZIP에 넣지 않음.** `dfc.cmd volatility`로 따로 받는다. 별도 프로세스로만 실행 |
| python-evtx, regipy, yara-python, Pillow | 0.8.1, 6.5.0, 4.5.4, 13.0.0 | Apache-2.0, MIT, BSD-3, MIT-CMU | |

## 쓸 수 없는 엔진

화면의 엔진 상태에도 같은 이유가 나온다.

| 엔진 | 이유 | 대신 쓰는 것 |
|---|---|---|
| foremost | Windows용 공식 빌드 없음 | PhotoRec, DFC 카버 |
| Plaso | Windows용 공식 실행 파일 없음 | DFC 타임라인 |
| bulk_extractor | 확인된 공식 Windows 빌드 없음 | 메모리 IOC 스캔 |

## 다운로드 검증

버전과 SHA-256은 `scripts/windows/common.ps1`에 고정되어 있고, 다르면 설치가 멈춘다. 값을 확인한 방법은 다음과 같다.

| 파일 | 대조한 곳 |
|---|---|
| TestDisk | cgsecurity.org가 공개한 목록 |
| ExifTool | exiftool.org가 공개한 값 |
| The Sleuth Kit, libewf | GitHub 릴리스의 digest |
| Wireshark | 공식 SIGNATURES 파일의 해시 (서명 자체는 확인하지 않음) |
| e2fsprogs | kernel.org의 목록 |
| Cygwin 설치 프로그램 | cygwin.com의 SHA-512 (실행할 때마다 확인) |
| NTFS-3G | 대조할 공개 값이 없어 받은 파일의 값을 고정 |
| mtools | 서명 파일은 있으나 확인하지 않음. 받은 파일의 값을 고정 |
