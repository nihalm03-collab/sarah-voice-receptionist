from sqlalchemy.orm import Session
from app.models.patient import Patient
from app.models.appointment_request import AppointmentRequest
from datetime import date, time


def get_patient_by_phone(db: Session, phone: str):
    return (
        db.query(Patient)
        .filter(Patient.phone == phone)
        .first()
    )

def get_or_create_patient(
    db: Session,
    name: str,
    phone: str,
    service: str,
):
    patient = get_patient_by_phone(db, phone)

    if patient:
        return patient

    patient = Patient(
        name=name,
        phone=phone,
        service=service,
    )

    db.add(patient)
    db.flush()

    return patient

def create_appointment_request(
    db: Session,
    patient_id: int,
    service: str,
    preferred_date: date,
    preferred_time: time,
    patient_name: str | None = None,
    doctor: str | None = None,
):
    appointment = AppointmentRequest(
        patient_id=patient_id,
        patient_name=patient_name,
        doctor=doctor,
        service=service,
        preferred_date=preferred_date,
        preferred_time=preferred_time,
        status="PENDING",
    )

    db.add(appointment)
    db.flush()

    return appointment

def book_appointment_request(
    db: Session,
    name: str,
    phone: str,
    service: str,
    preferred_date: date,
    preferred_time: time,
    doctor: str | None = None,
):
    try:
        patient = get_or_create_patient(
            db,
            name,
            phone,
            service,
        )

        appointment = create_appointment_request(
            db,
            patient.id,
            service,
            preferred_date,
            preferred_time,
            patient_name=name,
            doctor=doctor,
        )

        db.commit()
        db.refresh(appointment)

        return appointment

    except Exception:
        db.rollback()
        raise