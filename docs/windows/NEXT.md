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

## 다음 순서

1. Linux(Ubuntu 22.04)에서 이 브랜치로 `scripts/test.sh`를 돌린다. 특히 `safety.py`, `imaging.py`, `adapters.py`, `services.py`의
   바뀐 동작을 본다. v0.3.1에서 중단된 ddrescue 작업은 새 파일 이름(`ev<번호>.ddrescue.dd`)으로 처음부터 다시 시작한다.
2. 결과가 같으면 승인을 받아 `main`에 합치고, 하나의 버전에서 Ubuntu판과 Windows판을 함께 낸다.
3. 그 뒤는 [ROADMAP](ROADMAP.md) 순서를 따른다.

## 알아 두면 좋은 것

- 시험 폴더 이름에는 한글과 공백을 넣는다. 공백 없는 폴더에서는 드러나지 않는 문제가 있었다.
- 자동 시험용 복사본에 인터넷 표시(`Zone.Identifier`)를 붙이지 않는다. 실행할 때마다 사람이 눌러야 하는 경고가 뜬다.
- 실제 드라이브로 시험하지 않는다. 실습 이미지는 `python -m dfc lab build`로 만든다.
