"""Match a recruiting email to the application it is about."""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from difflib import SequenceMatcher
from urllib.parse import urlsplit

from kosply.inbox.gmail_client import MailMessage

ATS_DOMAINS = {
    "greenhouse.io",
    "greenhouse-mail.io",
    "us.greenhouse-mail.io",
    "lever.co",
    "hire.lever.co",
    "ashbyhq.com",
    "smartrecruiters.com",
    "myworkday.com",
    "myworkdayjobs.com",
    "workday.com",
    "darwinbox.in",
    "darwinbox.com",
    "keka.com",
    "zohorecruit.com",
    "zohorecruit.in",
    "successfactors.com",
    "successfactors.eu",
    "taleo.net",
    "icims.com",
    "hackerrank.com",
    "hackerearth.com",
    "codility.com",
    "mettl.com",
}
WINDOW = timedelta(days=60)
THRESHOLD = 0.5
_CORP = re.compile(
    r"\b(?:india|inc|ltd|limited|pvt|private|llc|technologies|technology|labs|software"
    r"|solutions|corp|corporation|group|global)\b\.?",
    re.I,
)


@dataclass(frozen=True)
class Candidate:
    application_id: int
    company: str
    careers_url: str
    title: str
    applied_at: datetime


def company_key(name: str) -> str:
    return " ".join(_CORP.sub(" ", name.lower()).replace("'s", "").split())


def company_domain(careers_url: str) -> str:
    host = urlsplit(careers_url).netloc.lower().split(":")[0]
    parts = host.split(".")
    return ".".join(parts[-2:]) if len(parts) >= 2 else host


def _domain_matches(domain: str, base: str) -> bool:
    return domain == base or domain.endswith("." + base)


def is_relevant_sender(domain: str, company_domains: set[str]) -> bool:
    return any(_domain_matches(domain, d) for d in ATS_DOMAINS | company_domains)


def _aware(dt: datetime) -> datetime:
    return dt if dt.tzinfo else dt.replace(tzinfo=UTC)


def score(msg: MailMessage, c: Candidate) -> float:
    received, applied = _aware(msg.received_at), _aware(c.applied_at)
    if not (applied - timedelta(hours=1) <= received <= applied + WINDOW):
        return 0.0
    text = f"{msg.from_name}\n{msg.subject}\n{msg.body[:5000]}".lower()
    s = 0.0
    key = company_key(c.company)
    if key and key in text:
        s += 0.5
    base = company_domain(c.careers_url)
    if base and _domain_matches(msg.domain, base):
        s += 0.4
    title = c.title.lower()
    if title in text:
        s += 0.4
    else:
        ratio = SequenceMatcher(None, title, msg.subject.lower()).ratio()
        s += 0.3 * ratio
    # Prefer applications sent shortly before the email.
    s += 0.1 * max(0.0, 1 - (received - applied) / WINDOW)
    return s


def match(msg: MailMessage, candidates: Sequence[Candidate]) -> Candidate | None:
    scored = sorted(((score(msg, c), c) for c in candidates), key=lambda x: -x[0])
    if not scored or scored[0][0] < THRESHOLD:
        return None
    return scored[0][1]
