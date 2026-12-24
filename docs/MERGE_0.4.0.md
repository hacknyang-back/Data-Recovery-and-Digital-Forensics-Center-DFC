# v0.4.0: 두 판을 합친 대조표

Linux판 v0.3.2(`main`, `440f907`)와 Windows 개발판(`feature/windows-edition`, `a9cd08f`)은 v0.3.1(`9fae209`)에서 갈라져 따로 고쳐졌습니다. 이 문서는 양쪽에서 고친 것 하나하나가 합친 코드의 어디에 있고 어느 시험이 지키는지 적습니다. 어떻게 찾았는지는 [갈라진 두 판을 합치기](LESSONS_v0.4.0.md)에 있습니다.

- 코드는 `파일.함수`로 적었습니다. `imaging._answers`는 `backend/dfc/imaging.py`의 `_answers`입니다. 시험은 `backend/tests/`에 있습니다.
- 여기 적은 함수와 시험이 실제로 있는지는 `test_the_merge_table_names_real_code_and_tests`가 확인합니다. 이름을 바꾸거나 지우면 실패합니다.
- **L** 표시는 Linux에서만 도는 시험입니다(Windows에서 꺼 둔 실제 장치 경로의 시험 포함). 합친 코드로 Ubuntu 22.04에서 돌려 모두 통과했습니다(2026-12-25, root가 필요한 것은 root로. [결과](TEST_REPORT.md)).

## 합치면서 살리거나 고친 것

| 무엇 | 왜 빠졌거나 잘못됐나 | 지금 | 시험 |
| --- | --- | --- | --- |
| 다시 만들기에 실패해도 이전 타임라인이 남는지 보는 시험(C6) | main에만 있었음. 코드는 양쪽에 있었지만 Windows판에서는 이 상황을 지키는 시험이 없었음 | 되살림 | `test_a_failed_run_keeps_the_events_of_the_last_good_one` |
| v0.3.1 사건의 ‘읽지 못한 항목’ 내용 | v0.3.1은 `partitions[].windows.errors`에 저장함. Windows판은 개수만 세고 화면에 내용을 보이지 않음 | `Artifacts.tsx`가 두 곳을 모두 보임 | `test_errors_that_v031_stored_without_showing_them_are_counted` (개수와 보고서. 화면은 사람이 확인) |
| ‘빠진 부분’ 이름표 | Windows판은 상한이 아닌 것도 ‘상한’이라고 부름 | main의 이름으로 바꿈 | 없음(문구) |
| Easy 마법사가 의심스러운 복제본을 증거로 등록 | **어느 한쪽만 보면 문제가 아님.** Windows판은 복제가 끝나면 복제본을 다음 단계의 증거로 등록하고, 0.3.2는 끝난 복제본을 나중에 이어 채우며(B13) 등록한 증거에는 쓰지 않음(A2). 둘이 만나면 끝부분을 못 읽은 복제본을 영영 이어 채울 수 없음 | 경고가 있는 복제본은 등록하지 않고, 화면에 그렇게 적음 | `test_screens_in_a_browser` (`easy: copy of a USB stick`) |
| 원본이 뽑혔는지 묻기(T1), 끝난 복제본의 해시(S1) | `posix_fadvise`와 `preadv2`는 Linux에만 있음. Windows에서는 메모리에 남은 내용으로 답할 수 있었음 | Windows는 버퍼링 없이 디스크에서 읽음: `winplat.read_from_disk`, `winplat.forget`, `imaging.forget_closed` | `test_a_source_that_is_gone_goes_on_answering_from_memory`, `test_the_hash_of_a_copy_is_read_from_the_disk`, `test_reading_from_the_disk_gives_exactly_what_was_asked_for` |
| 줄바꿈 | `.gitattributes`가 없어, Windows의 기본 git 설정으로 받으면 셸 스크립트와 패치의 줄바꿈이 바뀌어 엔진 빌드가 깨짐 | 모든 PC에서 LF | 없음(엔진 빌드로 확인) |
| 버전 번호 | 다섯 파일에 따로 적혀 있고 Windows판은 0.3.1에 머물러 있었음 | 모두 0.4.0 | `test_the_version_is_the_same_everywhere` |

