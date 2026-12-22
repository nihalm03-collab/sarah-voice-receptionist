"""Confirm refuses a second CONFIRMED request for the same doctor, date and time.

Temp DB, auth enabled. make_request defaults to a week from today, 10:00,
Doctor Fathima Rahman.
"""
import threading
from datetime import time, timedelta

import pytest

from sqlalchemy import create_engine, event

from app.database.connection import Base, configure_sqlite, engine as app_engine
from app.models.appointment_request import AppointmentRequest, AppointmentStatus
from app.services.appointment_service import SlotTaken, change_request_status
from tests.conftest import CSRF


def patch(client, request_id, status):
    return client.patch(f"/appointment-requests/{request_id}", json={"status": status}, headers=CSRF)


def test_second_confirm_for_the_same_doctor_and_slot_is_409(auth_client, make_request, db):
    first = make_request(phone="9876500001")
    second = make_request(phone="9876500002")
    assert patch(auth_client, first.id, "CONFIRMED").status_code == 200

    res = patch(auth_client, second.id, "CONFIRMED")
    assert res.status_code == 409
    detail = res.json()["detail"]
    assert f"#{first.id}" in detail and "Doctor Fathima Rahman" in detail
    db.refresh(second)
    assert second.status == "PENDING" and second.updated_at is None


@pytest.mark.parametrize(
    "change",
    [
        {"preferred_time": time(11, 0)},
        {"doctor": "Doctor Suresh Nair"},
        {"day_shift": 1},
    ],
)
def test_a_different_slot_or_doctor_can_be_confirmed(auth_client, make_request, change):
    first = make_request(phone="9876500001")
    kwargs = {k: v for k, v in change.items() if k != "day_shift"}
    if "day_shift" in change:
        kwargs["preferred_date"] = first.preferred_date + timedelta(days=change["day_shift"])
    second = make_request(phone="9876500002", **kwargs)
    assert patch(auth_client, first.id, "CONFIRMED").status_code == 200
    assert patch(auth_client, second.id, "CONFIRMED").status_code == 200


def test_slot_frees_up_when_the_first_is_cancelled(auth_client, make_request):
    first = make_request(phone="9876500001")
    second = make_request(phone="9876500002")
    patch(auth_client, first.id, "CONFIRMED")
    assert patch(auth_client, first.id, "CANCELLED").status_code == 200
    assert patch(auth_client, second.id, "CONFIRMED").status_code == 200


def test_requests_without_a_doctor_are_not_checked(auth_client, make_request):
    # "Any doctor": the clinic assigns one, so there is no doctor slot to clash on.
    first = make_request(phone="9876500001", doctor=None)
    second = make_request(phone="9876500002", doctor=None)
    assert patch(auth_client, first.id, "CONFIRMED").status_code == 200
    assert patch(auth_client, second.id, "CONFIRMED").status_code == 200


def test_reject_and_cancel_are_never_blocked(auth_client, make_request):
    first = make_request(phone="9876500001")
    second = make_request(phone="9876500002")
    third = make_request(phone="9876500003")
    patch(auth_client, first.id, "CONFIRMED")
    assert patch(auth_client, second.id, "REJECTED").status_code == 200
    assert patch(auth_client, third.id, "CANCELLED").status_code == 200


class TestTwoStaffAtOnce:
    """Needs a real file: threads must not share one in-memory connection."""

    @pytest.fixture
    def engine(self, tmp_path):
        """Replaces conftest's engine: a temp file with the app's connection settings."""
        eng = create_engine(
            f"sqlite:///{(tmp_path / 'race.db').as_posix()}",
            connect_args={"check_same_thread": False, "timeout": 30},
            hide_parameters=app_engine.hide_parameters,
        )
        event.listen(eng, "connect", configure_sqlite)  # the app's own PRAGMAs (WAL etc.)
        Base.metadata.create_all(bind=eng)
        yield eng
        eng.dispose()

    def test_two_staff_confirming_at_once_only_one_wins(self, session_factory, make_request, staff_user):
        first = make_request(phone="9876500001")
        second = make_request(phone="9876500002")
        # Read the ids here: an expired object would reload inside the threads,
        # through the one session that created it.
        request_ids = (first.id, second.id)
        user_id = staff_user.id
        outcomes = []
        connections = []
        barrier = threading.Barrier(2)

        def confirm(request_id):
            db = session_factory()
            try:
                connections.append(db.connection().connection.dbapi_connection)
                barrier.wait()
                change_request_status(db, request_id, AppointmentStatus.CONFIRMED, user_id)
                outcomes.append("ok")
            except SlotTaken:
                outcomes.append("taken")
            finally:
                db.close()

        threads = [threading.Thread(target=confirm, args=(i,)) for i in request_ids]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        assert len(connections) == 2 and connections[0] is not connections[1]
        assert sorted(outcomes) == ["ok", "taken"]
        db = session_factory()
        confirmed = db.query(AppointmentRequest).filter_by(status="CONFIRMED").count()
        db.close()
        assert confirmed == 1
