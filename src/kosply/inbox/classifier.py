"""Classify recruiting email. Rules first; optional LLM for what the rules leave as `other`."""

from __future__ import annotations

import re
from typing import Literal

from loguru import logger
from pydantic import BaseModel

from kosply.inbox.gmail_client import MailMessage
from kosply.llm.client import LLMClient, LLMError, render_prompt

Category = Literal[
    "acknowledgement", "assessment_invite", "interview_invite", "rejection", "offer", "other"
]
PROMPT = "classifier.v1"

# Order matters: the first match wins (rejections often also say "thank you for applying").
_RULES: list[tuple[Category, re.Pattern[str]]] = [
    (
        "rejection",
        re.compile(
            r"unfortunately|not (?:be )?(?:moving|proceeding) forward"
            r"|decided to (?:move|proceed|pursue)"
            r"|other candidates|not selected|position has been filled|regret to inform",
            re.I,
        ),
    ),
    ("offer", re.compile(r"offer letter|pleased to (?:extend|offer)|job offer", re.I)),
    (
        "interview_invite",
        re.compile(
            r"interview|schedule (?:a|your) (?:call|chat|conversation)|speak with you|calendly",
            re.I,
        ),
    ),
    (
        "assessment_invite",
        re.compile(
            r"assessment|coding (?:test|challenge|round)|hackerrank|hackerearth|codility"
            r"|mettl|codesignal|online test|take-home",
            re.I,
        ),
    ),
    (
        "acknowledgement",
        re.compile(
            r"thank you for (?:your )?(?:applying|application|interest)|application (?:has been )?"
            r"(?:received|submitted)|we(?:'ve| have) received your application|thanks for applying",
            re.I,
        ),
    ),
]


class _Out(BaseModel):
    category: Category


def classify_rules(msg: MailMessage) -> Category:
    text = f"{msg.subject}\n{msg.body[:4000]}"
    for category, pattern in _RULES:
        if pattern.search(text):
            return category
    return "other"


async def classify(msg: MailMessage, llm: LLMClient | None = None) -> Category:
    category = classify_rules(msg)
    if category != "other" or llm is None:
        return category
    prompt = render_prompt(PROMPT, subject=msg.subject, body=msg.body[:4000])
    try:
        return (await llm.generate_json(prompt, _Out)).category
    except LLMError as e:
        logger.warning("classifier LLM failed: {}", e)
        return "other"