## 합친 코드를 독립 검토해 고친 것

서로의 결론을 모르는 검토자(AI 서브 에이전트) 둘이 합친 코드를 처음부터 보았습니다. 하나는 ‘빠지거나 약해진 수정이 있는가’, 다른 하나는 ‘증거나 결과를 망칠 길이 있는가’를 물었습니다. 병합에서 빠진 수정은 더 나오지 않았고, 아래 문제가 나왔습니다.

| 심각도 | 이런 상황에서 | 이렇게 잘못됐습니다 | 어디에 있었나 | 지금 | 시험 |
| --- | --- | --- | --- | --- | --- |
| 치명 | Windows에서 `disk{1}.img`나 `usb[1].img`를 ddrescue, E01, TestDisk로 다룰 때 | Cygwin 엔진이 `{1}`과 `[1]`을 무늬로 풀어 옆의 `disk1.img`를 열었습니다. 다른 디스크를 복제하거나, 저장 위치 옆의 증거를 덮어쓸 수 있었습니다. | Windows판 | 모든 엔진이 인자를 적힌 그대로 받음(`engines._as_written`) | `test_an_engine_opens_the_file_that_was_named_and_not_its_neighbour`, `test_labs_are_identical_when_the_data_folder_has_spaces_and_korean` |
| 높음 | E01 증거를 다시 복제할 때 | 컨테이너의 바이트만 옮긴 `.dd`가 ‘원본과 해시 일치’가 됐지만 아무것도 열 수 없고, 나뉜 E01은 `.E02`부터 빠졌습니다. | 양쪽 | 이유를 말하고 복제하지 않음(`services._copy_with`) | `test_an_e01_is_not_copied_as_if_it_were_a_disk` |
| 높음 | Windows에서 원본에 불량 섹터가 있을 때 | 불량 섹터에서 복제가 멈춰 그 뒤를 얻을 수 없었습니다. | **첫 검토의 지적(아래 ‘잠긴 원본’)을 고치다가 만든 문제.** 두 번째 검토가 찾음 | 잠겨 있는지를 Windows에 따로 물어 불량과 구분(`winplat.locked`) | `test_a_bad_sector_is_skipped_whatever_python_calls_the_error` |
| 중간 | 원본의 일부를 다른 프로그램이 잠그고 있을 때 | 잠긴 곳을 불량 섹터로 적고 끝냈습니다. | 양쪽 | 멈추고 알림. 다시 시작하면 이어서 함 | `test_a_part_that_another_program_has_locked_is_no_bad_sector` |
| 중간 | 저장할 진행 기록과 같은 이름의 파일이 증거로 등록돼 있을 때(API) | 그 증거를 진행 기록으로 덮어썼습니다. | 양쪽 | 거부(`imaging.image`) | `test_evidence_with_the_name_of_a_progress_map_is_kept` |
| 중간 | 진행 기록을 다른 프로그램이 열고 있고 디스크가 가득 찼을 때 | 기록 위에 바로 덮어쓰다가 반쪽만 남을 수 있었습니다(B4, B7이 약해진 곳). | Windows판 | 옛 기록을 그대로 두고 복제를 계속함. 끝날 때까지 바꾸지 못하면 멈추고 알림(`imaging._save_map`) | `test_a_progress_map_that_is_open_elsewhere_is_never_half_written` |
| 중간 | 못 읽은 곳이 있는 복제본 | 상태가 그냥 ‘완료’로 보이고, 새로 복제할 단추가 없었습니다. | 양쪽 | ‘빠진 항목’으로 세고(`jobs.gaps`) 단추를 보임 | `test_a_copy_with_holes_is_not_just_done` |
| 낮음 | 원본 확인을 파일 경로로 다시 열어서 할 때 | 뽑혔다가 다시 연결된 디스크를 원래 열어 둔 것으로 볼 수 있었습니다. | 합치면서 새로 만든 코드 | 이미 열어 둔 파일에 물음(`winplat.read_from_disk`) | `test_the_open_file_is_asked_and_not_what_is_at_its_path_now` |
| 낮음 | Easy 마법사에서 복제가 끝나기 전에 ‘다음’을 누를 때 | 말없이 원본으로 작업했습니다. | Windows판 | 끝날 때까지 다른 단계로 갈 수 없음 | 없음 |

