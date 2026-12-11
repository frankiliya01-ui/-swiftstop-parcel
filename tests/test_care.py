"""Care & Send features: nudges (hash table), outbound orders (queue), holiday gifts (min-heap)."""
import datetime as dt
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
pytest.importorskip("streamlit")

import app  # noqa: E402

TODAY = dt.date(2026, 11, 27)
SAME_CITY, STANDARD, LOCKER = app.StationState.SERVICES


@pytest.fixture
def s():
    return app.StationState()


# -- Nudges ---------------------------------------------------------------
def test_nudge_is_sent_and_remembered(s):
    ok, msg = s.send_nudge("100001", "Gentle", "SMS")
    assert ok and "Alice Chen" in msg
    assert s.nudged.get("100001") == s.day and len(s.nudge_history) == 1


def test_second_nudge_same_day_is_refused(s):
    s.send_nudge("100001", "Gentle", "SMS")
    ok, msg = s.send_nudge("100001", "Cheerful", "App notification")   # repeated click
    assert not ok and "already nudged today" in msg
    s.day += 1                                                          # the sidebar "Advance one day" button
    assert s.send_nudge("100001", "Playful", "SMS")[0]                  # allowed again tomorrow


@pytest.mark.parametrize("code", ["999999", "100013"])                 # unknown, already picked up
def test_nudge_only_for_waiting_parcels(s, code):
    assert not s.send_nudge(code, "Gentle", "SMS")[0]


def test_nudge_rejects_unknown_tone(s):
    assert not s.send_nudge("100001", "Angry", "SMS")[0]


# -- Outbound orders --------------------------------------------------------
def book(s, name="Ben", phone="138 0000 1234", service=SAME_CITY, weight=1.0):
    return s.book_delivery("Frank", name, phone, "Dorm 2-105", service, weight)


def test_price_rule():
    assert app.StationState.delivery_price(SAME_CITY, 1.0) == 12.0
    assert app.StationState.delivery_price(STANDARD, 1.0) == 8.0
    assert app.StationState.delivery_price(STANDARD, 7.0) == 11.0       # 8 + 2 kg × 1.5


def test_orders_are_dispatched_first_come_first_served(s):
    book(s, "Ben")
    book(s, "Cara")
    assert len(s.send_queue) == 2
    ok, msg = s.dispatch_next_order()
    assert ok and "OUT-001" in msg and s.dispatched[0]["recipient"] == "Ben"
    assert s.dispatch_next_order()[0] and not s.dispatch_next_order()[0]  # empty queue


@pytest.mark.parametrize("phone", ["", "12345", "abc1234567", "1" * 16])
def test_invalid_phone_is_refused(s, phone):
    ok, msg = book(s, phone=phone)
    assert not ok and "phone" in msg and s.send_queue.is_empty()


def test_missing_fields_and_bad_weight_are_refused(s):
    assert not s.book_delivery("", "Ben", "13800001234", "Dorm", SAME_CITY, 1.0)[0]
    assert not s.book_delivery("Frank", "Ben", "13800001234", "   ", SAME_CITY, 1.0)[0]
    assert not book(s, weight=0.0)[0] and not book(s, weight=31.0)[0]


def test_phone_is_masked_in_the_order(s):
    book(s, phone="13800001234")
    assert s.send_queue.peek()["phone"] == "138****1234"


def test_queue_grows_past_its_capacity(s):
    for i in range(12):                                                  # capacity starts at 8
        assert book(s, f"R{i}")[0]
    assert len(s.send_queue) == 12 and s.send_queue.peek()["recipient"] == "R0"


# -- Holiday gifts --------------------------------------------------------
def gift(s, name, days):
    return s.schedule_gift("Birthday", "Warmth box", name, "Dorm 1-302", TODAY + dt.timedelta(days=days), "", TODAY)


def test_gifts_ship_earliest_arrival_first(s):
    gift(s, "Later", 30)
    gift(s, "Soon", 2)
    gift(s, "Middle", 10)
    assert s.gift_heap.peek()["recipient"] == "Soon"
    order = [s.ship_next_gift()[1].split(" shipped to ")[1].split(" (")[0] for _ in range(3)]
    assert order == ["Soon", "Middle", "Later"]
    assert not s.ship_next_gift()[0]                                     # nothing left


def test_gift_date_limits(s):
    assert not gift(s, "Past", -1)[0]
    assert gift(s, "Today", 0)[0]
    assert gift(s, "One year", 365)[0]
    assert not gift(s, "Too far", 366)[0]


def test_gift_needs_recipient_and_address(s):
    assert not s.schedule_gift("Birthday", "Box", " ", "Dorm", TODAY, "", TODAY)[0]
    assert not s.schedule_gift("Birthday", "Box", "Ann", "", TODAY, "", TODAY)[0]
    ok, _ = s.schedule_gift("Birthday", "Box", "Ann", "Dorm", TODAY, "  ", TODAY)
    assert ok and s.gift_heap.peek()["note"] == "—"
