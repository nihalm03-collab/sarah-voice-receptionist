from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.security import get_current_user
from app.database.connection import get_db
from app.models.appointment_request import AppointmentRequest, AppointmentStatus
from app.models.conversation import Conversation
from app.models.patient import Patient
from app.models.user import User
from app.services.appointment_service import (
    InvalidTransition,
    RequestNotFound,
    SlotInPast,
    SlotTaken,
    change_request_status,
    slot_has_passed,
)

router = APIRouter(prefix="/appointment-requests", tags=["Appointment Requests"])


class StatusUpdate(BaseModel):
    status: AppointmentStatus


def _item(
    request: AppointmentRequest,
    patient: Patient | None,
    conversation: Conversation | None,
) -> dict:
    return {
        "id": request.id,
        "name": request.patient_name or (patient.name if patient else None),
        "doctor": request.doctor,
        "phone": patient.phone if patient else None,
        "service": request.service,
        "preferred_date": str(request.preferred_date),
        "preferred_time": str(request.preferred_time),
        "status": request.status,
        "created_at": request.created_at.isoformat() if request.created_at else None,
        "updated_at": request.updated_at.isoformat() if request.updated_at else None,
        # Computed here (IST) so the browser's timezone cannot disagree. The UI hides Confirm.
        "slot_passed": slot_has_passed(request.preferred_date, request.preferred_time),
        # The call this came from. session_id opens it on the call details page.
        "conversation_id": conversation.id if conversation else None,
        "session_id": conversation.session_id if conversation else None,
    }


@router.get("/")
def list_appointment_requests(db: Session = Depends(get_db)):
    rows = (
        db.query(AppointmentRequest, Patient, Conversation)
        .join(Patient, AppointmentRequest.patient_id == Patient.id)
        .outerjoin(Conversation, AppointmentRequest.conversation_id == Conversation.id)
        .order_by(AppointmentRequest.id.desc())
        .all()
    )

    return [_item(request, patient, convo) for request, patient, convo in rows]


@router.patch("/{request_id}")
def update_appointment_request_status(
    request_id: int,
    body: StatusUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    # The dev user used when AUTH_ENABLED=false has id 0, which is not a real row.
    user_id = user.id if user.id else None
    try:
        request = change_request_status(db, request_id, body.status, user_id)
    except RequestNotFound:
        raise HTTPException(status_code=404, detail="Appointment request not found")
    except InvalidTransition as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    except SlotTaken as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    except SlotInPast:
        raise HTTPException(
            status_code=409,
            detail=(
                "This appointment time has already passed, so it cannot be "
                "confirmed. Reject or cancel it instead."
            ),
        )

    conversation = (
        db.get(Conversation, request.conversation_id) if request.conversation_id else None
    )
    return _item(request, db.get(Patient, request.patient_id), conversation)
