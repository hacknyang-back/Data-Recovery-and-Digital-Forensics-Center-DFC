# 아카데미 설계표

18단원이 무엇을 묻고, 어느 표본의 무엇을 보고, 어떻게 확인하는지 적은 표입니다. 단원의 본문은 `content/academy/units/`에, 순서는 `content/academy/course.yaml`에 있습니다. 표에 적힌 값은 여기에 손으로 적지 않습니다. 값은 `python -m dfc academy build`가 표본에서 읽어 `content/academy/observed.json`에 둡니다.

상태: **됨** 본문, 두 문제와 변형, 시험이 있음 · **할 일** 아직 없음(화면에는 ‘준비 중’)

## 단원

| 단원 | 학생이 답할 질문 | 앞에서 알아야 할 것 | 기존 자료 | 표본 | 도구 | 볼 칸 | 따로 확인하는 방법 | 엔진 | 상태 |
|---|---|---|---|---|---|---|---|---|---|
| 01 조사와 복구 | 삭제된 파일을 찾았다. 누가 지웠는지도 알 수 있는가? | 없음 | c-legal-ethics, c-deletion | lab-insider-usb, lab-fat-basic | 삭제 파일 복구 | 디렉터리 항목 32바이트 | struct로 읽은 값과 TSK의 이름·크기 | 없어도 됨 | 됨 |
| 02 사본과 무결성 | 이 사본이 내가 받은 자료와 같은가? | 01 | c-hash-integrity, v-hash | 두 표본의 텍스트 파일 | 증거 센터 | SHA-256, 다른 바이트 | hashlib. 증거 센터의 재검증 | 없어도 됨 | 됨 |
| 03 저장장치와 주소 | LBA 2,048은 몇 바이트 떨어진 곳인가? | 02 | c-storage-basics | lab-insider-usb, lab-fat32-lfn | Hex | 섹터당 바이트 | 계산한 자리의 부트 섹터 | 없어도 됨 | 됨 |
| 04 MBR과 GPT | 표에 안 보이면 자료도 없어졌는가? | 03 | c-partition-tables, p-partition | lab-fat-basic, lab-fat32-lfn, lab-fat-partition | 파티션 복구, Hex | MBR 항목, GPT 헤더·항목·백업 | CRC32를 다시 계산, TSK의 시작 위치 | 없어도 됨 | 됨 |
| 05 파일의 세 요소 | 이름이 남으면 내용도 남았는가? | 04 | c-fat, c-deletion | lab-fat-basic | 디스크 탐색기, Hex | 항목, 시작 클러스터, 데이터 | 클러스터 계산과 icat | 없어도 됨 | 됨 |
| 06 FAT16·FAT32 | 삭제할 때 어떤 바이트가 바뀌는가? | 05 | v-fat-delete, p-deleted-basic | lab-fat32-lfn의 두 파일 | 삭제 파일 복구, Hex | 긴 이름 항목, FAT 체인 | 32바이트 단위로 읽기 | mtools(표본 만들기) | 됨 |
| 07 NTFS | 작은 파일은 데이터 영역 없이도 읽히는가? | 06 | f02, f07 | lab-ntfs-basic | 삭제 파일 복구, Hex | MFT 레코드, resident, 데이터 런 | istat와 원시 바이트 | mkntfs(표본 만들기) | 됨 |
| 08 ext4 | 이름이 가리키는 inode는 무엇을 보관하는가? | 07 | c-deletion | lab-ext4-basic | 삭제 파일 복구, 카빙 | 디렉터리, inode, extent | debugfs와 원시 바이트 | e2fsprogs(표본 만들기) | 됨 |
| 09 덮어쓰기와 TRIM | 세 파일이 모두 삭제돼 있다. 왜 결과가 다른가? | 08 | p-deleted-overwrite, v-fat-delete | lab-fat-overwrite | 삭제 파일 복구 | 다시 쓰인 클러스터 | 매니페스트의 해시(제출 뒤) | 없어도 됨 | 됨 |
| 10 조각화와 카빙 | 파일이 열리면 원본과 같은가? | 09 | c-carving, p-carving | lab-fat-fragment | 카빙, 삭제 파일 복구 | 헤더·푸터, 조각 | 되살린 파일의 해시 | PhotoRec(선택) | 됨 |
| 11 이미징과 읽기 실패 | 크기가 같으면 모두 읽은 것인가? | 10 | v-ddrescue, p-imaging | lab-fat-badsectors | 디스크 이미징 | 맵 파일, 못 읽은 구간 | 매니페스트의 구간(제출 뒤) | ddrescue(선택) | 됨 |
| 12 Windows 흔적 | 있었다는 것과 실행됐다는 것은 어떻게 다른가? | 11 | f09, c-timestamps | lab-windows-user | Windows, 브라우저·메타데이터 | `$I`, 문서 속성, SI/FN | 원시 바이트, ExifTool | 필수 문제는 없어도 됨. EVTX 등은 선택 심화 | 됨 |
| 13 Linux 흔적 | 로그인과 권한 변경에 대해 무엇을 말할 수 있는가? | 12 | f10 | lab-linux-server | Linux | auth.log, passwd, 서비스 파일 | 텍스트를 직접 읽기 | 없어도 됨 | 됨 |
| 14 브라우저와 문서 | 방문, 다운로드, 열람 중 무엇을 확인했는가? | 13 | f12 | lab-linux-desktop, lab-windows-user | 브라우저·메타데이터 | places, History, EXIF | sqlite3와 ExifTool | 없어도 됨 | 됨 |
| 15 네트워크와 메모리 | 서로 다른 흔적을 어디까지 연결할 수 있는가? | 14 | c-network, c-memory | insider-leak.pcap | 네트워크 | 요청·응답 방향, 본문 길이 | struct로 읽은 값과 TShark | TShark(도구 화면만). Volatility는 선택 | 됨 |
| 16 타임라인 | 두 기록의 순서를 확정할 수 있는가? | 15 | c-timestamps, f13 | lab-insider-usb, insider-leak.pcap | 타임라인 | 원시 시각, 시간대, 정밀도 | fls -m, TShark | TShark | 할 일(3단계) |
| 17 증거 보고서 | 다른 사람이 같은 값을 다시 찾을 수 있는가? | 16 | c-reporting, f15 | 앞 단원의 표본 | 보고서, 사건 작업공간 | 증거 ID, 위치, 도구, 한계 | 다른 사람이 다시 찾기 | 없어도 됨 | 할 일(3단계) |
| 18 종합 조사 | 반납된 USB의 문서가 유출됐다고 말해도 되는가? | 17 | s-insider-leak | lab-insider-usb, insider-leak.pcap과 전이 과제 하나 | 모두 | USB 항목, 요청과 응답 | 01의 첫 예상과 견주기 | TShark | 할 일(3단계) |

