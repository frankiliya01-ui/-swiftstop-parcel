"""Version 4 acceptance tests — Story 3, "The Locker on Cedar Street".

Grouped by the four areas the brief asks to test: late pickup, lost connectivity, false alarms,
community conflict — plus safety escalation, prohibited contents, accessibility and privacy.
"""
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
pytest.importorskip("streamlit")

import app  # noqa: E402
import cedar_core as cc  # noqa: E402


def ops():
    return cc.CedarOps(app.StationState())


# ---------------------------------------------------------------- late pickup (fairness)
def test_free_then_grace_then_capped_fee():
    assert cc.pickup_policy(3, 4)["stage"] == "free"
    assert cc.pickup_policy(5, 4)["stage"] == "grace" and cc.pickup_policy(5, 4)["fee"] == 0
    assert cc.pickup_policy(6, 4)["fee"] == 1
    assert cc.pickup_policy(13, 4)["fee"] == cc.POLICY["fee_cap"]          # capped, never grows


def test_night_shift_worker_on_day_five_pays_nothing():
    """The story's tenant came home on day 5: under Version 4 that is still free."""
    assert cc.pickup_policy(5, notices_delivered=4)["fee"] == 0


def test_no_fair_warning_no_fee():
    info = cc.pickup_policy(9, notices_delivered=1)
    assert info["fee"] == 0 and info["raw_fee"] > 0 and "reminder" in info["reason"]


def test_extension_moves_the_fee_start():
    assert cc.pickup_policy(8, 4, extensions_used=1)["stage"] == "extended"
    assert cc.pickup_policy(8, 4, extensions_used=1)["fee"] == 0


def test_hardship_and_open_dispute_waive_or_freeze_the_fee():
    assert cc.pickup_policy(10, 4, concession=True)["fee"] == 0
    assert "frozen" in cc.pickup_policy(10, 4, dispute_open=True)["reason"]


def test_return_only_after_two_weeks():
    assert cc.pickup_policy(13, 4)["stage"] == "fee"
    assert cc.pickup_policy(14, 4)["stage"] == "return"


def test_extension_only_once():
    o = ops()
    code = o.fee_rows()[0]["code"]
    assert o.extend(code)[0]
    assert not o.extend(code)[0]


def test_failed_sms_resident_is_not_charged():
    o = ops()
    karen = next(r for r in o.fee_rows() if r["name"] == "Karen He")
    assert karen["days"] >= 6 and karen["notices"] == 0 and karen["fee"] == 0


# ---------------------------------------------------------------- reminders without spam
def test_max_one_reminder_a_day_and_four_a_parcel():
    o = ops()
    for p in o.station.parcels.values():
        notes = o.planner.notices(p.code)
        assert len(notes) <= cc.POLICY["max_reminders_total"]
        assert len({n["day"] for n in notes}) == len(notes)


def test_quiet_hours_are_respected_for_night_shift():
    r = cc.Resident("Night", quiet_start=8, quiet_end=16, night_shift=True)
    planner = cc.ReminderPlanner()
    planner.schedule("X1", 10, send_hour=9)                       # would land in his sleeping hours
    parcels = {"X1": {"code": "X1", "name": "Night", "arrived": 10, "status": "pending"}}
    assert planner.tick(10, 9, {"Night": r}, parcels) == []          # held back
    sent = planner.tick(10, 16, {"Night": r}, parcels)
    assert sent and sent[0]["hour"] == 16


def test_low_digital_resident_gets_paper_slips():
    o = ops()
    jason = next(p for p in o.station.parcels.values() if p.name == "Jason Feng")
    assert all(n["channel"] == "Paper slip" for n in o.planner.notices(jason.code))


def test_collected_parcel_gets_no_more_reminders():
    planner = cc.ReminderPlanner()
    planner.schedule("Y1", 1)
    parcels = {"Y1": {"code": "Y1", "name": "A", "arrived": 1, "status": "picked"}}
    assert planner.tick(9, 12, {}, parcels) == []


# ---------------------------------------------------------------- lost connectivity
def test_offline_pickup_with_code_and_pin_then_sync():
    o = ops()
    o.go_offline()
    code = o.station.pending()[0].code
    assert not o.offline_pickup(code, "0000" if cc.OfflineMode.pin_for(code) != "0000" else "1111")[0]
    ok, _ = o.offline_pickup(code, cc.OfflineMode.pin_for(code))
    assert ok and o.station.parcels.get(code).status == "picked"
    assert len(o.offline.sync_queue) == 1
    assert len(o.go_online()) == 1 and len(o.offline.sync_queue) == 0


