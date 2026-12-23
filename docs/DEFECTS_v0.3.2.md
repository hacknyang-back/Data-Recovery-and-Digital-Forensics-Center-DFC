# v0.3.2에서 고친 v0.3.1의 결함

v0.3.1(Linux)에 이미 있던 결함 가운데 원본 보호, 디스크 복제, 손상 파일 처리에 해당하는 22건입니다. v0.3.2는 아직 후보이며 릴리스하지 않았습니다.

- **확인 방법.** 결함마다 v0.3.1 코드에서 먼저 재현하고, 같은 시험을 수정한 코드에서 다시 돌렸습니다. 실제 커널·파일시스템·엔진으로 재현한 것은 ‘실제’, 장치 정보나 오류를 흉내 낸 것은 ‘모의’로 적었습니다.
- **환경.** Ubuntu 24.04 클라우드 컨테이너, 루프 장치와 이미지 파일. 물리 디스크는 쓰지 않았습니다.

> **릴리스 보류 (2026-12-23).** 독립 재검토에서 아래 6건이 나왔고, 다시 돌려 모두 확인했습니다. 고치기 전에는 v0.3.2를 내지 않습니다.
>
> | # | 심각도 | 이런 상황에서 | 이렇게 잘못됩니다 | v0.3.1은 |
> | --- | --- | --- | --- | --- |
> | R1 | 치명 | DFC 이미저로 복제하는 중 전원이 꺼지고, 다시 켜서 이어 할 때 | 진행 기록이 이미지보다 먼저 디스크에 남아, 빠진 구역이 0인 채 ‘완료’가 됩니다(300 MiB 중 83.7 MiB가 틀림). B7의 수정이 만든 문제입니다. | 처음부터 다시 해서 맞음 |
> | R2 | 치명 | 일련번호가 같게 보이는 다른 디스크를 같은 증거로 이어 할 때(자기 번호를 알리는 도킹 스테이션 등) | 내용을 비교하지 않아 두 디스크가 섞인 채 ‘완료’가 됩니다. B2가 다 막지 못한 경우입니다(일련번호는 모의). | 같은 문제 |
> | R3 | 높음 | 일련번호가 없고, 먼저 복사한 부분이 비어 있을 때 | 비교할 것이 없는데 같은 디스크로 봅니다. 역시 B2의 빈틈입니다. | 같은 문제 |
> | R4 | 높음 | 증거가 이미지 파일이고 그 파일을 쓰기 가능하게 마운트한 뒤 그 안에 결과를 저장할 때, 또는 증거가 디스크 위에 만든 루프 장치일 때 | 증거의 내용이 바뀝니다. A1이 다 막지 못한 경우입니다. | 같은 문제 |
> | R5 | 높음 | 저장 위치가 btrfs이고, 그 위의 btrfs 이미지를 마운트해 둔 PC에서(LXD 등) | 실제 장치의 복제가 `RecursionError`로 모두 실패합니다. A1의 수정이 만든 문제입니다. | 정상 |
> | R6 | 중간 | 진행 기록이 손상된 상태에서 다른 디스크를 같은 증거로 복제할 때 | 멀쩡한 옛 복제본을 덮어씁니다. DFC 이미저에서는 B6의 수정이 만든 문제입니다. | DFC 이미저는 오류로 멈춤, ddrescue는 같은 문제 |

| 심각도 | 뜻 | 건수 |
| --- | --- | --- |
| 치명 | 원본에 쓰거나, 틀린 복제본을 정상으로 보고함 | 3 |
| 높음 | 등록한 증거나 결과가 망가지거나, 빠진 것을 알리지 않음 | 10 |
| 중간 | 작업이 이유 없이 실패하거나 끝나지 않음, 또는 보호가 한 겹 모자람 | 7 |
| 낮음 | 결과에 거의 영향이 없음 | 2 |

## v0.3.1을 쓰던 사람이 확인할 것

