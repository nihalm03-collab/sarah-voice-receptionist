"""Each appointment request remembers the call (conversation) it came from.

Temp DB only. The LLM is never called: tool handlers are invoked directly
with a fake FunctionCallParams.
"""
import asyncio
from datetime import datetime, timedelta
from types import SimpleNamespace

import pytest
from sqlalchemy import create_engine, inspect, text

import app.agent.tools as tools
from app.agent.validation import IST
from app.models.appointment_request import AppointmentRequest
from app.models.conversation import Conversation
from app.services.appointment_service import book_appointment_request


def booking_args():
    """A request the validator accepts whatever day the tests run on."""
    day = datetime.now(IST).date() + timedelta(days=2)
    while day.weekday() == 6:  # the clinic is closed on Sundays
        day += timedelta(days=1)
    return {
        "name": "Test Patient",
        "phone": "9876500001",
        "service": "Root canal treatment",
        "preferred_date": day.isoformat(),
        "preferred_time": "11:00",
    }


class FakeParams:
    def __init__(self, arguments):
        self.arguments = arguments
        self.results = []

    async def result_callback(self, result, properties=None):
        self.results.append(result)


@pytest.fixture
def temp_db_for_tools(session_factory, monkeypatch):
    """The tool saves through SessionLocal: point it at the temp DB."""
    monkeypatch.setattr(tools, "SessionLocal", session_factory)
    return session_factory


@pytest.fixture
def conversation(db):
    convo = Conversation(session_id="pc-test-1")
    db.add(convo)
    db.commit()
    db.refresh(convo)
    return convo


def only_request(db):
    db.expire_all()
    rows = db.query(AppointmentRequest).all()
    assert len(rows) == 1
    return rows[0]


# ---------- service layer ----------

def test_book_stores_conversation_id(db, conversation):
    args = booking_args()
    req = book_appointment_request(
        db=db, name=args["name"], phone=args["phone"], service=args["service"],
        preferred_date=datetime.fromisoformat(args["preferred_date"]).date(),
        preferred_time=datetime.strptime("11:00", "%H:%M").time(),
        conversation_id=conversation.id,
    )
    assert req.conversation_id == conversation.id


# ---------- tool handler ----------

def test_handler_with_conversation_id_stores_the_link(temp_db_for_tools, db, conversation):
    params = FakeParams(booking_args())
    asyncio.run(tools.handle_create_appointment(params, conversation_id=conversation.id))
    assert params.results[-1]["success"] is True
    assert only_request(db).conversation_id == conversation.id


def test_handler_without_conversation_id_stores_null(temp_db_for_tools, db):
    params = FakeParams(booking_args())
    asyncio.run(tools.handle_create_appointment(params))
    assert params.results[-1]["success"] is True
    assert only_request(db).conversation_id is None


def test_per_call_tool_binds_its_own_conversation(temp_db_for_tools, db):
    first = Conversation(session_id="pc-a")
    second = Conversation(session_id="pc-b")
    db.add_all([first, second])
    db.commit()

    tool_a = tools.create_appointment_tool(first.id)
    tool_b = tools.create_appointment_tool(second.id)
    assert tool_a is not tool_b
    assert tool_a.name == tool_b.name == "create_appointment_request"

    # Different times: identical details within 30 minutes count as one request.
    asyncio.run(tool_b.handler(FakeParams({**booking_args(), "preferred_time": "12:00"})))
    asyncio.run(tool_a.handler(FakeParams(booking_args())))

    db.expire_all()
    linked = [r.conversation_id for r in db.query(AppointmentRequest).order_by(AppointmentRequest.id)]
    assert linked == [second.id, first.id]


def test_rejected_details_save_nothing(temp_db_for_tools, db, conversation):
    params = FakeParams({**booking_args(), "phone": "123"})
    asyncio.run(tools.create_appointment_tool(conversation.id).handler(params))
    assert params.results[-1]["success"] is False
    assert db.query(AppointmentRequest).count() == 0