def test_network_down_marks_sensor_and_normal_mode_refuses_offline_pickup():
    o = ops()
    code = o.station.pending()[0].code
    assert not o.offline_pickup(code, cc.OfflineMode.pin_for(code))[0]   # online: use normal pickup
    o.go_offline()
    assert cc.sensor_state(o.sensors["Network"], o.minute) == "fault"


def test_silent_sensor_is_unknown_not_safe():
    s = cc.Sensor("T", "Temperature", "L1", 24.0, last_seen=0)
    assert cc.sensor_state(s, 5) == "ok"
    assert cc.sensor_state(s, 30) == "unknown"


def test_camera_failure_turns_on_reduced_security():
    o = ops()
    assert not o.camera_down()
    o.sensors["Camera"].fault = True
    assert o.camera_down()


# ---------------------------------------------------------------- false alarms and safety
def test_single_heat_reading_is_a_warning_not_critical():
    d = cc.SafetyDesk()
    e = d.sensor_reading(cc.Sensor("T-L1", "Temperature", "L1", 37.0), 0)
    assert e.severity == "warning"


def test_heat_and_sound_together_are_critical():
    d = cc.SafetyDesk()
    sensors = [cc.Sensor("T", "Temperature", "L2", 41.0), cc.Sensor("S", "Sound", "L2", 1)]
    e = d.combine("L2", 0, sensors, lock_online=True)
    assert e.severity == "critical" and "unlocked remotely" in " ".join(t for _, t in e.timeline)


def test_report_without_network_sends_master_key():
    e = cc.SafetyDesk().report_living_being("L105", 0, "resident", lock_online=False)
    assert "master key" in " ".join(t for _, t in e.timeline)


def test_no_acknowledgement_in_three_minutes_calls_emergency():
    d = cc.SafetyDesk()
    e = d.report_living_being("L105", 0, "resident", True)
    assert d.check_timers(2) == []
    assert d.check_timers(3) == [e.id]
    assert d.check_timers(4) == []                     # not repeated


def test_acknowledged_event_does_not_escalate():
    d = cc.SafetyDesk()
    e = d.report_living_being("L105", 0, "resident", True)
    d.acknowledge(e.id, "Attendant", 1)
    assert d.check_timers(5) == []
    assert d.response_minutes() == [1]


def test_only_a_person_can_close_an_alarm():
    d = cc.SafetyDesk()
    e = d.report_living_being("L105", 0, "resident", True)
    with pytest.raises(ValueError):
        d.resolve(e.id, 2, "", "")
    d.resolve(e.id, 2, "Attendant", "Kitten removed, welfare called")
    assert e.status == "resolved"


def test_false_alarm_is_counted_but_sensor_stays_on():
    d = cc.SafetyDesk()
    s = cc.Sensor("T-L3", "Temperature", "L3", 37.0)
    e = d.sensor_reading(s, 0)
    d.resolve(e.id, 5, "Attendant", "Empty locker in the sun", false_alarm=True, sensors={"T-L3": s})
    assert s.false_alarms == 1 and not s.fault


# ---------------------------------------------------------------- prohibited contents
@pytest.mark.parametrize("label,decision", [
    ("phone case", "accept"),
    ("delivery of olive oil", "accept"),          # 'live' inside another word is not a hit
    ("small kitten", "check"),                    # label only: hold and ask
    ("宠物 用品", "check"),                        # could be pet supplies: ask, don't refuse
    ("box", "accept"),
])
def test_intake_screen(label, decision):
    assert cc.intake_check(label)["decision"] == decision


def test_declared_animal_is_refused_and_hazard_refused():
    assert cc.intake_check("box", {"Live animals": True})["decision"] == "refuse"
    assert cc.intake_check("box", {"Hazardous": True})["decision"] == "refuse"
    assert cc.intake_check("box", {"Perishable": True})["decision"] == "counter"


# ---------------------------------------------------------------- community conflict (disputes)
def test_dispute_freezes_fee_and_is_answered_in_order():
    o = ops()
    leo = next(r for r in o.fee_rows() if r["name"] == "Leo Xu")
    assert leo["fee"] > 0
    d1 = o.disputes.open(leo["code"], "Leo Xu", "Fee", "I work nights", o.station.day)
    o.disputes.open("100011", "Karen He", "Late pickup reason", "Phone changed", o.station.day)
    assert o.fee_for(leo["code"])["fee"] == 0                       # frozen
    assert o.disputes.queue.peek() == d1.id                         # FIFO
    o.disputes.resolve(d1.id, "Fee reduced by half", o.station.day, True)
    assert o.disputes.within_target() == (1, 1)