1. **고장 나는 디스크를 ‘DFC 이미저’로 복제했다면(B1)** 읽지 못한 곳이 0으로 채워진 채 ‘확보’로 적혀 있을 수 있습니다. 원본을 연결하고 v0.3.2에서 같은 증거로 ‘이미징 시작’을 다시 누르세요. 이미 복사한 부분을 원본과 끝까지 비교합니다. 다르면 새 복제본을 `ev<번호>.dfc.dd`로 만들고 옛 파일은 그대로 둡니다. GNU ddrescue와 E01로 만든 복제본은 이 결함과 관계없습니다.
2. **실제 디스크를 증거로 등록했고, 그 디스크의 btrfs·LVM·LUKS·RAID에 DFC 데이터 폴더가 있었다면(A1)** 결과가 원본 디스크에 저장됐을 수 있습니다.
3. **분석 도중 디스크가 가득 찬 적이 있다면(C7)** 이미지에서 꺼낸 파일(레지스트리, 이벤트 로그 등)이 반쪽만 증거로 등록됐을 수 있습니다. 그 파일의 크기를 이미지 안의 원래 크기와 비교하세요.

## A. 원본 보호

| # | 심각도 | 이런 상황에서 | 이렇게 잘못될 수 있었습니다 | v0.3.2 | 확인 |
| --- | --- | --- | --- | --- | --- |
| A1 | 치명 | `/dev/sdX`를 증거로 등록했는데, 저장 폴더(기본값 `data/` 포함)가 같은 디스크의 btrfs, LVM, LUKS, RAID, 루프 장치나 overlay 위에 있을 때 | ‘다른 디스크’로 보고 결과를 원본 디스크에 썼습니다. 복구하려던 삭제 파일을 덮어쓸 수 있습니다. | 저장 위치 아래의 실제 디스크까지 따라가서 비교합니다. 어느 디스크인지 알 수 없으면 저장하지 않습니다. | btrfs는 실제(마운트한 원본에 복제본이 생김 → 거부). LVM·RAID·LUKS는 모의 |
| A2 | 높음 | ddrescue로 만든 복제본을 증거로 등록한 뒤 DFC 이미저도 돌릴 때(두 엔진이 같은 `ev<번호>.dd`를 씀), 또는 API로 저장 경로를 직접 지정할 때 | 등록한 다른 증거, 사용자의 다른 파일, DFC 데이터베이스를 확인 없이 덮어썼습니다. 원본이 그사이 바뀌었으면 등록한 복제본의 해시가 달라졌습니다. | 등록한 증거와 데이터베이스에는 쓰지 않습니다. 사건 폴더 밖에 이미 있는 파일도 덮어쓰지 않습니다. 엔진마다 파일을 따로 씁니다. | 실제 |
| A3 | 중간 | TestDisk로 파티션을 교차 확인할 때 | TestDisk가 분석만 해도 증거를 쓰기 가능으로 열었습니다. 실제로 바뀐 적은 관찰하지 못했지만, 원본 보호를 TestDisk의 동작에 맡긴 상태였습니다. | 커널(Landlock)이 쓰기를 막고 TestDisk는 읽기 전용으로 계속합니다. Linux 5.13보다 오래된 커널에서는 전과 같습니다. | 실제(시스템 호출 추적: 쓰기 열기 성공 1 → 0) |
| A4 | 중간 | 등록한 증거 파일 자리에 다른 파일을 가리키는 링크가 놓였을 때 | 링크를 따라가 다른 파일의 분석 결과를 그 증거의 결과로 기록했습니다. | 링크면 열지 않고 이유를 보입니다. | 실제 |

## B. 디스크 복제

