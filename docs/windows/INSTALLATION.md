# 설치와 사용 (DFC 루페 0.5.2, Windows 10/11 x64)

실제 사건의 유일한 도구로 쓰지 않는다.

1. `HackNyang-DFC-0.5.2-windows-x64.zip`의 SHA-256을 `SHA256SUMS.txt`와 비교한다.
   ```powershell
   Get-FileHash .\HackNyang-DFC-0.5.2-windows-x64.zip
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
| 명령줄 | `dfc.cmd status`, `stop`, `engines`, `accuracy`, `volatility` |
| 주소 | 이 PC 안에서만 열리는 `127.0.0.1:8760` (사용 중이면 8769까지 차례로). 실행할 때마다 바뀌는 열쇠가 든 주소로 열어야 한다. 주소만 직접 입력하면 자료가 보이지 않는다. |
| 삭제 | 프로그램 폴더를 지운다. 기록까지 지우려면 데이터 폴더도 지운다. |

프로그램 옆에 저장할 때 그 폴더가 Windows가 설치된 드라이브에 있으면, 0.5.2부터 DFC를 켤 때 `DFC-Data`를 켠 계정(과 Windows, 관리자)만 읽게
바꾼다. 다른 드라이브나 USB에서는 바꾸지 않는다. 다른 PC에서는 같은 사람도 다른 계정이라 자기 자료를 열지 못하게 되기 때문이다. 그런 곳에서는 그
드라이브를 읽을 수 있는 사람이 사건 자료도 읽을 수 있으므로 기본 위치를 쓴다.

## 메모리 이미지의 프로세스 분석 (선택)

Volatility 3가 필요하다. 라이선스(Volatility Software License 1.0)가 따로 있어 ZIP에 넣지 않았다. 없으면 프로세스 분석만 ‘준비 안 됨’으로
보이고, IOC 검색과 나머지 기능은 그대로 쓸 수 있다. 받으려면 프로그램 폴더의 명령 창에서 다음을 실행한다.

```powershell
.\dfc.cmd volatility                    # 설명과 라이선스 주소만 보여 준다
.\dfc.cmd volatility --accept-license   # 라이선스를 읽고 동의한 다음 받는다
```

PyPI의 공식 파일을 받아 SHA-256을 확인하고 데이터 폴더의 `engines`에 푼다. DFC를 다시 켜면 쓸 수 있다. Windows 메모리를 처음 분석할 때는
Microsoft 심볼 서버에 접속한다.

## 할 수 없는 것

- RAM 디스크, 암호화 컨테이너, iSCSI처럼 다른 프로그램이 만든 드라이브에 결과를 저장하는 것. PC의 디스크, 외장 디스크, 네트워크 폴더를
  고른다. DFC의 데이터 폴더도 마찬가지다.

- **실제 디스크, USB, 드라이브 문자 직접 분석.** 원본 보호를 실제 장치에서 검증하지 못해 꺼 두었다. 이미지 파일(RAW, E01)로
  분석한다.
- foremost, Plaso, bulk_extractor를 쓰는 작업. 이유는 [ENGINE_COMPATIBILITY](ENGINE_COMPATIBILITY.md)에 있다.
- Linux 메모리 이미지 분석은 Linux판과 같이 검증되지 않았다.
