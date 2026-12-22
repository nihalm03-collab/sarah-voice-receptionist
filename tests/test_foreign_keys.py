"""SQLite foreign keys are enforced, and the delete paths cope with that.

Temp DBs only. The check script is run against a temp file, never ./sarah.db.
"""
import sqlite3

import pytest
from sqlalchemy import create_engine, event, text
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import app.agent.conversation as conversation_module
from app.database.connection import Base, configure_sqlite
from app.models.appointment_request import AppointmentRequest
from app.models.conversation import Conversation
from app.models.message import Message
from app.models.patient import Patient
from app.models.user import User
from tests.conftest import CSRF


# ---------- the app's connection hook ----------

def test_app_connections_enforce_foreign_keys():
    raw = sqlite3.connect(":memory:")
    configure_sqlite(raw, None)
    assert raw.execute("PRAGMA foreign_keys").fetchone()[0] == 1
    raw.close()


# ---------- deleting a patient ----------

def test_delete_patient_with_requests_is_409_and_keeps_everything(auth_client, make_request, db):
    req = make_request()
    res = auth_client.delete(f"/patients/{req.patient_id}", headers=CSRF)
    assert res.status_code == 409
    assert "appointment request" in res.json()["detail"]
    db.expire_all()
    assert db.get(Patient, req.patient_id) is not None
    assert db.get(AppointmentRequest, req.id) is not None


def test_delete_patient_without_requests_still_works(auth_client, db):
    patient = Patient(name="Test Patient", phone="9876500005", service="Braces")
    db.add(patient)
    db.commit()
    patient_id = patient.id
    res = auth_client.delete(f"/patients/{patient_id}", headers=CSRF)
    assert res.status_code == 200
    db.expire_all()
    assert db.get(Patient, patient_id) is None


# ---------- deleting a conversation ----------

OLD_REQUESTS_TABLE = """
CREATE TABLE appointment_requests (
    id INTEGER PRIMARY KEY, patient_id INTEGER NOT NULL REFERENCES patients(id),
    patient_name VARCHAR, doctor VARCHAR, service VARCHAR NOT NULL,
    preferred_date DATE NOT NULL, preferred_time TIME NOT NULL, status VARCHAR NOT NULL,
    created_at DATETIME NOT NULL, updated_at DATETIME, updated_by INTEGER REFERENCES users(id),
    conversation_id INTEGER REFERENCES conversations(id)
)"""  # conversation_id WITHOUT "ON DELETE SET NULL", as an older DB might have it


@pytest.fixture
def strict_old_db(monkeypatch):
    eng = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)

    @event.listens_for(eng, "connect")
    def _fk_on(dbapi_connection, _record):
        dbapi_connection.execute("PRAGMA foreign_keys=ON")

    Base.metadata.create_all(
        eng, tables=[Patient.__table__, User.__table__, Conversation.__table__, Message.__table__]
    )
    with eng.begin() as conn:
        conn.execute(text(OLD_REQUESTS_TABLE))
    factory = sessionmaker(bind=eng)
    monkeypatch.setattr(conversation_module, "SessionLocal", factory)
    return factory


def seed_linked_call(factory):
    with factory() as db:
        convo = Conversation(session_id="pc-del")
        patient = Patient(name="Test Patient", phone="9876500006", service="Braces")
        db.add_all([convo, patient])
        db.flush()
        db.add(Message(conversation_id=convo.id, role="user", content="hello"))
        db.execute(text(
            "INSERT INTO appointment_requests (patient_id, service, preferred_date, preferred_time, "
            "status, created_at, conversation_id) VALUES (:p, 'Braces', '2027-01-05', '10:00:00', "
            "'PENDING', '2026-12-18 09:00:00', :c)"
        ), {"p": patient.id, "c": convo.id})
        db.commit()
        return convo.id


def test_deleting_a_call_unlinks_requests_even_without_set_null(strict_old_db):
    convo_id = seed_linked_call(strict_old_db)

    assert conversation_module.conversation_manager.delete_conversation("pc-del") is True

    with strict_old_db() as db:
        assert db.get(Conversation, convo_id) is None
        assert db.query(Message).count() == 0
        row = db.execute(text("SELECT status, conversation_id FROM appointment_requests")).one()
        assert tuple(row) == ("PENDING", None)  # request kept, link cleared


def test_deleting_unknown_call_returns_false(strict_old_db):
    assert conversation_module.conversation_manager.delete_conversation("nope") is False


# ---------- read-only check script ----------

def make_file_db(path, orphan):
    con = sqlite3.connect(path)
    con.executescript("""
        CREATE TABLE patients (id INTEGER PRIMARY KEY, name TEXT);
        CREATE TABLE appointment_requests (id INTEGER PRIMARY KEY,
            patient_id INTEGER REFERENCES patients(id));
        INSERT INTO patients VALUES (1, 'Test Patient');
        INSERT INTO appointment_requests VALUES (1, 1);
    """)
    if orphan:
        con.execute("INSERT INTO appointment_requests VALUES (2, 99)")  # FKs off: allowed
    con.commit()
    con.close()


def test_check_script_reports_orphans_without_changing_the_file(tmp_path, capsys):
    from scripts.check_foreign_keys import check

    db_file = tmp_path / "copy.db"
    make_file_db(db_file, orphan=True)
    before = db_file.read_bytes()

    assert check(str(db_file)) == 1
    out = capsys.readouterr().out
    assert "appointment_requests -> patients: 1" in out
    assert "Test Patient" not in out  # counts only, never row contents
    assert db_file.read_bytes() == before


def test_check_script_clean_db(tmp_path, capsys):
    from scripts.check_foreign_keys import check

    db_file = tmp_path / "clean.db"
    make_file_db(db_file, orphan=False)
    assert check(str(db_file)) == 0
    assert "No foreign key problems" in capsys.readouterr().out


def test_check_script_missing_file(tmp_path, capsys):
    from scripts.check_foreign_keys import check

    assert check(str(tmp_path / "missing.db")) == 2
    assert not (tmp_path / "missing.db").exists()  # read-only: never creates a DB