## 만든 단원의 오답과 변형

| 단원 | 흔한 오답 | 되돌아갈 자리 | A와 변형 | B와 변형 | 다음 단원으로 |
|---|---|---|---|---|---|
| 01 | 수정 시각을 삭제 시각으로 읽는다. USB를 쓴 사람이 지웠다고 한다 | `entry` 항목의 이름 첫 바이트, 속성 | 유출 USB의 항목 / 다른 USB의 PHOTO1 항목 | 지운 사람 / 지운 시각 | 내가 보는 사본이 받은 자료와 같은가? |
| 02 | 해시가 같으면 진짜라고 한다. 해시가 많이 다르면 내용도 많이 다르다고 한다 | 값 목록, ‘흔한 실수’, ‘근거 비교’ | WEEKLY.TXT / BUDGET.TXT | 해시가 같을 때 / 다를 때 | 그 안에서 볼 자리를 어떻게 찾는가? |
| 03 | LBA를 그대로 적는다. 1을 뺀다. `00 02`를 2로 읽는다 | 부트 섹터의 ‘섹터당 바이트’ | FAT16의 WORK 폴더 / FAT32의 FAT 표 | 해시가 같은 사본 / 다른 사본 | 그 자리가 왜 파티션의 시작인가? |
| 04 | 보호 MBR의 1을 적는다. 표가 비었으니 자료도 없다고 한다 | 첫 항목의 시작 LBA, ‘근거 비교’ | 시작 LBA / 끝 LBA | 지워진 표 / 백업 헤더로 보이는 것 | 이름은 어떻게 내용과 이어지는가? |