고친 것만 다시 본 세 번째 검토에서는 증거나 복제본을 망칠 길이 더 나오지 않았습니다. 작은 문제 네 가지(잠금을 확인하느라 고장 난 곳을 두 번 읽음, 진행 기록을 다른 프로그램이 오래 열면 복제가 멈춤, Ex01은 거부하지 않음, 마법사의 ‘이전’ 단추)를 더 고쳤고 위 표는 그 뒤의 모습입니다.

검토는 이 표의 잘못도 찾았습니다. 한쪽에서만 도는 시험을 양쪽이라고 적은 곳이 있었습니다. `test_the_merge_table_names_real_code_and_tests`는 이름이 있는지만 볼 뿐, 그 시험이 정말 그 수정을 지키는지는 알지 못합니다.

지키는 시험이 없는 보호도 알아 두세요. 폴더의 `fsync`(`imaging.names_to_disk`)를 지워도 실패하는 시험이 없습니다. main도 같습니다.

## 0.3.2에서 고친 것

### 원본 보호

| # | 코드 | Windows에서는 | 시험 |
| --- | --- | --- | --- |
| A1, R5, S4 같은 디스크에 저장 거부 | `safety.check_output_dir`, `safety._disks_of_file`, `safety._mount_of` | 실제 장치를 열기 전에 거부(`safety.require_device_access`). 켜더라도 두 디스크를 확실히 알 때만 허용: `safety._refuse_same_windows_disk` | L `test_disks_below_lvm_btrfs_and_loop_are_found`, `test_a_btrfs_image_that_lies_on_btrfs`, `test_results_never_go_to_the_disk_they_come_from`, `test_the_mount_that_holds_a_path`, `test_the_mount_table_names_this_folder`, `test_nothing_is_written_to_a_mounted_file_system_of_the_source`, `test_a_copy_onto_btrfs_that_holds_a_mounted_btrfs_image`; Windows `test_device_output_needs_two_known_and_different_disks`, `test_real_devices_are_refused_with_the_reason_before_anything_opens_them` |
| A2 다른 증거, 데이터베이스, 남의 파일을 덮어쓰지 않음 | `safety.refuse_protected`, `safety.check_output_file`, `imaging.refuse_foreign_output`, `imaging.keep_evidence` | 같음. 정션, 대체 스트림, 장치 이름도 거부 | `test_an_image_job_never_overwrites_other_evidence_or_foreign_files`, `test_recovery_and_carving_do_not_replace_existing_files`, `test_recovered_file_that_became_evidence_is_protected_inside_the_case_folder`, `test_a_finished_copy_can_be_evidence_and_the_job_run_again`, `test_a_stopped_copy_that_became_evidence_is_kept`, `test_a_finished_ddrescue_copy_can_be_evidence`, `test_outputs_that_would_reach_the_evidence_are_refused` |
| A3 TestDisk는 증거를 쓰기로 열 수 없음 | `readonly.confine`, `engines.writes_only_in` (Landlock) | `winplat.deny_writes`: 쓰기 공유를 막은 채로 엔진을 돌림 | L `test_a_confined_engine_can_only_write_in_its_own_folder`, `test_testdisk_opens_the_evidence_read_only`, `test_without_landlock_the_command_still_runs`; Windows `test_testdisk_cannot_get_write_access_to_the_evidence`, `test_deny_writes_holds_and_lets_go` |
| A4 증거 자리에 놓인 링크를 따라가지 않음 | `safety.unchanged_link` | 같음(정션 포함) | L `test_evidence_replaced_by_a_link_is_not_followed`; `test_evidence_swapped_for_a_link_is_not_followed` |
| A5 분석이 꺼낸 파일도 같은 규칙 | `services.derive_evidence` | 같음 | `test_files_taken_out_of_an_image_obey_the_same_rule` |
| A6, R4 마운트한 증거 이미지 안에 저장하지 않음 | `safety.check_output_dir`, `safety._file_id`, `safety._refuse_inside_evidence`, `winplat.backing_files` | 처음 합쳤을 때 Windows에는 이 보호가 없었음. `efc4e03`에서 더함 | L `test_a_mounted_evidence_image_is_not_written_to`, `test_results_never_go_into_another_mounted_evidence_image`; Windows `test_no_results_inside_an_attached_image_that_is_evidence`, `test_an_unknown_disk_is_refused_and_another_folder_suggested` |

