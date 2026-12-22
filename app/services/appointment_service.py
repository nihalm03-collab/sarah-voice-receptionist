import threading

from sqlalchemy.orm import Session
from app.models.patient import Patient
from app.models.appointment_request import (
    ALLOWED_TRANSITIONS,
    AppointmentRequest,
    AppointmentStatus,
)
from datetime import date, time, datetime, timedelta, timezone

from app.agent.validation import IST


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
    conversation_id: int | None = None,
):
    appointment = AppointmentRequest(
        patient_id=patient_id,
        patient_name=patient_name,
        doctor=doctor,
        service=service,
        preferred_date=preferred_date,
        preferred_time=preferred_time,
        status="PENDING",
        conversation_id=conversation_id,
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
    conversation_id: int | None = None,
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
            conversation_id=conversation_id,
        )

        db.commit()
        db.refresh(appointment)

        return appointment

    except Exception:
        db.rollback()
        raise


# A repeat of the same PENDING request within this window is the same request
# (an LLM retry, or a retry after a barge-in cancelled the first tool call).
DUPLICATE_WINDOW = timedelta(minutes=30)


def find_recent_duplicate(
    db: Session,
    name: str,
    phone: str,
    service: str,
    preferred_date: date,
    preferred_time: time,
):
    cutoff = datetime.now(timezone.utc).replace(tzinfo=None) - DUPLICATE_WINDOW
    return (
        db.query(AppointmentRequest)
        .join(Patient, AppointmentRequest.patient_id == Patient.id)
        .filter(
            Patient.phone == phone,
            AppointmentRequest.patient_name == name,
            AppointmentRequest.service == service,
            AppointmentRequest.preferred_date == preferred_date,
            AppointmentRequest.preferred_time == preferred_time,
            AppointmentRequest.status == AppointmentStatus.PENDING.value,
            AppointmentRequest.created_at >= cutoff,
        )
        .order_by(AppointmentRequest.id.desc())
        .first()
    )


def book_or_reuse_request(
    db: Session,
    name: str,
    phone: str,
    service: str,
    preferred_date: date,
    preferred_time: time,
    doctor: str | None = None,
    conversation_id: int | None = None,
) -> tuple[AppointmentRequest, bool]:
    """Save a request, or return the same PENDING one saved in the last 30 minutes.

    Returns (request, created). Callers must serialise calls (see tools.py) so two
    identical saves cannot both miss each other.
    """
    existing = find_recent_duplicate(
        db, name, phone, service, preferred_date, preferred_time
    )
    if existing is not None:
        return existing, False

    appointment = book_appointment_request(
        db=db,
        name=name,
        phone=phone,
        service=service,
        preferred_date=preferred_date,
        preferred_time=preferred_time,
        doctor=doctor,
        conversation_id=conversation_id,
    )
    return appointment, True


def _now_ist() -> datetime:
    """The current time in IST. Tests replace this to freeze the clock."""
    return datetime.now(IST)


def slot_has_passed(
    preferred_date: date, preferred_time: time, now: datetime | None = None
) -> bool:
    """True if the appointment time is now or earlier (IST).

    Same rule as validate_appointment's "that time has already passed today".
    """
    now = (now or _now_ist()).astimezone(IST)
    return datetime.combine(preferred_date, preferred_time, tzinfo=IST) <= now


class RequestNotFound(Exception):
    pass


class SlotInPast(Exception):
    """A request whose time has passed cannot be confirmed."""


class InvalidTransition(Exception):
    def __init__(self, current: str, wanted: str):
        super().__init__(f"Cannot change status from {current} to {wanted}")
        self.current = current
        self.wanted = wanted


class SlotTaken(Exception):
    """The doctor already has a CONFIRMED request at this date and time."""

    def __init__(self, other_id: int, doctor: str):
        super().__init__(
            f"{doctor} already has a confirmed appointment at this date and time "
            f"(request #{other_id}). Reject this request or ask the patient for another time."
        )
        self.other_id = other_id


# Confirmations run one at a time in this process, so the "is the slot free?" check
# and the update cannot interleave between two staff confirming the same slot.
_confirm_lock = threading.Lock()


def change_request_status(
    db: Session,
    request_id: int,
    new_status: AppointmentStatus,
    user_id: int | None,
) -> AppointmentRequest:
    """Move a request to a new status if the workflow allows it.

    The UPDATE only matches while the status is still the one we checked, so two
    staff members acting at once cannot both win.
    """
    if new_status == AppointmentStatus.CONFIRMED:
        with _confirm_lock:
            return _change_status(db, request_id, new_status, user_id)
    return _change_status(db, request_id, new_status, user_id)


def _confirmed_clash(db: Session, request: AppointmentRequest):
    """Another CONFIRMED request for the same doctor, date and time, if any.

    Requests without a doctor ("Any doctor") are not checked: the clinic assigns
    the doctor, so there is no doctor slot to clash on.
    """
    if not request.doctor:
        return None
    return (
        db.query(AppointmentRequest)
        .filter(
            AppointmentRequest.id != request.id,
            AppointmentRequest.doctor == request.doctor,
            AppointmentRequest.preferred_date == request.preferred_date,
            AppointmentRequest.preferred_time == request.preferred_time,
            AppointmentRequest.status == AppointmentStatus.CONFIRMED.value,
        )
        .first()
    )


def _change_status(
    db: Session,
    request_id: int,
    new_status: AppointmentStatus,
    user_id: int | None,
) -> AppointmentRequest:
    request = db.get(AppointmentRequest, request_id)
    if request is None:
        raise RequestNotFound()

    try:
        current = AppointmentStatus(request.status)
    except ValueError:
        raise InvalidTransition(request.status, new_status.value)
    if new_status not in ALLOWED_TRANSITIONS[current]:
        raise InvalidTransition(current.value, new_status.value)
    # Only Confirm is blocked. Reject and Cancel stay allowed, so staff can tidy old rows.
    if new_status == AppointmentStatus.CONFIRMED and slot_has_passed(
        request.preferred_date, request.preferred_time
    ):
        raise SlotInPast()
    if new_status == AppointmentStatus.CONFIRMED:
        clash = _confirmed_clash(db, request)
        if clash is not None:
            raise SlotTaken(clash.id, request.doctor)

    changed = (
        db.query(AppointmentRequest)
        .filter(
            AppointmentRequest.id == request_id,
            AppointmentRequest.status == current.value,
        )
        .update(
            {
                "status": new_status.value,
                "updated_at": datetime.now(timezone.utc).replace(tzinfo=None),
                "updated_by": user_id,
            },
            synchronize_session=False,
        )
    )
    if changed != 1:
        db.rollback()
        raise InvalidTransition(current.value, new_status.value)
    db.commit()
    db.refresh(request)
    return request