| 05 | 이름과 크기가 있으니 내용도 있다고 한다. 클러스터 번호에서 2를 빼지 않는다 | `parts`의 계산식, 항목의 시작 클러스터 | LOGO.PNG / 지운 BUDGET.TXT | 항목만 읽었을 때 / FAT의 칸이 0일 때 | 지울 때 이 가운데 무엇이 바뀌는가? |
| 06 | 내용이 0으로 바뀐다고 한다. 이름이 온전하면 내용도 온전하다고 한다 | `delete`의 빨간 바이트, `names`의 칸 | PHOTO1에서 바뀐 것 / 지운 문서 항목에 남은 것 | 긴 이름이 사라진 까닭 / 긴 이름이 남았을 때 | NTFS는 어디에 적는가? |
| 07 | 목록에 없으면 없어졌다고 한다. 런을 앞에서부터 읽는다 | `record`의 ③, `three`의 BUDGET 줄 | CONTRACT.PDF의 자리 / HOLIDAY.JPG의 클러스터 수 | 목록에 없는 파일 / 레코드가 다시 쓰일 때 | ext4는 어떻게 잇는가? |
| 08 | 크기 0이면 내용도 없다고 한다. 카빙한 파일에 목록의 이름을 붙인다 | `three`, `chain`, ‘근거 비교’ | FAT와 ext4 / NTFS와 ext4 | 카빙한 JPEG의 이름 / 비어 있는 inode | 다른 파일이 저장되면 얼마나 남는가? |
| 09 | 섹터 28을 클러스터 28로 읽는다. A등급을 원본과 같다고 한다 | `map`, `files`, ‘흔한 실수’ | TRIP1 / SECRET | 결과가 다른 까닭 / 원본 해시가 없을 때 | 덮이지 않아도 다를 수 있는가? |
| 10 | 열리면 원본이라고 한다. 두 번 나오면 두 개라고 한다 | `map`, `checks`의 1비트 줄, `twice` | JPEG의 조각 / PNG의 조각 | 열리는 사진 / 두 방법의 같은 결과 | 읽지 못한 구간은? |
| 11 | 크기가 같으면 다 읽었다고 한다. 0을 원본의 값으로 읽는다 | `bad`, `zeros`, ‘흔한 실수’ | 섹터의 합 / 두 번째 구간 | 채운 0 / 무엇을 확인할까 | 운영체제의 기록은? (여기서 쉰다) |
| 12 | 받았으면 실행했다고 한다. 폴더 이름을 사람으로 읽는다 | `bin`, `times`, `run` | $I에서 읽은 것 / 두 시각에서 읽은 것 | 실행했다고 적어도 되나 / 어긋난 시각을 적는 법 | Linux의 로그는? |
| 13 | 계정을 사람으로 읽는다. enable을 실행으로 읽는다 | `files`의 줄, ‘흔한 실수’ | 실패와 성공 사이 / 성공 뒤 | 로그인 성공 / 서비스 설정 | 브라우저와 문서는? |
| 14 | upload 주소를 올린 것으로 읽는다. 좌표를 사람의 위치로 읽는다 | `web`, `clocks`, ‘흔한 실수’ | Chrome / Firefox와 셸 기록 | 사진의 좌표 / 문서의 만든 이 | 방문과 실제 통신은? |
| 15 | GET /upload를 업로드로 읽는다. 이름이 같으면 같은 문서라고 한다 | `frames`, `pair`, 두 기록의 표 | 13·14번 / 9·6번 | PDF와 zip / 방문 기록과 캡처 | 다른 시계를 한 줄에 놓아도 되는가? |

## 새 실습

| 실습 | 표본 | 정답이 되는 파일 | 함께 확인하는 것 |
|---|---|---|---|
| p-long-names | lab-fat32-lfn | recoverable 2개와 시작 LBA | 이름은 다르게 남았지만 내용은 둘 다 온전함 |
| p-mft-record | lab-ntfs-basic | recoverable 1개, resident 1개 | 레코드가 다시 쓰인 문서(metadata_reused)는 카빙으로만 나오고 보너스로 표시 |
| p-nameless | lab-ext4-basic | carve_only 2개 | 카빙한 파일에는 원래 이름이 없음 |

결과 화면은 맞은 파일, 원본과 다른 파일, 지우지 않은 파일을 나눠 보여 줍니다. 점수 계산은 그대로입니다.

## 표본의 한계

- `lab-insider-usb`와 FAT16 표본은 짧은 이름만 있고, 삭제 시각을 남기지 않습니다. FAT에 그 칸이 없습니다.
- `lab-ntfs-basic`에는 `$LogFile`, `$UsnJrnl`의 삭제 기록이 없습니다. 07단원 화면에 적습니다.
- `lab-ext4-basic`의 삭제는 debugfs로 만들고 inode의 크기와 extent를 지운 모형입니다. 저널은 없습니다. 08단원에 적습니다. e2fsprogs의 판마다 기본 기능이 달라 inode와 블록의 번호가 밀리므로, 표본을 만들 때 기능을 모두 이름으로 적습니다. 리눅스의 이미지는 그대로이고 Windows의 ext4 이미지는 v0.6.0과 달라집니다.
- `lab-windows-user`에는 EVTX, 레지스트리, LNK, Prefetch가 없습니다. 12단원의 필수 문제에 쓰지 않습니다.
- 엔진의 등급 A~D는 예측입니다. 엔진은 FAT에서 다시 쓰인 곳을 섹터로 셉니다. 09단원은 클러스터로 바꿔 적고, 시험이 두 수의 관계를 확인합니다.
- 10단원의 `FRAG-1BIT.JPG`는 표본에 있는 파일이 아니라, 원본 사진에서 1비트를 바꿔 만든 사본입니다. 화면에 그렇게 적습니다.
- 11단원의 불량 섹터는 흉내 낸 것이고, 모두 원본에서도 0인 자리에 있어 복제본의 해시가 같게 나옵니다.