### 디스크 복제

| # | 코드 | 시험 |
| --- | --- | --- |
| B1 덜 읽힌 곳을 정상으로 적지 않음 | `imaging._read` | `test_a_short_read_is_not_taken_for_a_complete_one` |
| B2, R2, R3 다른 원본을 이어 쓰지 않음 | `imaging.check_same_source`, `imaging._is_other_disk`, `imaging._compare`, `imaging.source_id`; Windows의 변경 시각은 `winplat.change_time` | `test_a_copy_is_only_continued_from_its_own_source`, `test_ddrescue_only_continues_its_own_copy`, `test_another_disk_is_noticed_whatever_the_dock_says`, `test_another_serial_number_asks_for_a_full_comparison`, `test_a_clone_with_a_few_other_files_is_another_disk`, `test_a_file_that_was_exchanged_is_noticed_even_with_the_same_time`, `test_the_same_data_so_far_is_the_same_copy`, `test_a_place_that_failed_since_does_not_end_the_copy` |
| B2, S8 끝난 복제본의 해시를 등록한 해시와 비교, 일부만 비교했으면 알림 | `services._against_registered` | `test_a_finished_copy_is_compared_with_the_registered_hash`, L `test_a_copy_continued_on_a_disk_with_bad_sectors_says_what_was_compared`; `test_a_hash_that_was_finished_during_the_copy_is_compared`, `test_a_copy_with_gaps_has_no_hash_to_compare` |
| S7, T2 약해진 디스크에서도 이어 하기 | `imaging._samples`, `imaging._same` | `test_a_ddrescue_copy_is_continued_on_a_disk_that_got_worse`, `test_a_disk_whose_start_has_died_since`, `test_comparing_gives_up_on_a_disk_that_fails_everywhere` |
| B3 복제본이 지워졌으면 처음부터 | `imaging.image`, `adapters.ddrescue_image` | `test_a_copy_is_only_continued_from_its_own_source`, `test_ddrescue_only_continues_its_own_copy` |
| B4 저장 디스크가 가득 차면 실패, 불량으로 적지 않음 | `imaging._copy`, `imaging._save_map` | `test_a_full_disk_is_not_recorded_as_bad_sectors`, `test_a_disk_that_was_full_from_the_start` |
| B5 끝을 저장하지 못한 작업이 ‘실행 중’으로 남지 않음 | `jobs._until_saved` | `test_a_job_that_cannot_store_its_end_is_not_shown_as_running` |
| B6, R6 망가진 진행 기록: 옛 복제본을 두고 새 이름으로 | `imaging.damaged_map`, `imaging._load_map`, `services._copy_names` | `test_a_copy_with_a_damaged_progress_map_is_kept`, `test_a_copy_that_cannot_be_continued_is_kept_and_a_new_one_made`, `test_a_map_that_says_more_than_the_image_holds_is_not_believed`, `test_what_older_versions_left_is_not_replaced` |
| B7, R1, S6 진행 기록이 이미지보다 앞서지 않음 | `imaging._copy`, `imaging._save_map`, `imaging.sync`, `imaging.names_to_disk` | `test_a_copy_goes_on_after_dfc_was_killed`, `test_after_a_power_cut_nothing_is_missing`, `test_a_finished_ddrescue_copy_survives_a_power_cut` |
| B8 512로 나누어떨어지지 않는 끝 | `imaging._copy` | `test_the_last_partial_sector_is_copied_or_marked` |
| B9 E01이 못 읽은 섹터를 알림 | `adapters.ewf_unread` | `test_an_e01_names_what_could_not_be_read` |
| B10, S1 디스크에 실제로 쓰인 것만 완료, 세 엔진 모두 | `imaging.sync`, `imaging.to_disk`, `imaging.forget`, `imaging.forget_closed` | `test_output_that_is_lost_later_ends_the_job`, `test_ddrescue_output_that_is_lost_later_ends_the_job`, `test_the_hash_of_a_copy_is_read_from_the_disk`, `test_a_disk_that_failed_and_is_read_only_now_says_what_happened`; L `test_an_output_disk_that_loses_data_later` |
| B11 ddrescue가 답을 기다리지 않음 | `adapters.ddrescue_image` | `test_ddrescue_is_not_left_waiting_for_an_answer` |
| B12 ddrescue 복제본의 길이 | `adapters.ddrescue_image` | `test_a_ddrescue_copy_is_as_long_as_the_disk` |
| B13, S2, T1 뽑힌 원본을 불량으로 적지 않음 | `imaging._answers`, `imaging._in_memory`, `imaging.unread_end`; Windows는 `winplat.read_from_disk` | `test_a_disk_that_was_unplugged_is_not_full_of_bad_sectors`, `test_an_unplugged_disk_is_noticed_in_the_second_pass_too`, `test_a_copy_without_the_end_of_the_disk_says_so_and_goes_on`, `test_the_part_at_the_end_that_was_not_read`, `test_a_source_that_is_gone_goes_on_answering_from_memory`(양쪽에 하나씩); L `test_what_linux_has_in_memory` |
| B14, S3 한 파일에 한 작업만 | `services._writing`, `imaging.Busy` | `test_two_jobs_do_not_write_to_one_file`, `test_an_e01_can_be_made_during_a_copy` |
| B15, S5, T3, T4, T5 ‘새 파일로 처음부터 복제’ | `services._image`, `services._copies`, `services._copy_names`; 화면은 `Recovery.tsx`와 `Edu.tsx`의 `CopyAnew` | `test_a_changed_source_can_be_copied_anew`, `test_the_copy_of_the_right_disk_is_found_again`, `test_deleting_an_older_copy_changes_nothing`, `test_new_file_pressed_twice_makes_one_file`, `test_a_file_name_of_your_own_and_a_new_file_exclude_each_other`; 단추는 Easy 화면만 `test_screens_in_a_browser`가 누름. 이미징 화면의 단추는 시험이 없음(코드는 main과 같음) |
| 네 번째 재검토 1: 해시가 다르거나 일부만 비교한 복제본에도 새로 복제하는 단추 | `services._against_registered`, `Recovery.tsx`, `Edu.tsx` | `test_a_finished_copy_is_compared_with_the_registered_hash`, `test_screens_in_a_browser` |
| 네 번째 재검토 2: 등록한 뒤 바뀐 증거의 E01 | `services._against_registered`, `services._copy_with` | `test_an_e01_is_compared_with_the_registered_hash_too` |
| 장치를 ddrescue로 복제하다 끊긴 경우 | `imaging.check_same_source` | L `test_an_interrupted_ddrescue_copy_of_a_device_is_continued` |

