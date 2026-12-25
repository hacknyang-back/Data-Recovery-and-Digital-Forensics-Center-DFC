@NAME@ - Windows 10/11 64비트
================================================================

실행
  1. ZIP 전체를 원하는 폴더에 풉니다. 압축 파일 안에서 바로 실행하면 동작하지 않습니다.
  2. "HackNyang DFC.exe"를 실행합니다. Python, Node.js, WSL, Docker, 관리자 권한은 필요 없습니다.
     Windows 11 또는 업데이트된 Windows 10(22H2)이 필요합니다. WebView2 런타임이 없는 PC에서는 기본 브라우저로 열립니다.
     경로가 너무 길어지지 않게 C:\Tools 같은 짧은 폴더에 푸는 것이 좋습니다(폴더 경로 120자 이하).
  3. 창을 닫으면 분석 엔진도 함께 끝납니다. 다시 실행하면 사건과 학습 기록이 그대로 이어집니다.

처음 실행할 때 "Windows의 PC 보호" 화면이 나올 수 있습니다. 코드 서명이 없기 때문입니다.
받은 ZIP의 SHA-256이 함께 제공된 SHA256SUMS.txt와 같은지 먼저 확인하세요.

저장 위치
  기본: %LOCALAPPDATA%\HackNyang\DFC
  프로그램 옆에 함께 두려면: 이 폴더에 portable.txt라는 빈 파일을 만드세요. DFC-Data 폴더에 저장합니다.

삭제
  이 폴더를 지웁니다. 기록까지 지우려면 위의 저장 위치도 지웁니다.

제한
  실제 디스크와 USB 장치를 직접 여는 기능은 꺼져 있습니다. 이미지 파일(RAW, E01)만 분석합니다.
  foremost, Plaso, bulk_extractor는 Windows용으로 제공되지 않습니다.
  실제 사건의 유일한 분석 도구로 쓰지 마세요.

메모리 이미지의 프로세스 분석 (선택)
  Volatility 3가 필요합니다. 라이선스가 따로 있어 이 패키지에 넣지 않았습니다. 이 폴더의 명령 창에서 "dfc.cmd volatility"를
  실행하면 라이선스 주소와 받는 방법이 나옵니다. 없어도 나머지 기능은 모두 쓸 수 있습니다.

화면 주소에는 실행할 때마다 바뀌는 열쇠가 들어 있습니다. 같은 PC의 다른 사용자가 사건 자료를 보지 못하게 하려는 것입니다.

명령줄:  dfc.cmd status | stop | engines | accuracy | volatility
브라우저로 열기:  "HackNyang DFC.exe" --browser

지원하는 엔진과 시험 결과: docs\windows 폴더

DFC의 라이선스는 Apache License 2.0입니다(LICENSE.txt, NOTICE.txt). 이름과 고양이 그림은 BRAND.md를 보세요.
오픈소스 엔진의 라이선스는 licenses\NOTICE.txt에 있습니다. GPL과 LGPL 엔진의 소스 코드는 이 패키지와 같은 곳에서 배포하는
"-engine-sources.zip" 파일에 있습니다.

----------------------------------------------------------------
@NAME@ - for Windows 10/11 x64

Extract the whole ZIP, then run "HackNyang DFC.exe". No Python, Node.js, WSL, Docker or administrator rights needed.
Windows 11 or an up-to-date Windows 10 (22H2). Without the WebView2 Runtime DFC opens in the default browser. Prefer a short
folder such as C:\Tools (at most 120 characters). Closing the window also stops the backend. Cases and learning records are kept in %LOCALAPPDATA%\HackNyang\DFC, or in
DFC-Data beside the program when a file named portable.txt exists in this folder. To remove DFC, delete this folder
(and the data folder).

This build is not code-signed, so SmartScreen may warn: compare the ZIP with SHA256SUMS.txt first.
Opening physical disks is switched off in this build; image files (RAW, E01) only.

Processes in a memory image are analysed by Volatility 3, which has a licence of its own and is not in this package. Run
"dfc.cmd volatility" to see where to read the licence and how to download it. Everything else works without it.

DFC is licensed under the Apache License 2.0 (LICENSE.txt, NOTICE.txt); for the names and the cat artwork see BRAND.md.
Third-party programs and their licences: licenses\NOTICE.txt. The source code of the GPL and LGPL engines is in the
"-engine-sources.zip" file published at the same place as this package.
