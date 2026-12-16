import re
from datetime import date, datetime, time, timedelta

from app.agent.clinic_config import CLINIC_INFO

SLOT_MINUTES = 30

_WEEKDAYS = [
    "Monday", "Tuesday", "Wednesday", "Thursday",
    "Friday", "Saturday", "Sunday",
]
_TITLE = re.compile(r"^(doctor|dr\.?|ഡോക്ടർ)\s+", re.IGNORECASE)


def get_doctors() -> list[dict]:
    return CLINIC_INFO.get("doctors", [])


def _parse_hhmm(value: str) -> time:
    hour, minute = value.split(":")
    return time(int(hour), int(minute))


def _normalize(name) -> str:
    text = re.sub(r"\s+", " ", str(name or "")).strip().lower()
    return _TITLE.sub("", text)


def find_doctor(raw) -> dict | None:
    wanted = _normalize(raw)
    if not wanted:
        return None

    for doctor in get_doctors():
        if wanted in (
            _normalize(doctor["name"]),
            _normalize(doctor.get("name_ml", "")),
        ):
            return doctor

    # A first name alone is accepted when only one doctor has it.
    matches = [
        d for d in get_doctors()
        if wanted in _normalize(d["name"]).split()
    ]
    return matches[0] if len(matches) == 1 else None


def describe_days(days: list[int]) -> str:
    days = sorted(days)
    names = [_WEEKDAYS[d] for d in days]
    if len(days) > 2 and days == list(range(days[0], days[-1] + 1)):
        return f"{names[0]} to {names[-1]}"
    if len(names) == 1:
        return names[0]
    return ", ".join(names[:-1]) + " and " + names[-1]


def _fmt_time(value: time) -> str:
    suffix = "AM" if value.hour < 12 else "PM"
    hour = value.hour % 12 or 12
    if value.minute == 0:
        return f"{hour} {suffix}"
    return f"{hour}:{value.minute:02d} {suffix}"


def describe_timings(doctor: dict) -> str:
    start = _fmt_time(_parse_hhmm(doctor["start"]))
    end = _fmt_time(_parse_hhmm(doctor["end"]))
    return f"{describe_days(doctor['days'])}, {start} to {end}"


def slot_problem(doctor: dict, on: date | None, at: time | None) -> str | None:
    """A message for the model if the slot does not fit, else None."""
    timings = describe_timings(doctor)

    if on is not None and on.weekday() not in doctor["days"]:
        return (
            f"{doctor['name']} does not work on {_WEEKDAYS[on.weekday()]}s. "
            f"Usual timings: {timings}. Ask the caller for a day within "
            "these timings, or whether another doctor would do."
        )

    if at is not None:
        start = _parse_hhmm(doctor["start"])
        end = _parse_hhmm(doctor["end"])
        last_start = (
            datetime.combine(date.today(), end)
            - timedelta(minutes=SLOT_MINUTES)
        ).time()
        if not (start <= at <= last_start):
            return (
                f"That time is outside {doctor['name']}'s usual timings. "
                f"Usual timings: {timings}, and the last appointment "
                f"starts at {_fmt_time(last_start)}. Ask the caller for a "
                "time within these timings."
            )

    return None