### 손상된 파일

| # | 코드 | 시험 |
| --- | --- | --- |
| C1 잘린 이미지에서 읽을 수 있는 파일은 복구 | `services._recover`, `disk.recover` | `test_an_image_that_was_cut_off_still_gives_what_is_left`, `test_recovery_of_nothing_is_a_failure` |
| C2 못 읽은 폴더를 알림 | `services.walk_noted` | `test_an_unreadable_folder_is_named`, `test_an_unreadable_folder_is_counted_in_every_result` |
| C3 손상된 파일 하나가 분석 전체를 멈추지 않음 | `services.attempt`, `services._artifacts` | `test_damaged_artifacts_are_reported_and_the_rest_is_kept`, `test_damaged_browser_database_is_named` |
| C4 이벤트 로그에서 잃은 기록을 셈 | `windows.evtx` | `test_a_damaged_block_of_an_event_log_costs_only_its_own_records`, `test_an_event_log_that_was_cut_off_says_so` |
| C5 우연히 ext처럼 보이는 섹터 | `carve.scan_partitions`, `carve._ext_superblock` | `test_partition_scan_is_not_fooled_by_the_two_byte_ext_magic`, `test_partition_scan_finds_real_ext_layouts` |
| C6 다시 만들다 실패해도 이전 타임라인이 남음 | `services.replace_events` | `test_a_failed_run_keeps_the_events_of_the_last_good_one`, `test_a_failed_write_releases_the_database_and_keeps_the_old_timeline` |
| C7 반쪽만 저장된 파일을 증거로 등록하지 않음 | `services.derive_evidence`, `services.StorageError` | `test_our_own_failure_ends_the_job_instead_of_becoming_a_note` |
| C8 끝나지 않던 블록 맵 | `disk.block_map` | `test_a_block_count_beyond_the_image_does_not_hang` |
| C9 증거 하나를 못 읽어도 검색은 계속 | `api.search` | `test_search_continues_past_unreadable_evidence` |
| C10 잘린 블록 맵 파일은 다시 계산 | `api.blockmap` | `test_a_damaged_block_map_cache_is_computed_again` |

