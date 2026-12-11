"""Business scenarios for SwiftStop Parcel (handbook 8.6) plus regression tests for fixed bugs.

These import app.py, so Streamlit must be installed (it is, after pip install -r requirements.txt).
"""
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
pytest.importorskip("streamlit")

import app  # noqa: E402  (main() only runs under `streamlit run`)


@pytest.fixture
def s():
    return app.StationState()


def free_count(state):
    return sum(1 for c in state.cells() if c.code is None)


def test_shelf_full_is_refused(s):
    for i in range(free_count(s)):
        ok, _ = s.add_parcel(f"Tester {i}", "1", "Dorm 9-101", "JD", 1.0)
        assert ok
    ok, msg = s.add_parcel("One Too Many", "1", "Dorm 9-101", "JD", 1.0)
    assert not ok and "full" in msg


def test_duplicate_pickup_is_refused(s):
    assert s.enqueue_pickup("100003")[0]
    assert not s.enqueue_pickup("100003")[0]          # already in the queue
    assert s.serve_pickup()[0]
    ok, msg = s.enqueue_pickup("100003")               # already collected
    assert not ok and "already been picked up" in msg


def test_unknown_code_is_refused(s):
    assert s.enqueue_pickup("999999") == (False, "Pickup code not found")


def test_undo_pickup_restores_slot_and_status(s):
    s.enqueue_pickup("100002")                         # Brian Lee, notified, slot A-02
    s.serve_pickup()
    assert s.cell_of("A-02").code is None
    ok, _ = s.undo_pickup()
    p = s.parcels.get("100002")
    assert ok and p.status == "notified" and p.cell == "A-02" and s.cell_of("A-02").code == "100002"
    assert s.undo_pickup()[0] is False                 # nothing left to undo


def test_undo_after_slot_reused_is_refused(s):
    # Fill every free slot so the next intake must reuse the slot freed by the pickup.
    for i in range(free_count(s)):
        s.add_parcel(f"Filler {i}", "1", "Dorm 9-101", "JD", 1.0)
    s.enqueue_pickup("100007")                         # Grace Zhou, slot C-01
    s.serve_pickup()
    ok, _ = s.add_parcel("New Parcel", "1", "Dorm 9-102", "SF Express", 1.0)
    assert ok and s.parcels.get(s.cell_of("C-01").code).name == "New Parcel"
    ok, msg = s.undo_pickup()
    assert not ok and "occupied" in msg
    assert s.parcels.get("100007").status == "picked"  # state stays consistent


def test_urgent_reminder_jumps_the_queue(s):
    s.remind("100001", urgent=False)
    s.remind("100002", urgent=False)
    s.remind("100012", urgent=True)
    assert [i["code"] for i in s.remind_deque.to_list()] == ["100012", "100001", "100002"]
    ok, msg = s.send_reminder()
    assert ok and "urgent" in msg and "100012" in msg


def test_return_takes_longest_waiting_first_including_notified(s):
    # Regression: Leo Xu (100012, notified, arrived day 12) was never in the heap.
    ok, msg = s.return_oldest()
    assert ok and "100012" in msg
    p = s.parcels.get("100012")
    assert p.status == "returned" and p.cell is None and s.cell_of("D-03").code is None


def test_returned_parcel_in_queue_is_not_picked_up(s):
    # Regression: a parcel returned while its owner waited in line was still marked as picked up.
    s.enqueue_pickup("100012")
    s.return_oldest()
    ok, _ = s.serve_pickup()
    assert not ok and s.parcels.get("100012").status == "returned"
    assert s.undo.is_empty()


def test_same_name_recipients_are_all_found(s):
    s.add_parcel("Alice Chen", "1", "Dorm 1-302", "JD", 1.0)
    codes = s.name_trie.search("Alice Chen")
    assert codes == ["100001", "100015"]
    assert [name for name, _ in s.name_trie.autocomplete("Ali")] == ["Alice Chen"]


def test_closing_a_road_changes_route_and_can_split_campus(s):
    path, dist = s.route_graph.shortest_path("Station", "Gym")
    assert path == ["Station", "Cafeteria", "Library", "Gym"] and dist == 13
    ok, msg = s.close_road("Library", "Gym")          # the only road to the gym
    assert ok and "2 separate parts" in msg
    assert s.route_graph.shortest_path("Station", "Gym")[0] == []
    ok, _ = s.reopen_road(0)
    assert ok and s.route_graph.shortest_path("Station", "Gym")[1] == 13
    assert not s.close_road("Gym", "Locker")[0]       # no such road
    assert not s.reopen_road(0)[0]                    # nothing left to reopen


def test_closing_a_road_reroutes_when_possible(s):
    before = s.route_graph.shortest_path("Station", "Dorm 2")
    s.close_road("Station", "Dorm 2")
    path, dist = s.route_graph.shortest_path("Station", "Dorm 2")
    assert path and path != before[0] and dist >= before[1]
    assert len(s.route_graph.components()) == 1
