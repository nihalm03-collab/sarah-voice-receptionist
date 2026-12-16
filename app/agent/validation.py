import re
import unicodedata
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo
from app.agent.doctors import find_doctor, slot_problem

IST = ZoneInfo("Asia/Kolkata")

# Change these to match the clinic.
OPENING_TIME = time(9, 0)
LAST_START_TIME = time(18, 30)  # the clinic closes at 19:00
CLOSED_WEEKDAYS = {6}           # Sunday (Monday is 0)
MAX_DAYS_AHEAD = 90

_DIGIT_WORDS = {
    "zero": "0", "oh": "0", "one": "1", "two": "2", "three": "3",
    "four": "4", "five": "5", "six": "6", "seven": "7", "eight": "8",
    "nine": "9",
    "പൂജ്യം": "0", "ഒന്ന്": "1", "രണ്ട്": "2", "മൂന്ന്": "3",
    "നാല്": "4", "നാൽ": "4", "അഞ്ച്": "5", "ആറ്": "6", "ഏഴ്": "7",
    "എട്ട്": "8", "ഒമ്പത്": "9", "ഒൻപത്": "9",
}
_REPEATS = {
    "double": 2, "triple": 3,
    "ഡബിൾ": 2, "ഇരട്ട": 2, "ട്രിപ്പിൾ": 3,
}


def _expand_spoken_digits(raw) -> str:
    """Turn 'nine four double seven' into '94 77' style digits."""
    text = "" if raw is None else str(raw).strip().lower()
    out = []
    repeat = 1
    for token in re.split(r"[\s,\-]+", text):
        if not token:
            continue
        if token in _REPEATS:
            repeat = _REPEATS[token]
            continue
        out.append(_DIGIT_WORDS.get(token, token) * repeat)
        repeat = 1
    return "".join(out)

NAME_MIN, NAME_MAX = 2, 80
SERVICE_MIN, SERVICE_MAX = 2, 100

_JOINERS = {"\u200c", "\u200d"}  # needed by Malayalam letters
_NAME_EXTRA = set(" .'-")
_SERVICE_EXTRA = set(" .,'-/&()")


class AppointmentValidationError(Exception):
    def __init__(self, problems: list[str]):
        self.problems = problems
        super().__init__("; ".join(problems))

    @property
    def message(self) -> str:
        # Written for the model. It never contains the caller's values.
        return "INVALID DETAIL: " + " ".join(self.problems)


class _Problem(Exception):
    pass


def _clean_text(raw) -> str:
    text = "" if raw is None else str(raw)
    text = re.sub(r"\s+", " ", text)
    text = "".join(ch for ch in text if unicodedata.category(ch) != "Cc")
    return text.strip()


def validate_name(raw) -> str:
    name = _clean_text(raw)
    if not (NAME_MIN <= len(name) <= NAME_MAX):
        raise _Problem(
            "The name is missing or the wrong length. Ask the caller to "
            "repeat the patient's full name."
        )
    for ch in name:
        category = unicodedata.category(ch)
        if category[0] in ("L", "M") or ch in _NAME_EXTRA or ch in _JOINERS:
            continue
        raise _Problem(
            "The name has characters that are not allowed. Ask the caller "
            "to repeat the patient's full name."
        )
    return name


def validate_service(raw) -> str:
    service = _clean_text(raw)
    if not (SERVICE_MIN <= len(service) <= SERVICE_MAX):
        raise _Problem(
            "The service is missing or the wrong length. Ask the caller "
            "what treatment they need."
        )
    for ch in service:
        category = unicodedata.category(ch)
        if (
            category[0] in ("L", "M", "N")
            or ch in _SERVICE_EXTRA
            or ch in _JOINERS
        ):
            continue
        raise _Problem(
            "The service has characters that are not allowed. Ask the "
            "caller what treatment they need."
        )
    return service


def validate_phone(raw) -> str:
    digits = _expand_spoken_digits(raw)

    if digits.startswith("+91") and len(digits) == 13:
        digits = digits[3:]
    elif digits.startswith("91") and len(digits) == 12:
        digits = digits[2:]
    elif digits.startswith("0") and len(digits) == 11:
        digits = digits[1:]

    if not re.fullmatch(r"[6-9][0-9]{9}", digits):
        raise _Problem(
            "The phone number must be exactly 10 digits and start with 6, "
            "7, 8 or 9. Ask the caller to repeat the number."
        )
    return digits


