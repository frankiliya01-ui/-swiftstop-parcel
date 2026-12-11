"""Proxy pickup: a roommate or floor neighbour collects someone else's parcel (union-find)."""
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
pytest.importorskip("streamlit")

import app  # noqa: E402


@pytest.fixture
def s():
    return app.StationState()


# Alice Chen · 100001 · Dorm 1-302 · slot A-01. Dorm 1-302 and Dorm 1-508 share a pickup group.

def test_roommate_in_same_dorm_can_collect(s):
    ok, msg = s.proxy_pickup("100001", "Mia", "Dorm 1-302")
    assert ok and "Mia collected Alice Chen's parcel" in msg
    assert s.parcels.get("100001").status == "picked"


def test_neighbour_in_same_group_can_collect(s):
    ok, _ = s.proxy_pickup("100001", "Chloe Wang", "Dorm 1-508")
    assert ok and s.parcels.get("100001").cell is None


def test_stranger_from_another_group_is_refused(s):
    ok, msg = s.proxy_pickup("100001", "Brian Lee", "Dorm 2-105")
    assert not ok and "not in Alice Chen's pickup group" in msg
    assert s.parcels.get("100001").status != "picked"


def test_after_merging_groups_the_stranger_is_allowed(s):
    s.merge_dorms("Dorm 1-302", "Dorm 2-105")
    assert s.proxy_pickup("100001", "Brian Lee", "Dorm 2-105")[0]


@pytest.mark.parametrize("code, name, dorm, expected", [
    ("999999", "Mia", "Dorm 1-302", "not found"),               # unknown code
    ("100013", "Mia", "Dorm 1-302", "not waiting"),             # already picked up
    ("100001", "   ", "Dorm 1-302", "Enter the name"),          # empty collector
    ("100001", "alice chen", "Dorm 1-302", "is the owner"),     # owner should use the queue
    ("100001", "Mia", "Dorm 9-999", "not a known dorm"),        # invalid dorm
])
def test_invalid_proxy_requests_are_refused(s, code, name, dorm, expected):
    ok, msg = s.proxy_pickup(code, name, dorm)
    assert not ok and expected in msg


def test_owner_already_in_queue_blocks_proxy(s):
    s.enqueue_pickup("100001")
    ok, msg = s.proxy_pickup("100001", "Mia", "Dorm 1-302")
    assert not ok and "already waiting in the pickup queue" in msg


def test_repeated_click_is_refused(s):
    assert s.proxy_pickup("100001", "Mia", "Dorm 1-302")[0]
    assert not s.proxy_pickup("100001", "Mia", "Dorm 1-302")[0]


def test_proxy_pickup_can_be_undone(s):
    s.proxy_pickup("100001", "Mia", "Dorm 1-302")
    ok, _ = s.undo_pickup()
    p = s.parcels.get("100001")
    assert ok and p.status == "pending" and p.cell == "A-01" and s.cell_of("A-01").code == "100001"
