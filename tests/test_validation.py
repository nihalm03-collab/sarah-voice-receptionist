from datetime import datetime

import pytest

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
        "service": "Root canal treatment",
        "preferred_date": "2026-12-03",
        "preferred_time": "15:00",
    }
    data.update(changes)
    return data


def test_valid_request():
    result = validate_appointment(good(), now=NOW)
    assert result["phone"] == "9876500003"


def test_phone_prefix_is_removed():
    result = validate_appointment(good(phone="+91 98765 00003"), now=NOW)
    assert result["phone"] == "9876500003"


def test_malayalam_names_are_allowed():
    assert validate_appointment(good(name="അപർണ"), now=NOW)
    assert validate_appointment(good(name="ശ്രീജ"), now=NOW)


@pytest.mark.parametrize("changes", [
    {"phone": "98470"},
    {"phone": "5027185443"},
    {"phone": None},
    {"name": "Amal123"},
    {"name": "<b>x</b>"},
    {"service": "x" * 200},
    {"preferred_date": "2026-12-01"},   # past
    {"preferred_date": "2026-12-06"},   # Sunday
    {"preferred_date": "2027-06-01"},   # too far ahead
    {"preferred_date": "not-a-date"},
    {"preferred_time": "08:00"},        # before opening
    {"preferred_time": "19:00"},        # after last start
    {"preferred_time": "25:99"},
    {"preferred_date": "2026-12-02", "preferred_time": "09:30"},  # passed today
])
def test_bad_values_are_rejected(changes):
    with pytest.raises(AppointmentValidationError):
        validate_appointment(good(**changes), now=NOW)


def test_all_problems_are_reported_together():
    with pytest.raises(AppointmentValidationError) as exc:
        validate_appointment(
            good(phone="1", preferred_date="2026-12-06"), now=NOW
        )
    assert len(exc.value.problems) == 2


def test_partial_checks_only_given_fields():
    assert validate_partial({"phone": "9876500003"}, now=NOW) == {"phone": "9876500003"}


def test_partial_rejects_bad_phone():
    with pytest.raises(AppointmentValidationError):
        validate_partial({"phone": "1234567890"}, now=NOW)


def test_partial_rejects_late_time():
    with pytest.raises(AppointmentValidationError):
        validate_partial({"preferred_date": "2026-12-03", "preferred_time": "19:00"}, now=NOW)


def test_partial_catches_time_passed_today():
    with pytest.raises(AppointmentValidationError):
        validate_partial({"preferred_date": "2026-12-02", "preferred_time": "09:30"}, now=NOW)


def test_partial_with_nothing_is_ok():
    assert validate_partial({}, now=NOW) == {}

def test_phone_spoken_words_with_double():
    result = validate_appointment(
        good(phone="nine eight seven six five double zero double zero five"),
        now=NOW,
    )
    assert result["phone"] == "9876500005"


def test_phone_spoken_words_with_triple():
    result = validate_appointment(
        good(phone="nine eight seven six five triple zero zero six"),
        now=NOW,
    )
    assert result["phone"] == "9876500006"

def test_phone_from_the_real_call_is_valid():
    result = validate_appointment(
        good(phone="Nine eight seven six five double zero double zero seven"),
        now=NOW,
    )
    assert result["phone"] == "9876500007"


def test_phone_with_eleven_digits_is_rejected():
    with pytest.raises(AppointmentValidationError):
        validate_appointment(
            good(phone="Nine eight seven six five double zero double zero seven seven"),
            now=NOW,
        )


def test_phone_with_malayalam_digit_words():
    result = validate_appointment(
        good(phone="ഒമ്പത് എട്ട് ഏഴ് ആറ് അഞ്ച് ഡബിൾ പൂജ്യം ഡബിൾ പൂജ്യം ഏഴ്"),
        now=NOW,
    )
    assert result["phone"] == "9876500007"