"""Hiding contact details in messages between buyers and sellers.

People who move the deal off the platform lose escrow, refunds and disputes, and that is also how
most marketplace fraud starts. Phone and card numbers, email addresses and messenger links are
replaced; ordinary links stay, because work is delivered through them. It is a nudge, not a wall:
someone determined will get around it, and the report button is there for the rest.
"""

import re

HIDDEN = "•••"

_URL = re.compile(r"(?:https?://|www\.)\S+", re.IGNORECASE)
_MESSENGER = re.compile(
    r"(?:https?://)?(?:www\.)?(?:t\.me|telegram\.me|telegram\.dog|wa\.me|(?:api\.|chat\.)?whatsapp\.com"
    r"|viber\.(?:me|click)|signal\.me)/\S*",
    re.IGNORECASE,
)
_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
_HANDLE = re.compile(
    r"(?P<app>\b(?:telegram|телеграмм?\w{0,2}|тг|tg|whats\s?app|ватс?ап\w{0,2}|вотс?ап\w{0,2}|instagram|инстаграмм?\w{0,2})"
    r"\W{0,3})@\w{4,}",
    re.IGNORECASE,
)
_DATE = re.compile(r"\b\d{1,2}[./-]\d{1,2}[./-](?:\d{4}|\d{2})\b|\b\d{4}-\d{1,2}-\d{1,2}\b")
# Digits with the separators people use in phone and card numbers.
_NUMBER = re.compile(r"(?<![\w.,/#№-])\+?\(?\d(?:[\s().-]{0,3}\d){8,18}(?![\w/])")


def _looks_like_a_contact(number: str) -> bool:
    digits = re.sub(r"\D", "", number)
    if len(digits) == 16:
        return True  # a bank card
    if number.startswith("+"):
        return 9 <= len(digits) <= 15
    return (digits.startswith("996") and len(digits) == 12) or (
        # 0555 123 456 in Kyrgyzstan; 8 (7xx) and 7 (7xx) in Kazakhstan and Russia
        (digits[0] == "0" and len(digits) == 10) or (digits[0] in "78" and len(digits) == 11)
    )


def _hide_numbers(text: str) -> str:
    # Dates are cut out first: "05.01.2027 12" is ten digits starting with 0.
    parts, last = [], 0
    for date in _DATE.finditer(text):
        parts += [text[last : date.start()], date.group()]
        last = date.end()
    parts.append(text[last:])
    return "".join(
        part
        if index % 2
        else _NUMBER.sub(lambda m: HIDDEN if _looks_like_a_contact(m.group()) else m.group(), part)
        for index, part in enumerate(parts)
    )


def hide_contacts(text: str) -> tuple[str, bool]:
    """The text with contact details replaced, and whether anything was."""
    result, last = [], 0
    cleaned = _MESSENGER.sub(HIDDEN, text)
    for url in _URL.finditer(cleaned):  # numbers inside a link are not phone numbers
        result += [_hide_words(cleaned[last : url.start()]), url.group()]
        last = url.end()
    result.append(_hide_words(cleaned[last:]))
    joined = "".join(result)
    return joined, joined != text


def _hide_words(text: str) -> str:
    text = _EMAIL.sub(HIDDEN, text)
    text = _HANDLE.sub(lambda m: m["app"] + HIDDEN, text)
    return _hide_numbers(text)
