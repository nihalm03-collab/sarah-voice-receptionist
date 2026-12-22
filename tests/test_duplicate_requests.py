"""The same appointment request is saved once, even if the LLM retries it
or a barge-in cancels the tool call while the database write still finishes.

Temp DB only; the tool handler is called directly (no LLM).
"""
import asyncio
import threading
import time
from datetime import datetime, timedelta

import pytest

import app.agent.tools as tools
import app.services.appointment_service as service
from app.models.appointment_request import AppointmentRequest
from tests.test_request_conversation_link import FakeParams, booking_args


@pytest.fixture
def tool_db(session_factory, monkeypatch):
    monkeypatch.setattr(tools, "SessionLocal", session_factory)
    return session_factory


def count(db):
    db.expire_all()
    return db.query(AppointmentRequest).count()


def book(args=None, conversation_id=None):
    params = FakeParams(args or booking_args())
    asyncio.run(tools.handle_create_appointment(params, conversation_id=conversation_id))
    return params.results[-1]


def test_same_request_twice_is_saved_once(tool_db, db):
    first = book()
    second = book()
    assert first["success"] and second["success"]
    assert second["appointment_id"] == first["appointment_id"]
    assert second.get("already_saved") is True
    assert "already" in second["message"].lower()
    assert first.get("already_saved") is not True
    assert count(db) == 1


@pytest.mark.parametrize(
    "change",
    [
        {"preferred_time": "12:00"},
        {"service": "Braces"},
        {"name": "Another Person"},  # same phone, someone else in the family
        {"phone": "9876500002"},
    ],
)
def test_a_different_request_is_saved_separately(tool_db, db, change):
    book()
    second = book({**booking_args(), **change})
    assert second.get("already_saved") is not True
    assert count(db) == 2


@pytest.mark.parametrize("status", ["CONFIRMED", "REJECTED", "CANCELLED"])
def test_only_pending_requests_count_as_duplicates(tool_db, db, status):
    first = book()
    row = db.get(AppointmentRequest, first["appointment_id"])
    row.status = status
    db.commit()
    assert book().get("already_saved") is not True
    assert count(db) == 2


def test_an_old_request_is_not_a_duplicate(tool_db, db):
    first = book()
    row = db.get(AppointmentRequest, first["appointment_id"])
    row.created_at = datetime.utcnow() - timedelta(minutes=31)
    db.commit()
    assert book().get("already_saved") is not True
    assert count(db) == 2


def test_barge_in_during_save_then_retry_gives_one_request(tool_db, db, monkeypatch):
    real_book = service.book_or_reuse_request
    started = threading.Event()

    def slow_book(*args, **kwargs):
        started.set()
        time.sleep(0.2)  # the commit is still running when the caller interrupts
        return real_book(*args, **kwargs)

    monkeypatch.setattr(tools, "book_or_reuse_request", slow_book)

    async def scenario():
        first = FakeParams(booking_args())
        task = asyncio.create_task(tools.handle_create_appointment(first))
        while not started.is_set():
            await asyncio.sleep(0.005)
        task.cancel()  # Pipecat cancels the tool call on interruption
        with pytest.raises(asyncio.CancelledError):
            await task
        assert first.results == []  # the LLM never saw a result...
        await asyncio.sleep(0.3)  # ...but the worker thread still committed

        retry = FakeParams(booking_args())  # so the LLM tries again
        await tools.handle_create_appointment(retry)
        return retry.results[-1]

    result = asyncio.run(scenario())
    assert result["success"] and result.get("already_saved") is True
    assert count(db) == 1


def test_two_identical_saves_at_the_same_time_give_one_request(tool_db, db):
    data = {
        **{k: v for k, v in booking_args().items() if k not in ("preferred_date", "preferred_time")},
        "preferred_date": datetime.fromisoformat(booking_args()["preferred_date"]).date(),
        "preferred_time": datetime.strptime("11:00", "%H:%M").time(),
    }
    results = []
    threads = [threading.Thread(target=lambda: results.append(tools._save_appointment(dict(data)))) for _ in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert len(results) == 4  # every save returned (none crashed)
    assert len({r["appointment_id"] for r in results}) == 1
    assert count(db) == 1


def test_duplicate_keeps_the_first_call_link(tool_db, db):
    from app.models.conversation import Conversation

    convo = Conversation(session_id="pc-dup")
    db.add(convo)
    db.commit()
    first = book(conversation_id=convo.id)
    book(conversation_id=convo.id)
    assert count(db) == 1
    assert db.get(AppointmentRequest, first["appointment_id"]).conversation_id == convo.id
