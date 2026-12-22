"""check_appointment_details (the early check). No DB, no network."""
import asyncio
from datetime import datetime, timedelta
from types import SimpleNamespace

from app.agent.tools import handle_check_details
from app.agent.validation import IST

PHONE = "9876500001"


def _next(weekday):
    d = (datetime.now(IST) + timedelta(days=14)).date()
    while d.weekday() != weekday:
        d += timedelta(days=1)
    return d.isoformat()


def a_monday():
    return _next(0)


def a_saturday():
    return _next(5)


def check(**arguments):
    seen = []

    async def callback(result):
        seen.append(result)

    asyncio.run(handle_check_details(SimpleNamespace(arguments=arguments, result_callback=callback)))
    assert len(seen) == 1
    return seen[0]


def test_phone_only_valid_returns_digits():
    assert check(phone=PHONE) == {"valid": True, "phone_digits": PHONE}


def test_bad_phone_is_invalid():
    result = check(phone="12345")
    assert result["valid"] is False
    assert result["message"].startswith("INVALID DETAIL")


def test_date_only_check_uses_the_doctors_days():
    """The prompt checks the day as soon as it is known, before the time."""
    off = check(doctor="Doctor Fathima Rahman", preferred_date=a_monday())
    assert off["valid"] is False and "Monday" in off["message"]

    on = check(doctor="Doctor Fathima Rahman", preferred_date=a_saturday())
    assert on == {"valid": True}


def test_doctor_off_that_day_is_reported_with_date_and_time():
    result = check(
        doctor="Doctor Fathima Rahman", preferred_date=a_monday(), preferred_time="14:00"
    )
    assert result["valid"] is False and "Monday" in result["message"]