| # | 심각도 | 이런 상황에서 | 이렇게 잘못될 수 있었습니다 | v0.3.2 | 확인 |
| --- | --- | --- | --- | --- | --- |
| B1 | 치명 | 불량 섹터가 있는 디스크를 DFC 이미저로 복제할 때. 커널은 불량 섹터 앞까지만 돌려주고 오류를 내지 않는 경우가 있습니다. | 덜 읽힌 나머지를 0으로 채우고 ‘확보’로 적었습니다. 불량이 있는데 없다고 보고합니다. | 요청한 만큼 읽히지 않으면 실패로 보고 섹터 단위로 다시 읽습니다. | 실제(루프 장치: 28,672바이트를 잘못 ‘확보’ → 0) |
| B2 | 치명 | 멈춘 복제를 이어서 하는데 `/dev/sdb`가 그사이 다른 디스크가 됐을 때, 또는 끝난 복제를 다른 디스크로 다시 할 때 | 두 디스크가 섞인 파일을 ‘완료’로 보고하거나, 다른 디스크인데 옛 결과를 ‘완료’로 돌려줬습니다. ddrescue도 같았습니다. | 일련번호, 크기, 수정 시각이나 내용으로 같은 원본인지 확인하고 다르면 멈춥니다. | 실제(파일), 장치 일련번호는 모의 |
| B3 | 높음 | 복제본 파일만 지우고 진행 기록(map)이 남았을 때 | 전부 0인 파일(DFC)이나 빈 파일(ddrescue)을 ‘완료’로 보고했습니다. | 복제본이 없으면 진행 기록을 쓰지 않고 처음부터 복제합니다. | 실제 |
| B4 | 높음 | 복제 중 저장 디스크가 가득 찼을 때 | 진행 기록이 0바이트로 망가져, 공간을 비워도 `JSONDecodeError`로 계속 실패했습니다. 쓰기 오류를 읽기 오류와 구분하지 않아 빈 공간 부족이 불량 섹터로 기록될 수도 있었습니다(이 부분은 모의로만 확인). | 쓰기 오류면 작업을 끝냅니다. 공간을 비우고 다시 누르면 이어서 끝냅니다. | 실제(크기를 바꿔 가며 14번) |
| B5 | 중간 | 사건 데이터베이스도 같은 디스크에 있을 때(기본 설정) 디스크가 가득 차면 | ‘실패’를 기록하지 못해 DFC를 다시 켤 때까지 ‘실행 중’으로 보였습니다. | 실패를 바로 보이고, 공간이 생기면 기록합니다. | 실제 |
| B6 | 중간 | 전원이 꺼지는 등으로 진행 기록이 잘렸을 때 | 설명 없는 오류로 실패하고, 화면에서는 다시 할 방법이 없었습니다. | 사건 폴더에서는 처음부터 다시 복제합니다. 직접 지정한 위치에서는 이유를 알리고 멈춥니다. | 실제 |
| B7 | 중간 | 복제 중 DFC가 꺼졌을 때 | 구간이 끝날 때만 진행을 저장해서, 약한 디스크를 처음부터 다시 읽어야 했습니다(4.4 MB 중 0 MB 보존). | 5초마다 저장하고, 기록은 통째로 바꿔 씁니다(4.4 MB 중 3.3 MB 보존). | 실제(강제 종료) |
| B8 | 낮음 | 크기가 512바이트로 나누어떨어지지 않는 파일의 마지막 섹터를 읽지 못할 때 | ‘확보 + 불량’이 원본 크기보다 크게 나왔습니다. | 실제 크기만큼만 셉니다. | 모의 |

## C. 손상 파일 처리

