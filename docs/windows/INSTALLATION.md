# 설치와 사용 (Windows 10/11 x64 개발판)

정식 배포판이 아닌 개발판이다. 실제 사건의 유일한 도구로 쓰지 않는다.

1. `HackNyang-DFC-0.3.1-windows-dev2-x64.zip`의 SHA-256을 `SHA256SUMS.txt`와 비교한다.
   ```powershell
   Get-FileHash .\HackNyang-DFC-0.3.1-windows-dev2-x64.zip
   ```
2. ZIP 전체를 원하는 폴더에 푼다. 한글과 공백이 있는 폴더도 된다. 압축 파일 안에서 바로 실행하면 안 된다.
3. `HackNyang DFC.exe`를 실행한다. Python, Node.js, WSL, Docker, 관리자 권한은 필요 없다. Windows 11 또는 업데이트된
   Windows 10(22H2)이 필요하고, 폴더 경로는 120자 이하가 좋다.
4. 창을 닫으면 분석 엔진까지 함께 끝난다. 다시 실행하면 사건과 학습 기록이 이어진다.

처음 실행할 때 경고가 나올 수 있다. 코드 서명이 없기 때문이다. 보안 기능을 끄지 말고, 위에서 해시를 확인한 파일만 실행한다.

| 항목 | 내용 |
|---|---|
| 데이터 위치 | `%LOCALAPPDATA%\HackNyang\DFC` |
| 프로그램 옆에 저장 | 프로그램 폴더에 빈 파일 `portable.txt`를 만들면 `DFC-Data`에 저장 |
| 실행 기록 | 데이터 폴더의 `logs\dfc.log` |
| 브라우저로 열기 | `"HackNyang DFC.exe" --browser` |
| 명령줄 | `dfc.cmd status`, `stop`, `engines`, `accuracy` |
| 주소 | 이 PC 안에서만 열리는 `127.0.0.1:8760` (사용 중이면 8769까지 차례로). 실행할 때마다 바뀌는 열쇠가 든 주소로 열어야 한다. 주소만 직접 입력하면 자료가 보이지 않는다. |
| 삭제 | 프로그램 폴더를 지운다. 기록까지 지우려면 데이터 폴더도 지운다. |

프로그램 옆에 저장하는 방식을 여러 사람이 쓰는 PC나 USB에서 쓰면, 그 폴더를 읽을 수 있는 사람은 사건 자료도 읽을 수 있다. 이런
경우에는 기본 위치를 쓴다.

## 할 수 없는 것

- **실제 디스크, USB, 드라이브 문자 직접 분석.** 원본 보호를 실제 장치에서 검증하지 못해 꺼 두었다. 이미지 파일(RAW, E01)로
  분석한다.
- foremost, Plaso, bulk_extractor를 쓰는 작업. 이유는 [ENGINE_COMPATIBILITY](ENGINE_COMPATIBILITY.md)에 있다.
- Linux 메모리 이미지 분석은 Linux판과 같이 검증되지 않았다.
