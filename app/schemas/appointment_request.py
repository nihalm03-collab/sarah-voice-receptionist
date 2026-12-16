from datetime import date, time, datetime
from pydantic import BaseModel, ConfigDict, Field


class AppointmentRequestCreate(BaseModel):
    patient_id: int
    service: str = Field(min_length=2)
    preferred_date: date
    preferred_time: time


class AppointmentRequestResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    patient_id: int
    service: str
    preferred_date: date
    preferred_time: time
    status: str
    created_at: datetime