## Windows 개발판에서 고친 것

| 무엇 | 코드 | 시험 |
| --- | --- | --- |
| 실제 장치는 열기 전에 거부 | `safety.require_device_access`, `winplat.device_path` | `test_real_devices_are_refused_with_the_reason_before_anything_opens_them`, `test_device_names_are_recognised_from_the_text`, `test_device_names_relative_to_a_drive_are_refused`, `test_device_names_in_an_address_are_never_looked_up` |
| 정션, 하드 링크, 대체 스트림, 예약 이름을 거친 저장 거부 | `safety.check_output_file`, `safety._check_windows_output_name`, `winplat.is_reparse`, `winplat.stream_path` | `test_outputs_that_would_reach_the_evidence_are_refused`, `test_output_folder_rules`, `test_reparse_points_are_seen_and_not_written_through`, `test_streams_and_extended_paths`, `test_a_nul_byte_in_an_output_path_is_refused` |
| 임시 폴더를 지울 때 정션을 따라 증거로 들어가지 않음 | `adapters.unlink_folder` | `test_cleaning_temp_folders_never_follows_a_junction_into_evidence` |
| 이름, 크기, 시각이 같은 다른 원본 파일을 알아챔 | `winplat.change_time`, `imaging.source_id` | `test_a_file_that_was_exchanged_is_noticed_even_with_the_same_time` |
| 한글, 공백, 260자 넘는 경로 | `winplat.extended`, `engines.short_path` | `test_full_flow_on_awkward_paths`, `test_labs_are_identical_when_the_data_folder_has_spaces_and_korean`, `test_testdisk_cross_check_works_on_a_long_evidence_path`, `test_testdisk_reads_an_e01_through_the_short_link` |
| 긴 한글 파일 이름 복구 | `safety.safe_join`, `safety._fit` | L `test_long_names_fit_the_file_system_and_keep_their_extension`, `test_recovery_of_a_long_korean_name`; `test_recovered_names_are_made_safe_for_windows` |
| 현재 폴더에서 엔진을 찾지 않음, 창 없이 실행 | `engines.which`, `engines.run` | `test_current_folder_is_never_searched_for_engines`, `test_engines_run_without_elevation_or_console` |
| DFC가 끝나면 엔진도 끝남 | `winplat.own_process_tree` | `test_engine_processes_die_with_the_backend` |
| 전용 창의 시작, 정지, 오류 | `appserver.py` | `test_app_host_lifecycle`, `test_stop_command_ends_a_window_owned_backend_cleanly`, `test_stop_never_talks_to_a_stranger_on_the_old_port`, `test_a_backend_that_cannot_start_says_why` |
| 같은 PC의 다른 계정이 API를 쓰지 못함(`dfc app`) | `api.require_key` | `test_app_host_lifecycle`; L `test_case_data_and_the_key_are_private` |
| 화면 주소로 공유 폴더나 폴더 밖을 열지 않음 | `api.serve_output` | `test_no_url_makes_windows_open_a_share_or_leave_the_folder`, `test_case_output_is_served_and_the_rest_is_not` |
| 상한과 못 읽은 것을 작업, 사건, 보고서에 표시 | `jobs.gaps`, `services.Notes` | `test_unfinished_parts_are_counted_everywhere`, `test_limits_are_reported_and_an_exact_fit_is_not`, `test_thousands_of_notes_stay_readable`, `test_ioc_lists_say_how_much_they_left_out` |
| 시간대를 가정했으면 표시, 1970년 이전 시각 | `jobs.assumptions`, `services.fat_time_note` | `test_time_assumptions_are_stated`, `test_linux_logs_without_a_zone_mention_the_systems_own_zone`, `test_times_before_1970_are_kept_and_exported` |
| 내용이 모두 0인 삭제 파일은 B | `disk.deleted_with_recoverability` | `test_visual_lab_export_gets_the_grade_the_simulation_shows` |
| Visual Lab 이미지의 등급이 화면과 같음 | `artgen.py`, `api.custom_lab` | `test_visual_lab_export_matches_simulation_rules`, `test_visual_lab_export_gets_the_grade_the_simulation_shows`, `test_exact_size_pictures_are_real_pictures` |
| 다시 한 PhotoRec 작업은 새 보고서를 읽음 | `adapters.photorec_carve` | `test_a_resumed_photorec_job_reads_the_newest_report` |
| 작업마다 핸들이 남지 않음 | `jobs._run` | `test_finished_jobs_leave_no_stop_signal_behind_and_resumed_ones_can_still_be_stopped` |
| 검색의 `%`와 `_`, CSV 저장, 긴 표, Easy 경로 | `api.like`, `CaseViews.tsx`, `lib.tsx`, `Edu.tsx` | `test_case_search_finds_files_hashes_events_and_notes`, `test_timeline_exports_are_complete`, `test_screens_in_a_browser`, `test_the_easy_wizards_end_with_the_original_files` |
| `gdisk` 없이도 만들 때마다 같은 실습 이미지 | `multifs.py` | L `test_our_partition_table_is_what_sgdisk_writes`; `test_multifs_is_deterministic` |

