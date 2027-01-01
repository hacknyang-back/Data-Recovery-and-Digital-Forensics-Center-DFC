# 소스에서 실행하고 포장하기 (Windows)

## DFC 저장소만 대상으로 발행할 때

PowerShell의 현재 발행 세션에서 `$env:DFC_GATE_LOCAL_ONLY = '1'`을 설정한 뒤 기존 절차대로 `git gate start`, 시험, 점검과 발행 검사를 실행합니다. 이 옵션은 외부 제품의 기록 폴더 검색과 동기화를 중지합니다. DFC의 시험·보안 점검 기록, 커밋 대조, 비공개 파일 검사와 태그 push 훅은 그대로 실행됩니다. 기본 동작은 바뀌지 않습니다.

## 빌드 명령

Windows 10/11 x64와 인터넷 연결이 필요하다. 관리자 권한은 필요 없고, 모두 체크아웃 폴더 안(`tools\`, `.venv`, `frontend\`)에
풀린다. 레지스트리와 PATH는 바꾸지 않는다. 디스크는 약 4 GB가 필요하다.

| 할 일 | 명령 (저장소 폴더에서) |
|---|---|
| 준비 | `powershell -ExecutionPolicy Bypass -File scripts\windows\install.ps1` |
| 실습 이미지·E01용 엔진 빌드 (약 30분) | `powershell -ExecutionPolicy Bypass -File scripts\windows\fetch-tools.ps1 -Build` |
| 실행 | `powershell -ExecutionPolicy Bypass -File scripts\windows\run.ps1` |
| 상태 / 정지 | 같은 방식으로 `status.ps1`, `stop.ps1` |
| 전체 시험 | `powershell -ExecutionPolicy Bypass -File scripts\windows\test.ps1` |
| 개발판 폴더만 만들기 | `powershell -ExecutionPolicy Bypass -File scripts\windows\build.ps1 -Development` |
| 포터블 배포본 | `powershell -ExecutionPolicy Bypass -File scripts\windows\build.ps1` |
| 엔진 소스 묶음까지 | `powershell -ExecutionPolicy Bypass -File scripts\windows\build.ps1 -Sources` |

`-ExecutionPolicy Bypass`는 그 명령 한 번에만 적용되고 PC 설정을 바꾸지 않는다.

전체 시험에는 브라우저로 모든 화면을 도는 시험이 들어 있다. Playwright가 `tools\dev\playwright`에 있을 때만 돌고, 없으면 건너뛴다(약 1.1 GB, 제품에는 쓰지 않음).
저장소 폴더의 PowerShell에서 한 번만 실행한다.

```powershell
$dev = "$PWD\tools\dev"; $env:PATH = "$dev\node-v26.14.0-win-x64;$env:PATH"; $env:PLAYWRIGHT_BROWSERS_PATH = "$dev\playwright\browsers"
npm.cmd install --prefix "$dev\playwright" playwright@1.66.0
node "$dev\playwright\node_modules\playwright\cli.js" install chromium
```

## 격리된 개발판

아래 작업은 개발용 PowerShell에서 수행합니다. 시험 폴더와 제품의 데이터 폴더를 분리합니다.

```powershell
$run = New-Item -ItemType Directory -Path (Join-Path "$PWD\tools" ([guid]::NewGuid().ToString("N")))
$env:DFC_DATA_DIR = Join-Path $run.FullName "data"
$env:DFC_DATASETS_DIR = Join-Path $run.FullName "samples"
$env:TEMP = $env:TMP = $env:TMPDIR = $run.FullName
$env:DFC_BUILD_JOBS = '3'
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\windows\build.ps1 -Development
```

완료 후 출력한 새 폴더의 `HackNyang DFC.exe`를 같은 PowerShell에서 실행합니다. 예를 들어 출력된 폴더 전체 경로를 `$build`에 넣고 `& (Join-Path $build 'HackNyang DFC.exe')`를 입력합니다. 다른 PowerShell을 열면 위 환경변수가 적용되지 않습니다.

`-Development`는 매번 `dist-windows\dev-*` 아래 새 폴더에 같은 의존성 해시와 런타임 검사를 적용합니다. ZIP과 배포용 체크섬 목록은 만들지 않습니다. 엔진 빌드와 Python 바이트코드 컴파일에 쓸 동시 작업 수는 현재 PowerShell에서 `$env:DFC_BUILD_JOBS='3'`처럼 제한할 수 있습니다.

시험 실행 전에 `$env:DFC_DATA_DIR`와 `$env:DFC_DATASETS_DIR`를 이 실행에서만 쓸 새 폴더의 절대 경로로 지정합니다. 설치본의 사건 폴더를 쓰지 마세요. `pytest`는 별도의 임시 자료 폴더를 준비합니다. 공개 표본을 명시적으로 선택할 때만 기존 로컬 폴더의 절대 경로를 `DFC_TEST_DATASETS_DIR`로 지정합니다. 빈 값, 존재하지 않는 위치와 폴더나 상위 경로에 링크 또는 정션이 포함된 경로는 오류로 처리합니다.

교육 브라우저 회귀를 실행하려면 위 Playwright 설치 후 `NODE_PATH`를 `$dev\playwright\node_modules`로 지정하고 `backend`에서 `..\.venv\Scripts\python.exe -m pytest tests/test_ui.py::test_academy_in_a_browser -q`를 실행하세요. 기본값은 Chromium과 예시로 수료하기입니다. `DFC_TEST_PRACTICE=1`로 합성 훈련 사건 만들기, 도구 방문, 지정된 실습 작업과 복귀를 더합니다. `DFC_TEST_BROWSER`로 firefox 또는 webkit을 지정하려면 먼저 Playwright CLI로 해당 브라우저를 설치하세요.

## 합성 자료로 반복 측정하기

저장소 루트에서 시작합니다. 위에서 만든 시험 전용 폴더와 Playwright 경로를 사용합니다. `psutil`은 측정 도구이므로 포터블 제품에는 포함하지 않습니다.

```powershell
$py = "$PWD\.venv\Scripts\python.exe"
& "$dev\uv\uv.exe" pip install --python $py --target "$PWD\tools\metrics" psutil==7.2.2
$env:NODE_PATH = "$dev\playwright\node_modules"
$env:PYTHONPATH = "$PWD\backend;$PWD\tools\metrics"
$env:DFC_TOOLS_DIR = "$PWD\tools\win"
$env:PYTHONUTF8 = '1'
& $py scripts\bench\windows_files.py (Join-Path $run.FullName 'files')
& $py scripts\bench\windows_soak.py 3605 chromium
```

- `windows_files.py`는 새 폴더에서 1천·1만·10만 개 합성 파일 시험 이미지를 만듭니다. 다른 판과 비교하려면 같은 폴더를 쓰고 `PYTHONPATH`의 backend 경로만 변경합니다.
- `windows_images.py <기준판의 backend 절대 경로>`는 100MiB부터 8GiB까지 한 번에 한 이미지로 두 판을 차례대로 측정합니다. 기준판은 같은 폴더 구조로 준비합니다. 임시 폴더가 C 드라이브에 있고 15GiB와 이미지 크기만큼의 여유가 있을 때 실행합니다.
- `windows_soak.py`의 첫 인수는 목표 초, 둘째 인수는 브라우저입니다. `DFC_TEST_STARTUP=1`은 첫 실행과 재실행 2회, `DFC_TEST_LIST=1`은 10만 건 목록, `DFC_TEST_LAYOUT=1`은 화면 크기 검사를 수행합니다. 각각 별도의 PowerShell에서 하나씩만 지정하고 짧은 시험에는 첫 인수로 1을 사용합니다. JSON 행을 로그로 저장하면 측정 간격과 종료 여부를 확인할 수 있습니다.

### 재시작 없는 연속 시험

위 측정 환경을 준비하고 별도의 PowerShell에서 다음을 실행합니다. 5분 단위로 재시작하는 기본 시험과 결과를 따로 기록합니다.

```powershell
$env:DFC_TEST_CONTINUOUS = '1'
try {
    & $py scripts\bench\windows_soak.py 3605 chromium
    if ($LASTEXITCODE) { throw 'Continuous test failed' }
} finally {
    Remove-Item Env:DFC_TEST_CONTINUOUS
}
```

동일한 백엔드와 Chromium 두 탭으로 매회 미리보기·복구·검증·보고서 작성을 수행합니다. 로그의 시작과 종료 PID, 실제 반복 시간 `activeMs`, 표본 간격 `gap`, 엔진 회수 시간 `drain_ms`, 최종 `completed`와 이미지 SHA-256을 확인합니다. `DFC_TEST_LIST`와 `DFC_TEST_STARTUP`은 함께 설정하지 않습니다.

### 작업 이력 비교

같은 측정 환경에서 `scripts/bench/windows_history.py`의 첫 인수에 0, 100, 1000, 3000을 차례로 지정합니다. 각 실행은 새 임시 사건과 64MiB 합성 FAT16 이미지를 만듭니다. 기준 소스와 비교할 때는 같은 측정 스크립트를 두고 `PYTHONPATH`의 backend만 바꿉니다. 응답 지문은 시간·임시 경로를 정규화하고 전체 감사 내보내기는 추가 행의 개수를 따로 확인합니다.

단일 프로세스 연속 시험에 `DFC_TEST_DRAIN=1`을 함께 지정하면 21번째 주기에 작업 이력 두 페이지를 왕복합니다. 충분한 주기를 확보하도록 3,610초로 실행합니다. 반복 시간이 끝난 다음 60초간 강제 GC 없이 대기하고 유휴 전후의 자원을 관찰합니다.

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
