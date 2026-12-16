from datetime import date, time

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database.connection import Base
from app.models.patient import Patient
from app.models.appointment_request import AppointmentRequest
from app.services.appointment_service import book_appointment_request

from sqlalchemy.exc import IntegrityError

engine = create_engine(
    "sqlite://",
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)

TestingSessionLocal = sessionmaker(
    bind=engine,
    autoflush=False,
    autocommit=False,
)

Base.metadata.create_all(bind=engine)

db = TestingSessionLocal()

try:
    try:
        book_appointment_request(
            db=db,
            name="Rollback Test",
            phone="9876500002",
            service="Root Canal",
            preferred_date=None,  # Intentionally invalid
            preferred_time=time(10, 30),
        )

    except IntegrityError:
        print("Expected database error: IntegrityError")

    patient = (
        db.query(Patient)
        .filter(Patient.phone == "9876500002")
        .first()
    )

    print("Patient after failed appointment:", patient)

    assert patient is None

    print("Rollback verified: patient was not saved.")

finally:
    db.close()
    Base.metadata.drop_all(bind=engine)
    engine.dispose()

