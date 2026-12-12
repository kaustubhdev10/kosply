"""Approval digest (text) and the Telegram Approve/Skip flow."""

from __future__ import annotations

import html
import json
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from sqlalchemy import Engine
from sqlmodel import Session, col, select

from kosply.db import models as m
from kosply.db.events import log_event, set_status
from kosply.db.models import utcnow
from kosply.db.session import session_scope
from kosply.notify.telegram import TelegramAPI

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


# ------------------------------------------------------------------ approval flow

APPROVAL_TTL_HOURS = 48


@dataclass(frozen=True)
class ApprovalCard:
    application_id: int
    text: str
    url: str
    pdf_path: str | None


def collect_approval_cards(engine: Engine) -> list[ApprovalCard]:
    """Shortlisted applications that have not been sent for approval yet."""
    with Session(engine) as s:
        sent = select(m.Event.entity_id).where(
            m.Event.entity == "application", m.Event.type == "approval_requested"
        )
        rows = s.exec(
            select(m.Application, m.Job, m.Company, m.JobAnalysis)
            .join(m.Job, col(m.Job.id) == m.Application.job_id)
            .join(m.Company, col(m.Company.id) == m.Job.company_id)
            .join(m.JobAnalysis, col(m.JobAnalysis.job_id) == m.Job.id)
            .where(m.Application.status == m.ApplicationStatus.shortlisted)
            .where(col(m.Application.id).not_in(sent))
            .order_by(col(m.JobAnalysis.fit_score).desc())
        ).all()
        cards = []
        for app, job, company, a in rows:
            assert app.id is not None
            info = json.loads(a.fit_explanation or "{}")
            pdf = None
            if app.resume_id is not None:
                tr = s.get(m.TailoredResume, app.resume_id)
                pdf = tr.pdf_path if tr and Path(tr.pdf_path).exists() else None
            e = html.escape
            lines = [
                f"<b>{e(job.title)}</b> · {e(company.name)}",
                f"{e(company.area)} · {e(job.location or 'location n/a')} · "
                f"fit <b>{a.fit_score if a.fit_score is not None else '?'}</b>",
            ]
            if info.get("strengths"):
                lines.append("✅ " + e("; ".join(info["strengths"])))
            if info.get("gaps"):
                lines.append("Gaps: " + e("; ".join(info["gaps"])))
            if info.get("warnings"):
                lines.append("⚠️ " + e("; ".join(info["warnings"])))
            if pdf is None:
                lines.append("<i>No tailored resume yet.</i>")
            cards.append(ApprovalCard(app.id, "\n".join(lines), job.url, pdf))
    return cards


def approval_keyboard(app_id: int, url: str) -> dict[str, Any]:
    return {
        "inline_keyboard": [
            [
                {"text": "✅ Approve", "callback_data": f"approve:{app_id}"},
                {"text": "⏭ Skip", "callback_data": f"skip:{app_id}"},
            ],
            [{"text": "Open JD", "url": url}],
        ]
    }


async def send_approval_requests(engine: Engine, api: TelegramAPI, chat_id: str) -> int:
    cards = collect_approval_cards(engine)
    for card in cards:
        if card.pdf_path:
            await api.send_document(chat_id, Path(card.pdf_path))
        await api.send_text(chat_id, card.text, approval_keyboard(card.application_id, card.url))
        with session_scope(engine) as s:
            log_event(s, "application", card.application_id, "approval_requested")
    return len(cards)


def _offset(s: Session) -> int | None:
    ev = s.exec(
        select(m.Event)
        .where(m.Event.entity == "telegram", m.Event.type == "offset")
        .order_by(col(m.Event.id).desc())
    ).first()
    return int(json.loads(ev.payload_json)["offset"]) if ev else None


def apply_decision(engine: Engine, action: str, app_id: int) -> str:
    """Record an Approve/Skip tap. Returns a short reply for the user."""
    with session_scope(engine) as s:
        app = s.get(m.Application, app_id)
        if app is None:
            return "Unknown application."
        if app.status != m.ApplicationStatus.shortlisted:
            return f"Already {app.status.value}."
        new = m.ApplicationStatus.approved if action == "approve" else m.ApplicationStatus.skipped
        set_status(s, app, new, via="telegram")
        return f"Marked {new.value}."


async def process_updates(engine: Engine, api: TelegramAPI, chat_id: str) -> int:
    """Handle button taps. Only taps from `chat_id` are accepted."""
    with Session(engine) as s:
        offset = _offset(s)
    updates = await api.get_updates(offset)
    handled = 0
    for u in updates:
        cq = u.get("callback_query")
        if cq:
            reply = "Not allowed."
            from_chat = str((cq.get("message") or {}).get("chat", {}).get("id", ""))
            action, _, raw_id = str(cq.get("data", "")).partition(":")
            if from_chat == str(chat_id) and action in {"approve", "skip"} and raw_id.isdigit():
                reply = apply_decision(engine, action, int(raw_id))
                handled += 1
            await api.call("answerCallbackQuery", callback_query_id=cq["id"], text=reply)
    if updates:
        with session_scope(engine) as s:
            last = max(int(u["update_id"]) for u in updates)
            log_event(s, "telegram", 0, "offset", offset=last + 1)
    return handled


def expire_stale(engine: Engine, hours: int = APPROVAL_TTL_HOURS) -> int:
    cutoff = utcnow() - timedelta(hours=hours)
    expired = 0
    with session_scope(engine) as s:
        requested = s.exec(
            select(m.Event).where(
                m.Event.entity == "application", m.Event.type == "approval_requested"
            )
        ).all()
        for ev in requested:
            if _aware(ev.created_at) >= cutoff:
                continue
            app = s.get(m.Application, ev.entity_id)
            if app is not None and app.status == m.ApplicationStatus.shortlisted:
                set_status(s, app, m.ApplicationStatus.skipped, reason="expired")
                expired += 1
    return expired


def _aware(dt: datetime) -> datetime:
    return dt if dt.tzinfo else dt.replace(tzinfo=UTC)
