"""Shared test setup: a temporary SQLite DB and a real login.

Nothing here touches ./sarah.db or the network. Auth stays ENABLED so tests
exercise the real login, cookie and CSRF rules.
"""
import os

# Dummy values, set before the app is imported. Real values are never needed.
os.environ.setdefault("SARVAM_API_KEY", "dummy-not-a-real-key")
os.environ.setdefault("JWT_SECRET_KEY", "dummy-jwt-secret-key-0123456789-abcdefghij")
os.environ["AUTH_ENABLED"] = "true"
os.environ["ENVIRONMENT"] = "development"

from datetime import date, datetime, time, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.agent.validation import IST
from app.core.security import hash_password
from app.database.connection import Base, get_db
from app.main import app
from app.models.appointment_request import AppointmentRequest
from app.models.patient import Patient
from app.models.user import User

CSRF = {"X-Sarah-CSRF": "1"}
PASSWORD = "a-long-test-password-1"


@pytest.fixture(autouse=True)
def no_real_database(monkeypatch):
    """Code that opens its own SessionLocal (not get_db) would hit ./sarah.db.
    Fail loudly instead. A test that needs it points it at the temp DB itself."""
    import app.agent.conversation as conversation
    import app.agent.tools as tools

    def forbidden(*_args, **_kwargs):
        raise RuntimeError("Tests must not open ./sarah.db (SessionLocal). Use the temp DB.")

    monkeypatch.setattr(conversation, "SessionLocal", forbidden)
    monkeypatch.setattr(tools, "SessionLocal", forbidden)


@pytest.fixture
def engine():
    eng = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    @event.listens_for(eng, "connect")
    def _foreign_keys_on(dbapi_connection, _record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    Base.metadata.create_all(bind=eng)
    yield eng
    eng.dispose()


@pytest.fixture
def session_factory(engine):
    return sessionmaker(bind=engine, autoflush=False)


@pytest.fixture
def db(session_factory):
    session = session_factory()
    yield session
    session.close()


@pytest.fixture
def client(session_factory):
    """TestClient on the temp DB. No lifespan runs, so create_tables never touches sarah.db."""

    def override_get_db():
        session = session_factory()
        try:
            yield session
        finally:
            session.close()

    from app.api.routes import auth as auth_routes

    auth_routes._failed.clear()
    app.dependency_overrides[get_db] = override_get_db
    yield TestClient(app)
    app.dependency_overrides.clear()
    auth_routes._failed.clear()


@pytest.fixture
def make_user(db):
    def _make(email="staff@example.com", role="staff", active=True):
        user = User(
            email=email,
            password_hash=hash_password(PASSWORD),
            role=role,
            is_active=active,
        )
        db.add(user)
        db.commit()
        db.refresh(user)
        return user

    return _make


@pytest.fixture
def login(client):
    """Log in through the real endpoint. Returns the response (cookie is kept on the client)."""

    def _login(email="staff@example.com", password=PASSWORD):
        return client.post("/api/auth/login", json={"email": email, "password": password})

    return _login


@pytest.fixture
def staff_user(make_user):
    return make_user()


@pytest.fixture
def auth_client(client, staff_user, login):
    """A client signed in as staff_user (session cookie set)."""
    assert login().status_code == 200
    return client


@pytest.fixture
def make_request(db):
    """Insert an appointment request directly. Placeholder data only."""

    def _make(
        status="PENDING",
        phone="9876500001",
        doctor="Doctor Fathima Rahman",
        preferred_date=None,
        preferred_time=time(10, 0),
    ):
        # Default: a week from today (IST), so tests never go stale as the calendar moves.
        if preferred_date is None:
            preferred_date = datetime.now(IST).date() + timedelta(days=7)
        patient = Patient(name="Test Patient", phone=phone, service="Root canal treatment")
        db.add(patient)
        db.flush()
        req = AppointmentRequest(
            patient_id=patient.id,
            patient_name="Test Patient",
            doctor=doctor,
            service="Root canal treatment",
            preferred_date=preferred_date,
            preferred_time=preferred_time,
            status=status,
        )
        db.add(req)
        db.commit()
        db.refresh(req)
        return req

    return _make