## 운영체제마다 다른 보호

| Linux | Windows |
| --- | --- |
| Landlock으로 엔진의 쓰기를 막음 | 쓰기 공유를 막은 핸들을 잡고 있음 |
| `posix_fadvise`, `preadv2(RWF_NOWAIT)`로 메모리의 답을 가려냄 | 버퍼링 없는 읽기로 디스크에 다시 물음. 파일시스템이 그 방법을 받지 않으면 알 수 없으므로 전과 같이 동작함 |
| `/sys`와 마운트 표로 저장 위치 아래의 디스크를 찾음 | 실제 장치 기능을 꺼 두었고, 켜더라도 두 디스크를 확실히 알 때만 저장 |
| 파일의 `ctime`으로 바뀐 원본을 알아챔 | NTFS의 변경 시각. 없으면 내용을 비교 |
| 폴더까지 `fsync` | 폴더는 따로 내려쓸 수 없음. NTFS의 기록에 맡김 |

## 옛 사건과 진행 기록

데이터베이스 구조는 v0.3.1부터 같습니다. `test_a_case_of_an_old_release_opens_and_its_copies_go_on`은 git 태그에서 꺼낸 **실제 v0.3.1과 v0.3.2 코드**로 사건, 메모, 타임라인, 끝난 복제, 멈춘 복제, 전원이 꺼진 복제를 만들고 합친 코드로 엽니다. 여는 것만으로는 아무것도 바뀌지 않고, 끝난 복제와 멈춘 복제는 같은 파일에서 이어지며, 그사이 바뀐 원본은 섞이지 않습니다.
