from datetime import date, time, datetime
from enum import Enum

from sqlalchemy import (
    Column,
    Integer,
    String,
    Date,
    Time,
    DateTime,
    ForeignKey,
)

from app.database.connection import Base


class AppointmentStatus(str, Enum):
    PENDING = "PENDING"
    CONFIRMED = "CONFIRMED"
    REJECTED = "REJECTED"
    CANCELLED = "CANCELLED"


# status -> statuses it may change to. Anything else is a conflict (409).
ALLOWED_TRANSITIONS = {
    AppointmentStatus.PENDING: {
        AppointmentStatus.CONFIRMED,
        AppointmentStatus.REJECTED,
        AppointmentStatus.CANCELLED,
    },
    AppointmentStatus.CONFIRMED: {AppointmentStatus.CANCELLED},
    AppointmentStatus.REJECTED: set(),
    AppointmentStatus.CANCELLED: set(),
}


class AppointmentRequest(Base):
    __tablename__ = "appointment_requests"

    id = Column(Integer, primary_key=True, index=True)

    patient_id = Column(
        Integer,
        ForeignKey("patients.id"),
        nullable=False,
        index=True,
    )

    # The name given on this request. A phone number can belong to
    # several people, so the name is stored per request.
    patient_name = Column(String, nullable=True)
    # The doctor this request is for (optional, a name from CLINIC_INFO).
    doctor = Column(String, nullable=True)

    service = Column(String, nullable=False)
    preferred_date = Column(Date, nullable=False)
    preferred_time = Column(Time, nullable=False)

    status = Column(String, nullable=False, default="PENDING")

    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    # Set when staff change the status. NULL until then.
    updated_at = Column(DateTime, nullable=True)
    updated_by = Column(Integer, ForeignKey("users.id"), nullable=True)

    # The call this request came from. NULL for requests made outside a call.
    conversation_id = Column(
        Integer,
        ForeignKey("conversations.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
