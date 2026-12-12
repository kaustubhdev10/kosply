"""Inbox watcher: classify recruiting mail, match it to applications, update status,
raise no-acknowledgement alerts, and turn job-alert emails into leads for manual review.

Job-alert emails (LinkedIn, Naukri, Indeed, Glassdoor) are only *read from the user's
own inbox*; Kosply never visits or automates those sites.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta

from sqlalchemy import Engine
from sqlmodel import Session, col, select

from kosply.db import models as m
from kosply.db.events import log_event, set_status
from kosply.db.models import ApplicationStatus as S
from kosply.db.models import utcnow
from kosply.db.session import session_scope
from kosply.inbox.classifier import Category, classify
from kosply.inbox.gmail_client import MailMessage, MailSource
from kosply.inbox.matcher import Candidate, company_domain, is_relevant_sender, match
from kosply.llm.client import LLMClient
from kosply.notify import Notifier

ALERT_SENDERS = {
    "linkedin.com": "linkedin",
    "naukri.com": "naukri",
    "naukrigulf.com": "naukri",
    "indeed.com": "indeed",
    "glassdoor.com": "glassdoor",
    "glassdoor.co.in": "glassdoor",
}
_ALERT_SUBJECT = re.compile(r"job alert|jobs? for you|new jobs?|recommended jobs?|is hiring", re.I)
_ROLE = re.compile(
    r"engineer|developer|scientist|analyst|\bintern|trainee|\bsde\b|\bml\b|\bai\b", re.I
)
_URL = re.compile(r"https?://[^\s<>\"')\]]+")

# category -> (new status, statuses it may move from)
TRANSITIONS: dict[str, tuple[S, set[S]]] = {
    "acknowledgement": (S.acknowledged, {S.applied, S.no_ack_alert}),
    "assessment_invite": (S.assessment, {S.applied, S.no_ack_alert, S.acknowledged}),
    "interview_invite": (
        S.interview,
        {S.applied, S.no_ack_alert, S.acknowledged, S.assessment},
    ),
    "rejection": (
        S.rejected,
        {S.applied, S.no_ack_alert, S.acknowledged, S.assessment, S.interview},
    ),
    "offer": (
        S.offer,
        {S.applied, S.no_ack_alert, S.acknowledged, S.assessment, S.interview},
    ),
}
ACTIVE = {S.applied, S.no_ack_alert, S.acknowledged, S.assessment, S.interview}


@dataclass
class PollStats:
    fetched: int = 0
    relevant: int = 0
    matched: int = 0
    leads: int = 0
    no_ack_alerts: int = 0
    updates: list[str] = field(default_factory=list)


def _aware(dt: datetime) -> datetime:
    return dt if dt.tzinfo else dt.replace(tzinfo=UTC)


def _since(s: Session, default_days: int = 3) -> datetime:
    last = s.exec(select(m.InboxEmail.received_at).order_by(col(m.InboxEmail.received_at).desc()))
    newest = last.first()
    ev = s.exec(
        select(m.Event)
        .where(m.Event.entity == "inbox", m.Event.type == "polled")
        .order_by(col(m.Event.id).desc())
    ).first()
    candidates = [utcnow() - timedelta(days=default_days)]
    if newest:
        candidates.append(_aware(newest) - timedelta(minutes=5))
    if ev:
        candidates.append(datetime.fromisoformat(json.loads(ev.payload_json)["at"]))
    return max(candidates) - timedelta(minutes=10)


def alert_source(msg: MailMessage) -> str | None:
    for domain, name in ALERT_SENDERS.items():
        if msg.domain == domain or msg.domain.endswith("." + domain):
            return name if _ALERT_SUBJECT.search(msg.subject) or "alert" in msg.from_addr else None
    return None


def extract_leads(msg: MailMessage) -> list[str]:
    """Lines from an alert email that look like job titles, with their link if present."""
    leads: list[str] = []
    for line in msg.body.splitlines():
        text = line.strip()
        if not text or len(text) > 160:
            continue
        if _ROLE.search(text):
            url = _URL.search(text)
            leads.append(text if url else text[:120])
    return leads[:25]


async def poll_inbox(
    engine: Engine,
    source: MailSource,
    notifier: Notifier,
    llm: LLMClient | None = None,
) -> PollStats:
    stats = PollStats()
    with Session(engine) as s:
        since = _since(s)
        seen = set(s.exec(select(m.InboxEmail.gmail_id)).all())
        companies = s.exec(select(m.Company)).all()
        rows = s.exec(
            select(m.Application, m.Job, m.Company)
            .join(m.Job, col(m.Job.id) == m.Application.job_id)
            .join(m.Company, col(m.Company.id) == m.Job.company_id)
            .where(col(m.Application.applied_at).is_not(None))
        ).all()
        candidates = [
            Candidate(a.id, c.name, c.careers_url, j.title, a.applied_at)
            for a, j, c in rows
            if a.id is not None and a.applied_at is not None and a.status in ACTIVE
        ]
    domains = {company_domain(c.careers_url) for c in companies}

    started = utcnow()
    messages = await source.list_messages(since)
    stats.fetched = len(messages)
    for msg in messages:
        if msg.gmail_id in seen:
            continue
        if src := alert_source(msg):
            leads = extract_leads(msg)
            if leads:
                with session_scope(engine) as s:
                    log_event(
                        s,
                        "lead",
                        0,
                        "alert_email",
                        source=src,
                        subject=msg.subject,
                        gmail_id=msg.gmail_id,
                        leads=leads,
                    )
                stats.leads += len(leads)
            continue
        if not is_relevant_sender(msg.domain, domains):
            continue
        stats.relevant += 1
        category: Category = await classify(msg, llm)
        hit = match(msg, candidates) if category != "other" else None
        with session_scope(engine) as s:
            s.add(
                m.InboxEmail(
                    gmail_id=msg.gmail_id,
                    from_addr=msg.from_addr,
                    subject=msg.subject[:500],
                    received_at=msg.received_at,
                    category=category,
                    application_id=hit.application_id if hit else None,
                )
            )
            if hit is None:
                continue
            stats.matched += 1
            app = s.get(m.Application, hit.application_id)
            assert app is not None
            new, allowed = TRANSITIONS[category]
            if app.status in allowed:
                set_status(s, app, new, gmail_id=msg.gmail_id)
                stats.updates.append(f"{hit.company} — {hit.title}: {new.value}")
    for line in stats.updates:
        await notifier.notify("Application update", line)
    with session_scope(engine) as s:
        log_event(s, "inbox", 0, "polled", at=started.isoformat())
    return stats


async def check_ack_timeouts(engine: Engine, hours: int, notifier: Notifier) -> int:
    """Applications with no acknowledgement after `hours` get `no_ack_alert`."""
    cutoff = utcnow() - timedelta(hours=hours)
    alerts: list[str] = []
    with session_scope(engine) as s:
        rows = s.exec(
            select(m.Application, m.Job, m.Company)
            .join(m.Job, col(m.Job.id) == m.Application.job_id)
            .join(m.Company, col(m.Company.id) == m.Job.company_id)
            .where(m.Application.status == S.applied)
        ).all()
        for app, job, company in rows:
            if app.applied_at is not None and _aware(app.applied_at) < cutoff:
                set_status(s, app, S.no_ack_alert, hours=hours)
                alerts.append(f"{company.name} — {job.title} ({job.url})")
    for a in alerts:
        await notifier.notify(f"No acknowledgement after {hours}h", a)
    return len(alerts)