| # | 심각도 | 이런 상황에서 | 이렇게 잘못될 수 있었습니다 | v0.3.2 | 확인 |
| --- | --- | --- | --- | --- | --- |
| C1 | 높음 | 이미지가 중간에 잘렸을 때 | 잘린 곳에 있던 파일 하나 때문에 삭제 파일 목록이 열리지 않고, 읽을 수 있는 파일까지 복구 전체가 실패했습니다. | 읽을 수 있는 파일은 복구하고, 못 읽은 파일은 이름과 이유를 남깁니다. | 실제 |
| C2 | 높음 | 폴더 하나가 손상됐을 때 | 그 안의 파일이 목록, 타임라인, 분석에서 빠졌는데 ‘완료’로만 보였습니다. | ‘완료 · 빠진 항목 N’으로 보이고 폴더 이름을 적습니다. | 실제(ext4 폴더 손상) |
| C3 | 높음 | 이미지 안의 파일 하나가 손상됐을 때(브라우저 기록, 문서 등) | 아티팩트 분석 전체가 실패했습니다. 일부 오류는 저장만 하고 화면에 보이지 않았습니다. | 나머지를 끝까지 분석하고, 읽지 못한 항목을 화면과 보고서에 보입니다. | 실제 |
| C4 | 높음 | 이벤트 로그(EVTX)가 손상되거나 잘렸을 때 | 레코드 179개를 잃고 ‘1개’로 세거나, 64 KB 묶음 6개가 없는데 아무 말도 하지 않았습니다. | 잃은 레코드와 묶음 수를 세어 보입니다. | 실제(공개 표본을 손상시킴) |
| C5 | 높음 | 파티션을 찾는 중 손상됐거나 우연히 ext처럼 보이는 섹터를 만났을 때(무작위 데이터에서는 약 64 MB마다 한 번) | 파티션 찾기 전체가 실패해 찾을 수 있던 파티션도 나오지 않았습니다. | 구조가 맞는 것만 후보로 삼습니다. 앞쪽 ext 슈퍼블록이 없으면 백업으로 시작 위치를 계산합니다. | 실제(mke2fs 배치 7가지) |
| C6 | 높음 | 타임라인을 다시 만드는 중 실패할 때(증거 파일이 없거나 디스크가 가득 참) | 먼저 지우고 시작해서 이전 타임라인이 사라졌습니다(12개 → 0개). | 새 결과를 다 만든 뒤 한 번에 바꿉니다. | 실제 |
| C7 | 높음 | 이미지에서 파일을 꺼내는 중 디스크가 가득 찼을 때 | 다음 실행에서 반쪽 파일을 온전한 증거로 등록하고 해시까지 매겼습니다(1,118,208바이트 중 512,000바이트). | 다 쓴 파일만 증거로 등록하고, 저장 실패는 작업 실패로 알립니다. | 실제 |
| C8 | 중간 | ext4 슈퍼블록이 손상돼 크기가 터무니없을 때 | 블록 맵이 끝나지 않았습니다(16 MB 이미지에서 25초 넘게). | 이미지에 실제로 있는 블록만 그립니다(0.1초). | 실제 |
| C9 | 중간 | 사건의 증거 하나를 읽을 수 없을 때(옮김, 뽑힘, 손상) | 사건 검색 전체가 오류 500으로 끝났습니다. | 나머지를 검색하고 ‘빠졌을 수 있음’ 줄을 보입니다. | 실제 |
| C10 | 낮음 | 저장해 둔 블록 맵 파일이 잘렸을 때 | 그 증거의 블록 맵이 계속 오류 500이었습니다. 원본과 결과에는 영향이 없습니다. | 다시 계산합니다. | 실제 |

## 회귀 시험

결함마다 지키는 시험입니다. `backend/tests/`에 있습니다.

