from datetime import date, time, datetime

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