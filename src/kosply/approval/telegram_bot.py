"""Approval digest. Phase 1: read-only text digest. Buttons arrive in Phase 3."""

from __future__ import annotations

import html
import json
from dataclasses import dataclass
from datetime import timedelta

from sqlalchemy import Engine
from sqlmodel import Session, col, select

from kosply.db import models as m
from kosply.db.models import utcnow

PRIORITY_ORDER = {"high": 0, "medium": 1, "low": 2}


@dataclass(frozen=True)
class DigestItem:
    company: str
    area: str
    priority: str
    title: str
    location: str | None
    url: str
    warnings: list[str]


def collect_digest(engine: Engine, since_hours: int = 24) -> list[DigestItem]:
    cutoff = utcnow() - timedelta(hours=since_hours)
    with Session(engine) as s:
        rows = s.exec(
            select(m.Job, m.Company, m.JobAnalysis)
            .join(m.Company, col(m.Company.id) == m.Job.company_id)
            .join(m.JobAnalysis, col(m.JobAnalysis.job_id) == m.Job.id)
            .where(m.Job.is_open, m.JobAnalysis.is_fresher == True)  # noqa: E712
            .where(m.Job.first_seen_at >= cutoff)
        ).all()
        items = [
            DigestItem(
                company=c.name,
                area=c.area,
                priority=c.priority,
                title=j.title,
                location=j.location,
                url=j.url,
                warnings=json.loads(a.fit_explanation or "{}").get("warnings", []),
            )
            for j, c, a in rows
        ]
    return sorted(items, key=lambda i: (PRIORITY_ORDER.get(i.priority, 9), i.company, i.title))


def format_digest(items: list[DigestItem]) -> str:
    """Telegram-HTML digest."""
    if not items:
        return "<b>Kosply digest</b>\nNo new fresher roles today."
    lines = [f"<b>Kosply digest</b>: {len(items)} new fresher role(s)"]
    for i, it in enumerate(items, 1):
        e = html.escape
        entry = (
            f"{i}. <b>{e(it.title)}</b>\n"
            f"{e(it.company)} · {e(it.area)} · {e(it.location or 'location n/a')}\n"
            f'<a href="{e(it.url, quote=True)}">Open JD</a>'
        )
        if it.warnings:
            entry += "\n⚠️ " + e("; ".join(it.warnings))
        lines.append(entry)
    return "\n\n".join(lines)


def format_digest_plain(items: list[DigestItem]) -> str:
    if not items:
        return "No new fresher roles."
    return "\n".join(
        f"{i:>3}. [{it.priority}] {it.company} — {it.title} ({it.location or 'n/a'})\n     {it.url}"
        for i, it in enumerate(items, 1)
    )
