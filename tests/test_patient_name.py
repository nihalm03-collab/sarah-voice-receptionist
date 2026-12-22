from datetime import date, time

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.routes.appointment_requests import list_appointment_requests
from app.database.connection import Base
from app.models.appointment_request import AppointmentRequest
from app.models.conversation import Conversation
from app.models.patient import Patient
from app.services.appointment_service import book_appointment_request


def make_session():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(
        bind=engine,
        tables=[Patient.__table__, Conversation.__table__, AppointmentRequest.__table__],
    )
    return sessionmaker(bind=engine)()


def book(db, name):
    return book_appointment_request(
        db=db,
        name=name,
        phone="9876500004",
        service="General dental consultation",
        preferred_date=date(2026, 12, 4),
        preferred_time=time(12, 0),
    )


def test_same_phone_different_names_keeps_each_name():
    db = make_session()
    try:
        book(db, "Nihal Ali")
        book(db, "Anirudh")

        rows = list_appointment_requests(db=db)

        assert [r["name"] for r in rows] == ["Anirudh", "Nihal Ali"]
        assert db.query(Patient).count() == 1
    finally:
        db.close()


def test_old_rows_without_a_name_fall_back_to_the_patient():
    db = make_session()
    try:
        patient = Patient(name="Old Name", phone="9876500004", service="x")
        db.add(patient)
        db.flush()
        db.add(
            AppointmentRequest(
                patient_id=patient.id,
                service="x",
                preferred_date=date(2026, 12, 4),
                preferred_time=time(12, 0),
                status="PENDING",
            )
        )
        db.commit()

        rows = list_appointment_requests(db=db)

        assert rows[0]["name"] == "Old Name"
    finally:
        db.close()