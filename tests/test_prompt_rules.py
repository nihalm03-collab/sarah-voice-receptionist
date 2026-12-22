"""The prompt wording that keeps Sarah from repeating the phone number.

Only checks that the rules are present in the text. It cannot test what the
model does with them; that needs a live call. No network.
"""
import re

from app.agent.prompts import build_system_prompt


def prompt():
    return re.sub(r"\s+", " ", build_system_prompt())


def test_filler_is_exact_and_names_nothing():
    text = prompt()
    # once in the date section, once in the phone section
    assert text.count('Before it say exactly "ഒരു നിമിഷം"') == 2
    assert text.count("Never say what you are checking.") == 2
    assert "such as \"One moment\"" not in text


def test_final_read_back_leaves_out_the_phone():
    text = prompt()
    assert "preferred time. Do not read the phone number again" in text
    assert "preferred time..." not in text
    # Saving still requires the confirmed phone.
    assert "the phone number has been confirmed" in text


def test_check_runs_as_soon_as_the_date_is_known():
    text = prompt()
    assert "As soon as the doctor and the preferred date are known, even before the time" in text
    assert "As soon as both the preferred date and the preferred time are known" not in text
    assert "If the doctor is not known yet when the caller gives a date, ask which doctor first" in text


def test_phone_is_never_asked_before_the_check_passes():
    text = prompt()
    assert "Never ask for the phone number until check_appointment_details has passed" in text
    assert "Do not ask for the phone number until the doctor, date and time have passed the check." in text
    assert 'overrides "ask only for the next missing detail"' in text


def test_examples_check_before_asking_for_the_phone():
    text = prompt()
    # The old example asked for the phone straight after the date and time.
    assert 'You: "ശരി, മറ്റന്നാൾ മൂന്ന് മണിക്ക്. നിങ്ങളുടെ മൊബൈൽ നമ്പർ പറയാമോ?"' in text
    assert 'Check passes. You: "ശരി, മറ്റന്നാൾ' in text
    assert "ഡോക്ടർ ഫാത്തിമ റഹ്മാൻ തിങ്കളാഴ്ച ഇല്ല" in text
    assert "Do not ask for the phone number yet." in text
