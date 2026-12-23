# 이어서 작업하는 방법

## 지금 상태

- 브랜치: `feature/windows-edition` (태그 `v0.3.1`에서 시작). GitHub에 올렸고 `main`에는 합치지 않았다.
- 지금까지 한 일: [작업 정리](WORKLOG-2026-12-23.md)
- 결과물: `dist-windows\` (git에 올라가지 않는다)
- 무엇이 되고 무엇이 안 되는지는 [VERIFICATION](VERIFICATION.md)에 있다.

## 다시 시작하기

저장소 폴더에서 순서대로 실행한다. 처음 두 줄은 `tools\`와 `.venv`가 없을 때만 필요하다.

```powershell
powershell -ExecutionPolicy Bypass -File scripts\windows\install.ps1
```
```powershell
powershell -ExecutionPolicy Bypass -File scripts\windows\fetch-tools.ps1 -Build
```
```powershell
powershell -ExecutionPolicy Bypass -File scripts\windows\test.ps1
```
```powershell
powershell -ExecutionPolicy Bypass -File scripts\windows\run.ps1
```

## 승인을 받아야 하는 일

main 병합, 태그와 릴리스, 기존 Ubuntu 배포본 교체. 저장소를 새로 만들지 않고 이 저장소 하나에서 두 운영체제를
유지하기로 정했다(2026-12-22).

## 합치거나 배포하기 전에 고칠 문제 (2026-12-23 재검토)

v0.3.2 후보(`hotfix/0.3.2`)를 새 서브 에이전트가 다시 검토해 찾았고, 그 브랜치에서 다시 재현했다. 이 브랜치의 공통 코드에도 같은 부분이 있다.

1. **치명.** 복제 중 전원이 꺼진 뒤 이어 하면, 디스크에 아직 쓰이지 않은 구역이 0인 채 "완료"가 된다. 진행 기록을 저장하기 전에 이미지를 디스크에
   내려쓰지(fsync) 않는다.
2. **치명.** 일련번호가 같으면 내용을 비교하지 않고 같은 디스크로 본다. 도킹 스테이션이 자기 번호를 알리면 다른 디스크를 이어 쓴다.
3. **높음.** 일련번호가 없을 때 이미 복사한 부분이 비어 있으면 비교할 것이 없는데도 같은 디스크로 본다.
4. **높음.** 증거가 이미지 파일이고 그 파일을 `mount -o loop`로 쓰기 가능하게 연결했다면, 그 안에 결과를 저장해 증거를 바꿀 수 있다. v0.3.1과 같다.
5. **높음.** btrfs 위의 btrfs 이미지를 연결해 둔 PC에서는 실제 장치의 복제가 `RecursionError`로 실패한다.
6. **중간.** 진행 기록이 손상된 상태에서 다른 디스크를 복제하면 멀쩡한 옛 복제본을 덮어쓴다.

## 다음 순서

1. 아래 "집 PC에서만 할 수 있는 일"의 1번을 한다. Linux 시험(2026-12-23)에서 공통 코드를 다시 고쳤고, 고친 코드는 Windows에서 아직
   실행하지 않았다.
2. 결과가 같으면 승인을 받아 `main`에 합치고, 하나의 버전에서 Ubuntu판과 Windows판을 함께 낸다.
3. 그 뒤는 [ROADMAP](ROADMAP.md) 순서를 따른다.

## 집 PC에서만 할 수 있는 일

**합치기 전에 필요하다**

1. `git pull` 뒤 `scripts\windows\test.ps1`을 다시 돌린다. 특히 `test_interrupted.py`(복제 중단, 손상 파일), `test_areas.py`(타임라인, 보고서,
   교육 센터), `test_update_from_v031.py`(v0.3.1에서 멈춘 복제)는 Windows에서 처음 실행된다.
2. `scripts\windows\build.ps1`로 포터블 ZIP을 다시 만들고, 한글과 공백이 있는 폴더에서 연다. 지금 있는 ZIP에는 이번 수정이 없다.
3. 타임라인의 **CSV** 단추를 전용 창에서 눌러 파일로 저장되는지 본다. 전에는 화면이 글자로 바뀌었다.
4. 메모리 시험을 인터넷이 되는 PC에서 한 번 돌린다. Volatility가 Microsoft 심볼 서버에 접속해야 해서 Linux 시험 환경에서는 건너뛰었다.

**정식 배포 전에 필요하다**

5. Windows 10, 다른 PC, WebView2나 C++ 런타임이 없는 PC에서 실행
6. 인터넷에서 내려받은 뒤의 경고 화면, 코드 서명
7. 파일 찾기 창 클릭, 화면 낭독기, 125%·150% 배율의 실제 모니터

**장비가 있어야 한다**

8. 실제 USB와 디스크 읽기, SMART 조회, 분석 중에 장치를 뽑는 경우. **쓰기 방지 장치와 지워도 되는 시험용 디스크로만** 한다.
9. LVM, LUKS, RAID를 쓰는 실제 Linux PC에서 원본과 같은 디스크로 저장을 거부하는지 확인. 이번에는 btrfs와 ext4만 실제로 마운트해 보았고
   나머지는 만든 장치 정보로 시험했다.
10. 실제 자료가 든 10 GB 이상 이미지, 하루 이상 연속 실행
11. Ubuntu 22.04 VM에서 `fetch-tools.sh`로 받은 엔진으로 `scripts/test.sh`. 이번 Linux 시험은 Ubuntu 24.04의 시스템 엔진으로 했다.

## 알아 두면 좋은 것

- 시험 폴더 이름에는 한글과 공백을 넣는다. 공백 없는 폴더에서는 드러나지 않는 문제가 있었다.
- 자동 시험용 복사본에 인터넷 표시(`Zone.Identifier`)를 붙이지 않는다. 실행할 때마다 사람이 눌러야 하는 경고가 뜬다.
- 실제 드라이브로 시험하지 않는다. 실습 이미지는 `python -m dfc lab build`로 만든다.
