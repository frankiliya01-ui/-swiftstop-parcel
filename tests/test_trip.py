import json
import app
import planner_core as pc


def fresh():
    return app.StationState()


def test_trip_visits_every_drop_point_nearest_first():
    t = pc.courier_trip(pc.DEMO)
    assert t["stops"] == ["Dorm 1", "Dorm 3", "Library"]
    assert t["total"] == 21 and t["unreachable"] == []
    assert t["path"][0] == "Station" and t["path"][-1] == "Library"


def test_trip_respects_closed_road():
    data = dict(pc.DEMO)
    data["graph"] = [e for e in pc.DEMO["graph"] if e[:2] != ["Cafeteria", "Library"]]
    t = pc.courier_trip(data)
    assert "Library" in t["unreachable"] and "Library" not in t["stops"]


def test_trip_with_no_orders_is_empty():
    t = pc.courier_trip({"graph": pc.DEMO["graph"], "send_queue": []})
    assert t["stops"] == [] and t["total"] == 0


def test_plan_has_courier_trip_block():
    r = pc.main("Plan my shift.")
    assert "Courier trip (graph + Dijkstra)" in r["plan"] and "trip_stops=3" in r["summary"]


def test_snapshot_carries_live_graph_and_closure():
    s = fresh()
    a, b = "Cafeteria", "Library"
    s.close_road(a, b)
    snap = s.snapshot()
    assert snap["start"] == "Station"
    assert all({e[0], e[1]} != {a, b} for e in snap["graph"])
    json.dumps(snap)


def test_book_delivery_rejects_unknown_drop_point():
    s = fresh()
    ok, msg = s.book_delivery("Amy", "Ben", "13800000000", "Room 1", "Same-city express · today", 1.0, "Mars")
    assert not ok and "drop point" in msg


def test_send_planned_nudges_then_blocks_repeats():
    s = fresh()
    plan = pc.nudge_plan(s.snapshot())
    assert plan
    ok, msg = s.send_planned_nudges(plan)
    assert ok and f"Sent {len(plan)}" in msg
    sent = {n["code"] for n in plan}
    assert not sent & {n["code"] for n in pc.nudge_plan(s.snapshot())}   # nudged parcels leave the plan
    ok, msg = s.send_planned_nudges(plan)
    assert not ok and "already nudged" in msg


def test_send_planned_nudges_empty_plan():
    ok, msg = fresh().send_planned_nudges([])
    assert not ok
