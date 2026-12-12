"""Answer standard screening questions from the answer bank. Never guesses.

`answer_question` returns None for anything it does not recognise; callers must
flag such questions for the user instead of submitting.
"""

from __future__ import annotations

import re

from kosply.profile import AnswerBank, MasterProfile

_RULES: list[tuple[re.Pattern[str], str]] = [
    (
        re.compile(r"notice\s*period|join(?:ing)?\s+(?:date|by)|when can you (?:start|join)", re.I),
        "notice_period",
    ),
    (
        re.compile(r"graduat|passing\s*out|batch|year of (?:completion|passing)", re.I),
        "graduation_year",
    ),
    (re.compile(r"relocat", re.I), "willing_to_relocate"),
    (re.compile(r"preferred\s+location|location\s+preference", re.I), "preferred_locations"),
    (re.compile(r"expected\s+(?:ctc|salary|compensation)", re.I), "expected_ctc_lpa"),
    (re.compile(r"current\s+(?:ctc|salary|compensation)", re.I), "current_ctc"),
    (
        re.compile(
            r"(?:authori[sz]ed|eligible|permit)\s+to\s+work|work\s+authori[sz]ation|visa|sponsor",
            re.I,
        ),
        "work_authorization_india",
    ),
    (
        re.compile(r"how did you (?:hear|find|learn)|source of application|referral source", re.I),
        "how_did_you_hear",
    ),
]


def _fmt(value: object) -> str | None:
    if value is None:
        return None
    if isinstance(value, bool):
        return "Yes" if value else "No"
    if isinstance(value, list):
        return ", ".join(str(v) for v in value) or None
    return str(value)


def answer_question(question: str, bank: AnswerBank, profile: MasterProfile) -> str | None:
    q = question.strip()
    contact = {
        r"^(?:full\s+)?name\b": profile.personal.name,
        r"^first\s+name": profile.personal.name.split()[0],
        r"^last\s+name": profile.personal.name.split()[-1],
        r"e-?mail": profile.personal.email,
        r"phone|mobile|contact number": profile.personal.phone,
        r"linkedin": profile.personal.links.linkedin or None,
        r"github": profile.personal.links.github or None,
        r"portfolio|website": profile.personal.links.portfolio or None,
        r"current\s+location|where are you (?:located|based)|^location$": profile.personal.location,
    }
    for pat, val in contact.items():
        if re.search(pat, q, re.I):
            return val
    if re.search(r"sponsor", q, re.I) and bank.work_authorization_india is not None:
        return "No" if bank.work_authorization_india else "Yes"  # needs sponsorship?
    for rx, key in _RULES:
        if rx.search(q):
            return _fmt(getattr(bank, key, None))
    extra = bank.model_extra or {}
    for key, val in extra.items():
        if key.replace("_", " ") in q.lower():
            return _fmt(val)
    return None
