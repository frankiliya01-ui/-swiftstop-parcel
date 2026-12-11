# Version 4 · Test report

Command: `python3 -m pytest -q` → **148 passed** (no failures, no skips).

| Test file | Version | Tests | Result |
|---|---|---|---|
| tests/test_ds_core.py | V1 | 6 | pass |
| tests/test_station.py | V1 | 11 | pass |
| tests/test_boundaries.py | V1 | 9 | pass |
| tests/test_care.py | V2 | 17 | pass |
| tests/test_proxy.py | V2 | 12 | pass |
| tests/test_trip.py | V2/V3 | 8 | pass |
| tests/test_campus_map.py | V2/V3 | 4 | pass |
| tests/test_ai.py | V3 | 28 | pass |
| **tests/test_v4_cedar.py** | **V4** | **53** | **pass** |

Every page (10 new + all earlier pages + the public board view) was also rendered by a smoke test with no errors.

## Test plan coverage (the four areas the brief asks for)

| Area | What is tested |
|---|---|
| Late pickup | free/grace/fee stages, cap, day-5 tenant pays nothing, no-warning-no-fee, extension once, hardship, return at 14 days |
| Lost connectivity | offline pickup with code + PIN, wrong PIN refused, sync queue flushes, silent sensor = UNKNOWN, camera failure = reduced security |
| False alarms | single heat reading is only a warning, heat + sound is critical, only a person can close an alarm, false alarms counted but sensor stays on, "pet supplies" held not refused |
| Community conflict | disputes FIFO, fee frozen while disputed, escalation after 3 days, staff complaints reviewed not auto-punished, notices name nobody |

## Version 4 test list

- test_free_then_grace_then_capped_fee — PASS
- test_night_shift_worker_on_day_five_pays_nothing — PASS
- test_no_fair_warning_no_fee — PASS
- test_extension_moves_the_fee_start — PASS
- test_hardship_and_open_dispute_waive_or_freeze_the_fee — PASS
- test_return_only_after_two_weeks — PASS
- test_extension_only_once — PASS
- test_failed_sms_resident_is_not_charged — PASS
- test_max_one_reminder_a_day_and_four_a_parcel — PASS
- test_quiet_hours_are_respected_for_night_shift — PASS
- test_low_digital_resident_gets_paper_slips — PASS
- test_collected_parcel_gets_no_more_reminders — PASS
- test_offline_pickup_with_code_and_pin_then_sync — PASS
- test_network_down_marks_sensor_and_normal_mode_refuses_offline_pickup — PASS
- test_silent_sensor_is_unknown_not_safe — PASS
- test_camera_failure_turns_on_reduced_security — PASS
- test_single_heat_reading_is_a_warning_not_critical — PASS
- test_heat_and_sound_together_are_critical — PASS
- test_report_without_network_sends_master_key — PASS
- test_no_acknowledgement_in_three_minutes_calls_emergency — PASS
- test_acknowledged_event_does_not_escalate — PASS
- test_only_a_person_can_close_an_alarm — PASS
- test_false_alarm_is_counted_but_sensor_stays_on — PASS
- test_intake_screen[phone case-accept] — PASS
- test_intake_screen[delivery of olive oil-accept] — PASS
- test_intake_screen[small kitten-check] — PASS
- test_intake_screen[\u5ba0\u7269 \u7528\u54c1-check] — PASS
- test_intake_screen[box-accept] — PASS
- test_declared_animal_is_refused_and_hazard_refused — PASS
- test_dispute_freezes_fee_and_is_answered_in_order — PASS
- test_unanswered_dispute_goes_to_platform_with_evidence — PASS
- test_staff_complaint_is_reviewed_not_auto_punished — PASS
- test_suggestion_waives_fee_when_rules_give_none — PASS
- test_access_log_is_tamper_evident — PASS
- test_tamper_report_takes_locker_out_and_preserves_evidence — PASS
- test_theft_with_camera_down_relies_on_log_and_stops_reminders — PASS
- test_help_mode_locks_the_counter — PASS
- test_community_notice_has_no_names — PASS
- test_step_free_resident_gets_bottom_row_and_others_keep_it_free — PASS
- test_seeded_step_free_resident_has_bottom_locker — PASS
- test_footage_needs_role_and_reason_and_is_logged — PASS
- test_new_parcel_joins_version4_after_intake — PASS
- test_trust_metrics_report_fairness_not_only_throughput — PASS
- test_simulated_services_follow_their_interfaces — PASS
- test_simulator_is_repeatable_and_v4_charges_far_fewer_people — PASS
- test_simulator_fee_never_above_cap — PASS
- test_heat_map_blocks_sunny_lockers_in_the_afternoon_only — PASS
- test_working_sensor_beats_the_estimate_and_broken_one_does_not — PASS
- test_new_parcels_avoid_hot_lockers — PASS
- test_public_board_has_no_personal_data — PASS
- test_fee_facts_need_the_right_pin_and_hide_the_phone — PASS
- test_local_answer_states_the_real_fee_in_both_languages — PASS
- test_ai_prompt_is_grounded_on_the_facts — PASS
