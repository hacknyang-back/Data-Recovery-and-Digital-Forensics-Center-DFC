# 소스에서 실행하고 포장하기 (Windows)

Windows 10/11 x64와 인터넷 연결이 필요하다. 관리자 권한은 필요 없고, 모두 체크아웃 폴더 안(`tools\`, `.venv`, `frontend\`)에
풀린다. 레지스트리와 PATH는 바꾸지 않는다. 디스크는 약 4 GB가 필요하다.

| 할 일 | 명령 (저장소 폴더에서) |
|---|---|
| 준비 | `powershell -ExecutionPolicy Bypass -File scripts\windows\install.ps1` |
| 실습 이미지·E01용 엔진 빌드 (약 30분) | `powershell -ExecutionPolicy Bypass -File scripts\windows\fetch-tools.ps1 -Build` |
| 실행 | `powershell -ExecutionPolicy Bypass -File scripts\windows\run.ps1` |
| 상태 / 정지 | 같은 방식으로 `status.ps1`, `stop.ps1` |
| 전체 시험 | `powershell -ExecutionPolicy Bypass -File scripts\windows\test.ps1` |
| 포터블 배포본 | `powershell -ExecutionPolicy Bypass -File scripts\windows\build.ps1` |
| 엔진 소스 묶음까지 | `powershell -ExecutionPolicy Bypass -File scripts\windows\build.ps1 -Sources` |

`-ExecutionPolicy Bypass`는 그 명령 한 번에만 적용되고 PC 설정을 바꾸지 않는다.

전체 시험에는 브라우저로 모든 화면을 도는 시험이 들어 있다. Playwright가 `tools\dev\playwright`에 있을 때만 돌고, 없으면 건너뛴다(약 1.1 GB, 제품에는 쓰지 않음).
저장소 폴더의 PowerShell에서 한 번만 실행한다.

```powershell
$dev = "$PWD\tools\dev"; $env:PATH = "$dev\node-v26.14.0-win-x64;$env:PATH"; $env:PLAYWRIGHT_BROWSERS_PATH = "$dev\playwright\browsers"
npm.cmd install --prefix "$dev\playwright" playwright
node "$dev\playwright\node_modules\playwright\cli.js" install chromium
```

## 결과물

`dist-windows\` (git에는 올라가지 않음)에 폴더, ZIP, `SHA256SUMS.txt`가 생긴다. 포장 과정에서 확인하는 것:

- 실행 파일과 DLL의 import 표를 읽어 Microsoft C++ 런타임이 빠진 곳이 있으면 실패. 빌드한 PC에만 깔려 있어서 되는 일을 막는다.
  런타임은 Microsoft의 서명된 재배포 패키지에서 꺼내 넣는다.
- 빌드한 사람의 사용자 폴더 경로가 들어 있으면 실패
- 라이선스 문서가 없는 구성 요소를 출력
- `app\FILES.sha256`에 들어 있는 파일 전체의 SHA-256 기록

## 공개 배포 전에 필요한 것

- **코드 서명.** 지금은 서명이 없다. 인터넷에서 받은 사용자는 SmartScreen이나 "게시자를 확인할 수 없음" 경고를 본다.
- **엔진 소스 함께 제공.** GPL 엔진을 배포하므로 `-Sources`로 만든 소스 묶음을 ZIP과 같은 곳에 올려야 한다. Cygwin 패키지의 소스는 엔진을 설치할 때
  받은 목록(`tools\dl\cygpkgs` 안의 `setup.ini`)으로 찾으므로 이 폴더를 지우지 않는다. 지웠다면 `tools\dev\cygwin`과 `tools\win\dfc-tools`를 지우고
  `fetch-tools.ps1 -Build`부터 다시 한다. 새 목록만 따로 받으면 설치한 버전이 없을 수 있다.
- **DFC 자체의 라이선스.** Apache-2.0이다. `LICENSE`, `NOTICE`, `BRAND.md`가 ZIP에 함께 들어간다.
