import re
from num2words import num2words

_MALAYALAM = re.compile(r"[\u0D00-\u0D7F]")
_DIGITS = "zero one two three four five six seven eight nine".split()

_EN = "zero|one|two|three|four|five|six|seven|eight|nine"
_ML = (
    "പൂജ്യം|ഒന്ന്|രണ്ട്|മൂന്ന്|നാല്|നാൽ|അഞ്ച്|ആറ്|ഏഴ്|എട്ട്|ഒമ്പത്|ഒൻപത്"
)
_DW = rf"(?<![A-Za-z\u0D00-\u0D7F])(?:{_EN}|{_ML})(?![A-Za-z\u0D00-\u0D7F])"
_PHONE_WORDS = re.compile(rf"{_DW}(?:[\s,]+{_DW}){{9}}", re.IGNORECASE)
_ONE_WORD = re.compile(_DW, re.IGNORECASE)


def _regroup_words(m):
    words = _ONE_WORD.findall(m.group(0))
    return " ".join(words[:5]) + ", " + " ".join(words[5:])


def _time(m):
    hour = num2words(int(m.group(1)))
    minute = int(m.group(2) or 0)
    spoken = f"{hour} {num2words(minute)}" if minute else hour
    return f"{spoken} {m.group(3).upper()} {m.group(4).upper()}"


def _phone(m):
    d = [_DIGITS[int(c)] for c in re.sub(r"\D", "", m.group(0))]
    return " ".join(d[:5]) + ", " + " ".join(d[5:])


async def english_numbers_to_words(text: str, type: str) -> str:
    # Spoken phone numbers are regrouped even inside Malayalam sentences.
    text = _PHONE_WORDS.sub(_regroup_words, text)

    if _MALAYALAM.search(text):
        return text

    text = re.sub(r"\b(\d{1,2})(?::(\d{2}))?\s*([AaPp])\.?\s?([Mm])\b", _time, text)
    text = re.sub(r"\b(\d+)(st|nd|rd|th)\b",
                  lambda m: num2words(int(m.group(1)), to="ordinal"), text)
    text = re.sub(r"\b\d{5}[ -]?\d{5}\b", _phone, text)
    text = re.sub(r"₹\s*(\d+)",
                  lambda m: f"{num2words(int(m.group(1)))} rupees", text)
    text = re.sub(r"\d+", lambda m: num2words(int(m.group(0))), text)
    return text