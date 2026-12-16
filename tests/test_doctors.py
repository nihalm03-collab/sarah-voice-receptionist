from datetime import datetime

import pytest

from app.agent.doctors import describe_timings, find_doctor
from app.agent.validation import (
    IST,
    AppointmentValidationError,
    validate_appointment,
    validate_partial,
)

NOW = datetime(2026, 12, 2, 10, 0, tzinfo=IST)  # a Wednesday


def good(**changes):
    data = {
        "name": "Athira Nair",
        "phone": "9876500003",
        "service": "General dental consultation",
        "preferred_date": "2026-12-05",  # Saturday
        "preferred_time": "11:00",
        "doctor": "Doctor Anitha Menon",
    }
    data.update(changes)
    return data


def test_timings_text_comes_from_the_data():
    assert describe_timings(find_doctor("Anitha")) == "Monday to Saturday, 9 AM to 1 PM"
    assert describe_timings(find_doctor("Rahul")) == "Monday, Wednesday and Friday, 2 PM to 7 PM"
    assert describe_timings(find_doctor("Fathima")) == "Tuesday, Thursday and Saturday, 10 AM to 6 PM"


@pytest.mark.parametrize("name", [
    "Doctor Anitha Menon", "anitha menon", "Dr. Anitha Menon",
    "ഡോക്ടർ അനിത മേനോൻ", "Anitha",
])
def test_doctor_names_are_found(name):
    assert find_doctor(name)["name"] == "Doctor Anitha Menon"


def test_valid_booking_returns_the_english_doctor_name():
    assert validate_appointment(good(doctor="anitha"), now=NOW)["doctor"] == "Doctor Anitha Menon"


def test_doctor_is_optional():
    data = good()
    del data["doctor"]
    assert "doctor" not in validate_appointment(data, now=NOW)


@pytest.mark.parametrize("changes", [
    {"doctor": "Doctor Nobody"},
    {"doctor": "Doctor Fathima Rahman", "preferred_date": "2026-12-04"},  # Friday
    {"preferred_time": "14:00"},   # after Anitha's hours
    {"preferred_time": "12:45"},   # inside the last 30 minutes
    {"preferred_time": "08:30"},   # before the clinic opens
])
def test_bad_doctor_slots_are_rejected(changes):
    with pytest.raises(AppointmentValidationError):
        validate_appointment(good(**changes), now=NOW)


def test_last_slot_of_the_doctor_is_allowed():
    assert validate_appointment(good(preferred_time="12:30"), now=NOW)


def test_partial_doctor_and_day():
    with pytest.raises(AppointmentValidationError):
        validate_partial({"doctor": "Doctor Fathima Rahman", "preferred_date": "2026-12-04"}, now=NOW)


def test_partial_doctor_and_time():
    with pytest.raises(AppointmentValidationError):
        validate_partial({"doctor": "Doctor Anitha Menon", "preferred_time": "15:00"}, now=NOW)


def test_partial_doctor_alone_is_ok():
    assert validate_partial({"doctor": "Doctor Rahul Varghese"}, now=NOW) == {
        "doctor": "Doctor Rahul Varghese"
    }