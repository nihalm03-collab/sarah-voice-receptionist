from pydantic import BaseModel, Field, ConfigDict
from typing import Optional


class PatientCreate(BaseModel):
    name: str = Field(min_length=2)
    phone: str = Field(
        min_length=10,
        max_length=10,
        pattern=r"^[0-9]{10}$"
    )
    service: Optional[str] = None


class PatientResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    phone: str
    service: Optional[str] = None