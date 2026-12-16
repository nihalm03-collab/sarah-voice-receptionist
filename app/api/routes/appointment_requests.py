from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.database.connection import get_db
from app.models.appointment_request import AppointmentRequest
from app.models.patient import Patient

router = APIRouter(prefix="/appointment-requests", tags=["Appointment Requests"])


@router.get("/")
def list_appointment_requests(db: Session = Depends(get_db)):
    rows = (
        db.query(AppointmentRequest, Patient)
        .join(Patient, AppointmentRequest.patient_id == Patient.id)
        .order_by(AppointmentRequest.id.desc())
        .all()
    )

    return [
        {
            "id": request.id,
            "name": request.patient_name or patient.name,
            "doctor": request.doctor,
            "phone": patient.phone,
            "service": request.service,
            "preferred_date": str(request.preferred_date),
            "preferred_time": str(request.preferred_time),
            "status": request.status,
            "created_at": request.created_at.isoformat() if request.created_at else None,
        }
        for request, patient in rows
    ]