| # | 파일 | 시험 |
| --- | --- | --- |
| A1 | `test_linux.py` | `test_disks_below_lvm_btrfs_and_loop_are_found`, `test_results_never_go_to_the_disk_they_come_from`, `test_the_mount_table_names_this_folder`, `test_nothing_is_written_to_a_mounted_file_system_of_the_source` |
| A2 | `test_output_protection.py` | `test_an_image_job_never_overwrites_other_evidence_or_foreign_files`, `test_recovery_and_carving_do_not_replace_existing_files`, `test_recovered_file_that_became_evidence_is_protected_inside_the_case_folder`, `test_a_finished_copy_can_be_evidence_and_the_job_run_again` |
| A3 | `test_linux.py` | `test_a_confined_engine_can_only_write_in_its_own_folder`, `test_testdisk_opens_the_evidence_read_only`, `test_without_landlock_the_command_still_runs` |
| A4 | `test_linux.py` | `test_evidence_replaced_by_a_link_is_not_followed` |
| B1 | `test_interrupted.py` | `test_a_short_read_is_not_taken_for_a_complete_one` |
| B2 | `test_output_protection.py` | `test_a_copy_is_only_continued_from_its_own_source`, `test_ddrescue_only_continues_its_own_copy` |
| B3 | `test_output_protection.py` | `test_a_copy_is_only_continued_from_its_own_source`, `test_ddrescue_only_continues_its_own_copy` |
| B4 | `test_interrupted.py` | `test_a_full_disk_is_not_recorded_as_bad_sectors` |
| B5 | `test_stability.py` | `test_a_job_that_cannot_store_its_end_is_not_shown_as_running` |
| B6 | `test_interrupted.py` | `test_a_damaged_progress_map`, `test_what_older_versions_left_is_only_replaced_in_the_case_folder` |
| B7 | `test_interrupted.py` | `test_a_copy_goes_on_after_dfc_was_killed` |
| B8 | `test_interrupted.py` | `test_the_last_partial_sector_is_copied_or_marked` |
| C1 | `test_interrupted.py` | `test_an_image_that_was_cut_off_still_gives_what_is_left`, `test_recovery_of_nothing_is_a_failure` |
| C2 | `test_interrupted.py` | `test_an_unreadable_folder_is_named` |
| C3 | `test_partial_results.py` | `test_damaged_artifacts_are_reported_and_the_rest_is_kept`, `test_damaged_browser_database_is_named` |
| C4 | `test_interrupted.py` | `test_a_damaged_block_of_an_event_log_costs_only_its_own_records`, `test_an_event_log_that_was_cut_off_says_so` |
| C5 | `test_core.py` | `test_partition_scan_is_not_fooled_by_the_two_byte_ext_magic`, `test_partition_scan_finds_real_ext_layouts` |
| C6 | `test_partial_results.py` | `test_a_failed_run_keeps_the_events_of_the_last_good_one` |
| C7 | `test_partial_results.py` | `test_our_own_failure_ends_the_job_instead_of_becoming_a_note` |
| C8 | `test_interrupted.py` | `test_a_block_count_beyond_the_image_does_not_hang` |
| C9 | `test_partial_results.py` | `test_search_continues_past_unreadable_evidence` |
| C10 | `test_interrupted.py` | `test_a_damaged_block_map_cache_is_computed_again` |

## v0.3.2 후보에만 있는 것

Windows 작업 브랜치의 수정을 옮기면서 세 가지를 더했습니다. 이 수정은 그 브랜치에도 필요합니다.

- **장치를 ddrescue로 복제하다 끊긴 경우.** ddrescue는 복제본을 조금씩 키우는데, Windows 작업 브랜치는 ‘크기가 다르니 다른 디스크’라며 이어서 하기를 거부합니다. 그 브랜치에서 재현했습니다.
- **v0.3.1에서 멈춘 복제.** 화면에서는 파일 이름을 바꿀 수 없으므로, 맞는 복제본은 같은 파일에 이어서 쓰고 맞지 않으면 새 이름으로 만듭니다.
- **NTFS가 아닌 이미지의 아티팩트 분석.** 손상된 폴더를 여기서도 알립니다.

## 넣지 않은 것

세 분류에 들지 않거나 아직 수정이 없어서 후보에 넣지 않은 v0.3.1의 결함입니다. 끝의 하나를 빼면 Windows 작업 브랜치에는 수정이 있습니다.

- 실습 이미지: `gdisk` 꾸러미가 없으면 만들지 못하는데 설치 가이드에 빠져 있습니다. 시스템에 설치한 libfaketime을 찾지 못해 만들 때마다 이미지의 바이트가 달라집니다(정답과 채점에는 영향 없음).
- 한글로 약 80자가 넘는 파일 이름 하나 때문에 복구 전체가 ‘File name too long’으로 실패합니다.
- PhotoRec 작업을 다시 하면 가장 오래된 보고서를 읽어 결과가 덜 나올 수 있습니다.
- 내용이 모두 0인 삭제 파일(TRIM 등)도 복구 가능성 A로 보일 수 있습니다.
- FAT·dpkg 시각의 시간대 가정, 분석 개수 상한(메타데이터 2,000개, IOC 50개 등)을 화면에 알리지 않습니다.
- 타임라인 CSV 버튼이 화면을 바꾸고, 검색에서 `%`와 `_`가 와일드카드로 동작합니다.
- 잘린 PCAP은 네트워크 분석 전체가 실패합니다. 이유는 화면에 나오며, 어느 브랜치에도 수정이 없습니다.
