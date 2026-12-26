# 루페 그림의 출처

## 원본

| 파일 | 내용 | SHA-256 |
| --- | --- | --- |
| `loupe-card.webp` | HackNyang 홈페이지의 루페 카드 그림, 300×300. <https://hacknyang-back.github.io/img/face/loupe.webp>에서 2026-12-26에 받음 | `89fbc8b8fc219efa84f9bf6a3bbb565b097be8a5001cec30702a84ca50455f2d` |

## 만든 파일

`python3 scripts/brand_crop.py`로 만듭니다(Pillow). 테두리 색은 `#ffe11a`, 잉크 색은 `#3b2519`로 홈페이지의 루페 카드와 같습니다. 그림은 새로 그리거나 고치지 않았습니다.

| 파일 | 쓰는 곳 | SHA-256 |
| --- | --- | --- |
| `frontend/src/brand/loupe-300.png` | 화면의 모든 루페(메뉴, 작업대, 말풍선, 결과) | `27fd046ce4eacada99b31b8ad0d0fd09acbc98589032678f3774ae6a048e3bef` |
| `packaging/windows/shell/dfc.ico` | Windows 프로그램 아이콘. 32px까지는 얼굴 쪽으로 가까이(원본의 56,8~276,228) | `a886d5b95714182eb2b68dafa3a7f8f7de5661ebef05beb5ba9ddf57b1cb3404` |

## 화면 캡처

`docs/screenshots/`의 사진은 0.5.1에서 새로 찍지 않았습니다. 전에 찍은 사진에서 마스코트가 있던 자리만 새 그림으로 바꿨습니다. 화면에 적힌 판 번호와 수치는 찍을 때의 것입니다.

이름과 그림의 사용 범위는 [BRAND.md](../../BRAND.md)에 있습니다.
