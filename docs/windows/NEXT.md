# 이어서 작업하는 방법

## 지금 상태

- 2026-12-24에 Linux판 v0.3.2와 합쳤다. 이제 두 운영체제가 `main`의 **한 코드**를 쓴다. v0.4.0 릴리스에는 Linux 파일과 Windows ZIP, 엔진 소스 묶음이 모두 있다(2026-12-25).
- 무엇을 어떻게 합쳤는지는 [대조표](../MERGE_0.4.0.md), v0.4.0에서 남은 일은 [NEXT_0.4.0](../NEXT_0.4.0.md)에 있다.
- 합치기 전까지 한 일: [작업 정리](WORKLOG-2026-12-23.md). 결과물: `dist-windows\` (git에 올라가지 않는다)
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

## 실제 장치 기능을 켜기 전에

원본이 뽑힌 것을 알아채는 부분은 Windows에서도 메모리가 아니라 디스크에 묻도록 바꿨다(`winplat.read_from_disk`). 이미지 파일로만 확인했으므로, 복제 도중
USB를 뽑는 경우를 시험용 디스크로 확인한 다음에 켠다. `ReOpenFile`이 실제 장치에서 되는지도 모른다. 안 되면 불량 섹터 하나에 복제가 ‘응답하지
않는다’며 멈춘다.

## 다음 순서

1. Linux 전체 시험은 2026-12-25에 통과했다([결과](../TEST_REPORT.md)).
2. 태그 `v0.4.0`에서 Windows ZIP과 엔진 소스 묶음을 만들어 같은 릴리스에 올리는 일은 2026-12-25에 끝났다([NEXT_0.4.0](../NEXT_0.4.0.md) 1절).
3. 그 뒤는 [ROADMAP](ROADMAP.md) 순서를 따른다.

## 집 PC에서만 할 수 있는 일

합치기 전에 필요하던 네 가지(전체 시험, ZIP 다시 만들어 열기, 전용 창의 CSV 단추, 메모리 시험)는 2026-12-23에 끝났다.

**정식 배포 전에 필요하다**

1. Windows 10, 다른 PC, WebView2나 C++ 런타임이 없는 PC에서 실행
2. 인터넷에서 내려받은 뒤의 경고 화면, 코드 서명
3. 파일 찾기 창 클릭, 화면 낭독기, 125%·150% 배율의 실제 모니터

**장비가 있어야 한다**

4. 실제 USB와 디스크 읽기, SMART 조회, 분석 중에 장치를 뽑는 경우. **쓰기 방지 장치와 지워도 되는 시험용 디스크로만** 한다.
5. LVM, LUKS, RAID를 쓰는 실제 Linux PC에서 원본과 같은 디스크로 저장을 거부하는지 확인. 이번에는 btrfs와 ext4만 실제로 마운트해 보았고
   나머지는 만든 장치 정보로 시험했다.
6. 실제 자료가 든 10 GB 이상 이미지, 하루 이상 연속 실행
7. Ubuntu 22.04 VM에서 `fetch-tools.sh`로 받은 엔진으로 `scripts/test.sh`. 이번 Linux 시험은 Ubuntu 24.04의 시스템 엔진으로 했다.

## 알아 두면 좋은 것

- 시험 폴더 이름에는 한글과 공백을 넣는다. 공백 없는 폴더에서는 드러나지 않는 문제가 있었다.
- 자동 시험용 복사본에 인터넷 표시(`Zone.Identifier`)를 붙이지 않는다. 실행할 때마다 사람이 눌러야 하는 경고가 뜬다.
- 실제 드라이브로 시험하지 않는다. 실습 이미지는 `python -m dfc lab build`로 만든다.
