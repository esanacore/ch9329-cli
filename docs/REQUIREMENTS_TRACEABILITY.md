# Requirements Traceability Matrix

Links each requirement in [PRODUCT_REQUIREMENTS.md](PRODUCT_REQUIREMENTS.md) to the tests
that prove it. `tests/test_project.py` fails if a test named here does not exist.

**Verified** means its tests pass, and where it needs the board, it was seen working
there. **In Progress** means tests pass against the simulated chip, but part of it has not
been tried on real hardware. For FR-001, Caps Lock has only been seen off. NFR-009 has only run against a simulated window. Gaps are explained in [TEST_PLAN.md](TEST_PLAN.md).

## Functional Requirements

| Requirement ID | Level | Description | Acceptance Criteria | Verifying Tests | Status |
| --- | --- | --- | --- | --- | --- |
| FR-001 | MUST | Report the firmware version, USB state and lock lights | FR-001-AC-1 | `test_info`, `test_decode_info`, `test_decode_info_reports_disconnected_usb` | Verified |
| FR-002 | MUST | Show the board's config and back it up | FR-002-AC-1 | `test_decode_config_reads_every_field`, `test_read_config_saves_the_raw_reply`, `test_an_existing_backup_is_never_replaced` | Verified |
| FR-003 | MUST | Type any text a US keyboard can type | FR-003-AC-1 | `test_all_printable_ascii_can_be_typed`, `test_us_layout`, `test_unknown_characters_refuse_the_whole_text`, `test_type_after_go` | Verified |
| FR-004 | MUST | Press key combos | FR-004-AC-1 | `test_parse_combo`, `test_bad_combos_are_rejected`, `test_key_press_is_released` | Verified |
| FR-005 | MUST | Move the mouse by an offset or to a position | FR-005-AC-1 | `test_split_relative_move_adds_up_and_fits`, `test_mouse_move_accepts_negative_offsets`, `test_mouse_move_to_a_screen_position` | Verified |
| FR-006 | MUST | Click the left, right or middle button | FR-006-AC-1 | `test_mouse_click_presses_and_releases_the_right_button` | In Progress (GAP-002) |
| FR-007 | MUST | Pass typing and mouse use to the other computer as it happens | FR-007-AC-1 | `test_window_sends_keys_and_stops_tk_from_using_them`, `test_window_passes_on_mouse_events`, `test_losing_focus_lets_go_and_then_nothing_is_sent`, `test_fast_typing_is_never_dropped` | In Progress (GAP-001) |
| FR-008 | SHOULD | Offer the keys this computer keeps for itself, and type the clipboard | FR-008-AC-1 | `test_each_button_sends_its_own_keys`, `test_win_and_the_next_key`, `test_the_clipboard_is_typed`, `test_a_second_click_stops_typing` | In Progress (GAP-001) |
| FR-009 | MUST | Wait when the other computer goes away, and carry on safely | FR-009-AC-1 | `test_carries_on_when_the_target_comes_back`, `test_an_idle_window_notices_that_the_target_is_gone`, `test_a_press_made_while_waiting_is_never_sent` | In Progress (GAP-001) |
| FR-010 | SHOULD | Record how the board behaves when asked to | FR-010-AC-1 | `test_the_log_shows_each_change_once`, `test_a_log_that_cannot_be_written_is_refused_at_the_start` | In Progress (GAP-001) |

## Non-Functional Requirements

| Requirement ID | Level | Description | Acceptance Criteria | Verifying Tests | Status |
| --- | --- | --- | --- | --- | --- |
| NFR-001 | MUST | Never leave a key or button down silently | NFR-001-AC-1 | `test_release_is_sent_when_the_press_fails`, `test_release_is_sent_when_interrupted_while_holding`, `test_release_is_retried_then_reported`, `test_a_stuck_button_is_reported_whatever_else_went_wrong` | Verified |
| NFR-002 | MUST | Not act on the target by surprise | NFR-002-AC-1 | `test_nothing_is_injected_without_go`, `test_no_terminal_means_no_injection`, `test_yes_skips_the_prompt_but_not_the_countdown` | Verified |
| NFR-003 | MUST | Never feed live mode its own keys | NFR-003-AC-1 | `test_live_refuses_when_the_board_is_in_this_computer`, `test_live_refuses_when_windows_cannot_list_devices`, `test_stops_before_sending_if_the_board_moves_to_this_computer`, `test_a_waiting_action_is_not_sent_if_the_board_moves_here` | Verified |
| NFR-004 | MUST | Never guess at a malformed reply | NFR-004-AC-1 | `test_malformed_replies_are_rejected_with_their_raw_bytes`, `test_every_single_bit_flip_in_a_reply_is_rejected`, `test_every_strange_reply_is_shown_once` | Verified |
| NFR-005 | MUST | Never change the board itself | NFR-005-AC-1 | `test_only_the_agreed_commands_can_be_sent` | Verified |
| NFR-006 | MUST | Keep typed text out of the log | NFR-006-AC-1 | `test_the_log_never_holds_what_was_sent` | Verified |
| NFR-007 | MUST | Be testable without hardware | NFR-007-AC-1 | `test_frames_match_the_vendor_document`, `test_replies_captured_from_the_real_board` | Verified |
| NFR-008 | SHOULD | Keep the protocol and key map free of input and output | NFR-008-AC-1 | `test_modules_import_only_what_the_architecture_allows`, `test_the_pure_modules_do_no_input_or_output` | Verified |
| NFR-009 | SHOULD | Run live mode on Linux as it does on Windows | NFR-009-AC-1 | `test_x11_keys_reach_the_same_codes_as_windows_keys`, `test_x11_keys_are_named_by_what_they_type`, `test_x11_a_held_key_repeats_only_while_the_board_keeps_up`, `test_x11_a_key_with_no_symbol_is_passed_over_in_silence`, `test_x11_older_tk_reports_the_wheel_as_buttons`, `test_x11_a_button_up_that_went_elsewhere_is_noticed`, `test_live_on_linux_asks_linux_what_is_plugged_in`, `test_live_on_linux_refuses_when_the_device_list_is_missing`, `test_usb_ids_are_read_from_the_device_list` | In Progress (GAP-005) |

## Coverage Summary

| Metric | Count |
| --- | --- |
| Total requirements | 19 |
| Verified | 13 |
| In progress | 6 |
| Requirements without a verifying test | 0 |
