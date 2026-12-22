"""Staff cannot Confirm a request whose date/time has already passed.

Reject and Cancel still work. The clock is frozen, so these tests never go stale.
Temp DB, auth enabled.
"""
from datetime import date, datetime, time, timezone

import pytest

import app.services.appointment_service as service
from app.agent.validation import IST
from tests.conftest import CSRF

NOW = datetime(2026, 12, 17, 14, 30, tzinfo=IST)  # a Thursday, 2:30 PM IST


@pytest.fixture(autouse=True)
def frozen_clock(monkeypatch):
    monkeypatch.setattr(service, "_now_ist", lambda: NOW)


def patch(client, request_id, status):
    return client.patch(f"/appointment-requests/{request_id}", json={"status": status}, headers=CSRF)


# ---------- slot_has_passed ----------

@pytest.mark.parametrize(
    "d,t,expected",
    [
        (date(2026, 12, 16), time(23, 59), True),    # yesterday, even late evening
        (date(2026, 12, 17), time(14, 29), True),    # today, a minute ago
        (date(2026, 12, 17), time(14, 30), True),    # exactly now counts as passed
        (date(2026, 12, 17), time(14, 31), False),   # today, a minute ahead
        (date(2026, 12, 18), time(0, 0), False),     # tomorrow, very early
        (date(2026, 12, 25), time(10, 0), False),
    ],
)
def test_slot_has_passed(d, t, expected):
    assert service.slot_has_passed(d, t) is expected
    assert service.slot_has_passed(d, t, now=NOW) is expected


def test_slot_has_passed_uses_ist_not_utc():
    # 20:00 UTC on the 16th is already 01:30 IST on the 17th.
    utc_evening = datetime(2026, 12, 16, 20, 0, tzinfo=timezone.utc)
    assert service.slot_has_passed(date(2026, 12, 17), time(1, 0), now=utc_evening) is True
    assert service.slot_has_passed(date(2026, 12, 17), time(2, 0), now=utc_evening) is False


# ---------- Confirm is blocked for past slots ----------

@pytest.mark.parametrize(
    "d,t",
    [
        (date(2026, 12, 16), time(10, 0)),
        (date(2026, 12, 17), time(9, 0)),
        (date(2026, 12, 17), time(14, 30)),
    ],
)
def test_confirm_past_slot_is_409_and_changes_nothing(auth_client, make_request, db, d, t):
    req = make_request(preferred_date=d, preferred_time=t)
    res = patch(auth_client, req.id, "CONFIRMED")
    assert res.status_code == 409
    assert "already passed" in res.json()["detail"]
    db.refresh(req)
    assert req.status == "PENDING"
    assert req.updated_at is None and req.updated_by is None


@pytest.mark.parametrize(
    "d,t",
    [
        (date(2026, 12, 17), time(15, 0)),
        (date(2026, 12, 18), time(9, 0)),
        (date(2026, 12, 29), time(10, 0)),
    ],
)
def test_confirm_future_slot_still_works(auth_client, make_request, d, t):
    req = make_request(preferred_date=d, preferred_time=t)
    res = patch(auth_client, req.id, "CONFIRMED")
    assert res.status_code == 200
    assert res.json()["status"] == "CONFIRMED"


# ---------- Reject and Cancel still work on past slots ----------

@pytest.mark.parametrize("target", ["REJECTED", "CANCELLED"])
def test_reject_or_cancel_past_pending_is_allowed(auth_client, make_request, target):
    req = make_request(preferred_date=date(2026, 12, 1))
    res = patch(auth_client, req.id, target)
    assert res.status_code == 200
    assert res.json()["status"] == target


def test_cancel_a_confirmed_request_after_its_time_passed(auth_client, make_request):
    req = make_request(status="CONFIRMED", preferred_date=date(2026, 12, 1))
    assert patch(auth_client, req.id, "CANCELLED").status_code == 200


def test_invalid_transition_is_still_reported_as_such_for_past_slots(auth_client, make_request):
    req = make_request(status="REJECTED", preferred_date=date(2026, 12, 1))
    res = patch(auth_client, req.id, "CONFIRMED")
    assert res.status_code == 409
    assert "Cannot change status" in res.json()["detail"]  # the transition rule wins


# ---------- slot_passed in responses ----------

def test_list_and_patch_return_slot_passed(auth_client, make_request):
    past = make_request(preferred_date=date(2026, 12, 10), phone="9876500001")
    future = make_request(preferred_date=date(2026, 12, 30), phone="9876500002")

    rows = {r["id"]: r for r in auth_client.get("/appointment-requests/").json()}
    assert rows[past.id]["slot_passed"] is True
    assert rows[future.id]["slot_passed"] is False

    res = patch(auth_client, past.id, "REJECTED").json()
    assert res["slot_passed"] is True
    listed = {r["id"]: r for r in auth_client.get("/appointment-requests/").json()}
    assert res == listed[past.id]