def test_unanswered_dispute_goes_to_platform_with_evidence():
    desk = cc.DisputeDesk()
    d = desk.open("C1", "A", "Unfair treatment", "Shouted at", 10)
    assert desk.escalate_overdue(12) == []
    assert desk.escalate_overdue(13)[0].id == d.id and d.status == "escalated"


def test_staff_complaint_is_reviewed_not_auto_punished():
    desk = cc.DisputeDesk()
    d = desk.open("C1", "A", "Unfair treatment", "Rude", 1)
    assert "attendant is heard first" in desk.suggest(d, 4, 5, False)


def test_suggestion_waives_fee_when_rules_give_none():
    desk = cc.DisputeDesk()
    d = desk.open("C1", "A", "Fee", "Never told", 1)
    assert desk.suggest(d, 0, 9, False).startswith("Waive")


# ---------------------------------------------------------------- theft, vandalism, evidence
def test_access_log_is_tamper_evident():
    log = cc.AccessLog()
    for i in range(3):
        log.add(i, "A", f"action {i}", "L1")
    assert log.verify()
    log.entries.to_list()[1]["action"] = "edited"                   # someone edits history
    assert not log.verify()


def test_tamper_report_takes_locker_out_and_preserves_evidence():
    o = ops()
    pack = o.report_tamper("L105", "Screen scratched")
    assert o.locker("L105").status == "out_of_service"
    assert pack["log_chain_valid"] and "Clip" in pack["footage"]


def test_theft_with_camera_down_relies_on_log_and_stops_reminders():
    o = ops()
    o.sensors["Camera"].fault = True
    code = o.station.pending()[0].code
    pack = o.report_theft(code)
    assert "Camera was down" in pack["footage"]
    assert o.station.parcels.get(code).status == "missing"
    assert code not in [r["code"] for r in o.fee_rows()]


def test_help_mode_locks_the_counter():
    o = ops()
    o.set_help_mode(True)
    assert not o.counter_pickup_allowed()
    o.set_help_mode(False)
    assert o.counter_pickup_allowed()


def test_community_notice_has_no_names():
    o = ops()
    names = {p.name for p in o.station.parcels.values()}
    for kind in ("theft", "tamper", "animal", "outage"):
        for lang in ("en", "zh"):
            text = cc.community_notice(kind, lang)
            assert not any(n in text for n in names)


# ---------------------------------------------------------------- accessibility and privacy
def test_step_free_resident_gets_bottom_row_and_others_keep_it_free():
    lockers = cc.build_lockers()
    assert cc.assign_locker(lockers, step_free=True).row == 1
    assert cc.assign_locker(lockers, step_free=False).row == 4


def test_seeded_step_free_resident_has_bottom_locker():
    o = ops()
    grace = next(p for p in o.station.pending() if p.name == "Grace Zhou")
    assert o.locker_of.get(grace.code).startswith("L1")


def test_footage_needs_role_and_reason_and_is_logged():
    log = cc.AccessLog()
    assert not cc.view_footage(log, 0, "Attendant", "curious about it")[0]
    assert not cc.view_footage(log, 0, "Building manager", "short")[0]
    assert cc.view_footage(log, 0, "Building manager", "Theft case S-002, locker L105")[0]
    assert "Viewed footage" in log.entries.to_list()[-1]["action"]


def test_new_parcel_joins_version4_after_intake():
    o = ops()
    ok, _ = o.station.add_parcel("Ava Patel", "139****7788", "Dorm 2-302", "ZTO", 1.0)
    assert ok
    o.sync()
    code = next(p.code for p in o.station.pending() if p.name == "Ava Patel")
    assert o.locker_of.get(code) and o.offline.local_codes.get(code)


def test_trust_metrics_report_fairness_not_only_throughput():
    m = ops().metrics()
    assert "Fees waived by fairness rules (¥)" in m and m["Fees waived by fairness rules (¥)"] > 0
    assert m["Max reminders to one parcel"] <= cc.POLICY["max_reminders_total"]


# ---------------------------------------------------------------- interfaces for the parts not built yet
def test_simulated_services_follow_their_interfaces():
    import v4_interfaces as vi
    gw = vi.SimMessageGateway(failing={"Karen He"})
    assert gw.send("Leo Xu", "SMS", "hi") and not gw.send("Karen He", "SMS", "hi")
    lock = vi.SimLockerController(online=False)
    assert not lock.unlock("L105") and lock.status("L105") == "offline"
    plat = vi.SimPlatformClient()
    assert plat.file_report({"event": "S-001"}) == "CASE-0001" and plat.sync([{"a": 1}]) == 1
    pager = vi.SimOnCallPager(answering=set())
    assert not pager.page("Attendant on duty", "CRITICAL")