def validate_date(raw, now: datetime) -> date:
    try:
        value = date.fromisoformat(str(raw).strip())
    except ValueError:
        raise _Problem(
            "The preferred date is not a valid YYYY-MM-DD date. Ask the "
            "caller for the date again."
        )

    today = now.date()

    if value < today:
        raise _Problem(
            "The preferred date is in the past. Ask the caller for a "
            "future date."
        )
    if value > today + timedelta(days=MAX_DAYS_AHEAD):
        raise _Problem(
            f"The preferred date is more than {MAX_DAYS_AHEAD} days away. "
            "Ask the caller for an earlier date."
        )
    if value.weekday() in CLOSED_WEEKDAYS:
        raise _Problem(
            "The clinic is closed on Sundays. Ask the caller for a day "
            "from Monday to Saturday."
        )
    return value


def validate_time(raw) -> time:
    match = re.fullmatch(
        r"([0-9]{1,2}):([0-9]{2})(?::[0-9]{2})?", str(raw).strip()
    )
    try:
        if match is None:
            raise ValueError
        value = time(int(match.group(1)), int(match.group(2)))
    except ValueError:
        raise _Problem(
            "The preferred time is not a valid HH:MM time. Ask the caller "
            "for the time again."
        )

    if not (OPENING_TIME <= value <= LAST_START_TIME):
        raise _Problem(
            "The preferred time is outside appointment hours. The clinic "
            "is open from 9:00 AM to 7:00 PM, but the last appointment "
            "starts at 6:30 PM. Ask the caller for a time between 9:00 AM "
            "and 6:30 PM."
        )
    return value

def validate_doctor(raw) -> str:
    doctor = find_doctor(raw)
    if doctor is None:
        raise _Problem(
            "That is not one of the clinic's doctors. Use the doctor's name "
            "exactly as listed in the verified information, or ask the "
            "caller which doctor they want."
        )
    return doctor["name"]

def validate_appointment(arguments: dict, now: datetime | None = None) -> dict:
    now = now or datetime.now(IST)
    problems: list[str] = []
    cleaned: dict = {}

    checks = (
        ("name", lambda v: validate_name(v)),
        ("phone", lambda v: validate_phone(v)),
        ("service", lambda v: validate_service(v)),
        ("preferred_date", lambda v: validate_date(v, now)),
        ("preferred_time", lambda v: validate_time(v)),
    )

    for field, check in checks:
        try:
            cleaned[field] = check(arguments.get(field))
        except _Problem as exc:
            problems.append(str(exc))

    # The doctor is optional. If given, it must be a real doctor.
    raw_doctor = arguments.get("doctor")
    if raw_doctor is not None and str(raw_doctor).strip():
        try:
            cleaned["doctor"] = validate_doctor(raw_doctor)
        except _Problem as exc:
            problems.append(str(exc))

    # If the date is today, the time must still be ahead of us.
    if not problems and cleaned["preferred_date"] == now.date():
        slot = datetime.combine(
            cleaned["preferred_date"], cleaned["preferred_time"], tzinfo=IST
        )
        if slot <= now:
            problems.append(
                "That time has already passed today. Ask the caller for a "
                "later time or another day."
            )

    # The slot must fit the doctor's days and hours.
    if not problems and "doctor" in cleaned:
        message = slot_problem(
            find_doctor(cleaned["doctor"]),
            cleaned["preferred_date"],
            cleaned["preferred_time"],
        )
        if message:
            problems.append(message)

    if problems:
        raise AppointmentValidationError(problems)

    return cleaned


def validate_partial(arguments: dict, now: datetime | None = None) -> dict:
    """Check only the fields that are present, for early feedback."""
    now = now or datetime.now(IST)
    problems: list[str] = []
    cleaned: dict = {}

    checks = {
        "phone": validate_phone,
        "preferred_date": lambda v: validate_date(v, now),
        "preferred_time": validate_time,
        "doctor": validate_doctor,
    }

    for field, check in checks.items():
        value = arguments.get(field)
        if value is None or str(value).strip() == "":
            continue
        try:
            cleaned[field] = check(value)
        except _Problem as exc:
            problems.append(str(exc))

    if (
        not problems
        and "preferred_date" in cleaned
        and "preferred_time" in cleaned
        and cleaned["preferred_date"] == now.date()
    ):
        slot = datetime.combine(
            cleaned["preferred_date"], cleaned["preferred_time"], tzinfo=IST
        )
        if slot <= now:
            problems.append(
                "That time has already passed today. Ask the caller for a "
                "later time or another day."
            )

    if (
        not problems
        and "doctor" in cleaned
        and ("preferred_date" in cleaned or "preferred_time" in cleaned)
    ):
        message = slot_problem(
            find_doctor(cleaned["doctor"]),
            cleaned.get("preferred_date"),
            cleaned.get("preferred_time"),
        )
        if message:
            problems.append(message)

    if problems:
        raise AppointmentValidationError(problems)

    return cleaned