def test_voice_context_uses_the_per_call_tool(temp_db_for_tools, db, conversation):
    from app.voice.pipeline import create_conversation_context

    context, _, _ = create_conversation_context(conversation_id=conversation.id)
    by_name = {t.name: t for t in context.tools.standard_tools}
    assert {"create_appointment_request", "end_call", "check_appointment_details"} <= set(by_name)

    asyncio.run(by_name["create_appointment_request"].handler(FakeParams(booking_args())))
    assert only_request(db).conversation_id == conversation.id


# ---------- list endpoint ----------

def test_list_returns_conversation_and_session_ids(auth_client, make_request, db, conversation):
    linked = make_request()
    linked.conversation_id = conversation.id
    db.commit()
    make_request(phone="9876500002")  # not linked

    rows = {r["id"]: r for r in auth_client.get("/appointment-requests/").json()}
    assert rows[linked.id]["conversation_id"] == conversation.id
    assert rows[linked.id]["session_id"] == "pc-test-1"
    unlinked = next(r for i, r in rows.items() if i != linked.id)
    assert unlinked["conversation_id"] is None
    assert unlinked["session_id"] is None


def test_deleting_the_conversation_keeps_the_request(auth_client, make_request, db, conversation):
    req = make_request()
    req.conversation_id = conversation.id
    db.commit()

    # Delete through the temp DB. (DELETE /chat/{id} uses conversation_manager, which opens
    # its own SessionLocal on ./sarah.db, so tests must not call it.)
    db.delete(conversation)
    db.commit()

    rows = auth_client.get("/appointment-requests/").json()
    assert [r["id"] for r in rows] == [req.id]
    assert rows[0]["session_id"] is None
    assert rows[0]["conversation_id"] is None  # ON DELETE SET NULL (foreign keys on)


# ---------- migration script ----------

OLD_SCHEMA = [
    "CREATE TABLE conversations (id INTEGER PRIMARY KEY, session_id VARCHAR UNIQUE)",
    """CREATE TABLE appointment_requests (
        id INTEGER PRIMARY KEY, patient_id INTEGER NOT NULL, patient_name VARCHAR,
        doctor VARCHAR, service VARCHAR NOT NULL, preferred_date DATE NOT NULL,
        preferred_time TIME NOT NULL, status VARCHAR NOT NULL, created_at DATETIME NOT NULL,
        updated_at DATETIME, updated_by INTEGER)""",
    """INSERT INTO appointment_requests
        (id, patient_id, service, preferred_date, preferred_time, status, created_at)
        VALUES (1, 1, 'Braces', '2026-12-22', '10:00:00', 'PENDING', '2026-12-17 09:00:00')""",
]


def old_db():
    eng = create_engine("sqlite://")
    with eng.begin() as conn:
        for stmt in OLD_SCHEMA:
            conn.execute(text(stmt))
    return eng


def test_migration_adds_column_and_index_and_is_idempotent(capsys):
    from scripts.add_conversation_link import migrate

    eng = old_db()
    migrate(eng)
    insp = inspect(eng)
    assert "conversation_id" in {c["name"] for c in insp.get_columns("appointment_requests")}
    assert any(i["column_names"] == ["conversation_id"] for i in insp.get_indexes("appointment_requests"))
    with eng.connect() as conn:
        assert conn.execute(text("SELECT status, conversation_id FROM appointment_requests")).one() == ("PENDING", None)

    migrate(eng)
    cols = [c["name"] for c in inspect(eng).get_columns("appointment_requests")]
    assert cols.count("conversation_id") == 1
    assert "already exists" in capsys.readouterr().out


def test_migration_without_the_table_does_nothing(capsys):
    from scripts.add_conversation_link import migrate

    migrate(create_engine("sqlite://"))
    assert "no appointment_requests table" in capsys.readouterr().out.lower()
