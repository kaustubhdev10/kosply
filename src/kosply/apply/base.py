"""Applier interface, non-negotiable limits, and the approved-queue runner.

Limits that cannot be disabled:
- KOSPLY_DRY_RUN stops before the final submit;
- `daily_cap` submissions per day;
- `cooldown_days_same_company` between applications to one company;
- no duplicate application for the same job;
- CAPTCHAs, logins and unknown questions are handed to the user, never solved or guessed.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from enum import StrEnum
from pathlib import Path
from typing import Protocol

from loguru import logger
from sqlalchemy import Engine
from sqlmodel import Session, col, func, select

from kosply.config import ApplySettings
from kosply.db import models as m
from kosply.db.events import log_event, set_status
from kosply.db.models import utcnow
from kosply.db.session import session_scope

ASSISTED_ATS = {"workday", "generic_html", "ashby", "smartrecruiters"}


class Outcome(StrEnum):
    submitted = "submitted"
    dry_run = "dry_run"
    needs_user = "needs_user"  # captcha, login or unanswered question: hand over
    failed = "failed"


@dataclass(frozen=True)
class ApplyRequest:
    application_id: int
    company: str
    title: str
    ats: str
    job_url: str
    resume_pdf: Path
    screenshot_dir: Path


@dataclass
class ApplyResult:
    outcome: Outcome
    screenshot: str | None = None
    answers: dict[str, str] = field(default_factory=dict)
    unanswered: list[str] = field(default_factory=list)
    note: str = ""


class Applier(Protocol):
    async def apply(self, req: ApplyRequest, *, dry_run: bool) -> ApplyResult: ...


def _aware(dt: datetime) -> datetime:
    return dt if dt.tzinfo else dt.replace(tzinfo=UTC)


def applied_today(s: Session, now: datetime | None = None) -> int:
    now = now or utcnow()
    start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    n = s.exec(
        select(func.count())
        .select_from(m.Application)
        .where(col(m.Application.applied_at).is_not(None), col(m.Application.applied_at) >= start)
    ).one()
    return int(n)


def block_reason(s: Session, app: m.Application, settings: ApplySettings) -> str | None:
    """Why this application must not be submitted now, or None."""
    job = s.get(m.Job, app.job_id)
    if job is None:
        return "job missing"
    if not job.is_open:
        return "job is closed"
    dup = s.exec(
        select(m.Application).where(
            m.Application.job_id == app.job_id,
            m.Application.id != app.id,
            col(m.Application.applied_at).is_not(None),
        )
    ).first()
    if dup is not None:
        return "already applied to this job"
    if applied_today(s) >= settings.daily_cap:
        return f"daily cap of {settings.daily_cap} reached"
    since = utcnow() - timedelta(days=settings.cooldown_days_same_company)
    recent = s.exec(
        select(m.Application.applied_at)
        .join(m.Job, col(m.Job.id) == m.Application.job_id)
        .where(m.Job.company_id == job.company_id, m.Application.id != app.id)
        .where(col(m.Application.applied_at).is_not(None))
    ).all()
    if any(a is not None and _aware(a) >= since for a in recent):
        return f"applied to this company in the last {settings.cooldown_days_same_company} days"
    return None


@dataclass
class QueueStats:
    submitted: int = 0
    dry_run: int = 0
    needs_user: int = 0
    failed: int = 0
    blocked: dict[int, str] = field(default_factory=dict)
    results: dict[int, ApplyResult] = field(default_factory=dict)


async def process_approved(
    engine: Engine,
    appliers: Mapping[str, Applier],
    assisted: Applier | None,
    settings: ApplySettings,
    *,
    dry_run: bool,
    screenshot_dir: Path,
) -> QueueStats:
    """Apply to every approved application, auto where allowed, assisted otherwise."""
    stats = QueueStats()
    with Session(engine) as s:
        ids = [
            a.id
            for a in s.exec(
                select(m.Application).where(m.Application.status == m.ApplicationStatus.approved)
            ).all()
            if a.id is not None
        ]

    for app_id in ids:
        with session_scope(engine) as s:
            app = s.get(m.Application, app_id)
            assert app is not None
            reason = block_reason(s, app, settings)
            if reason is None and app.resume_id is None:
                reason = "no tailored resume; run `kosply tailor` first"
            if reason:
                stats.blocked[app_id] = reason
                log_event(s, "application", app_id, "apply_blocked", reason=reason)
                continue
            job = s.get(m.Job, app.job_id)
            assert job is not None
            company = s.get(m.Company, job.company_id)
            resume = s.get(m.TailoredResume, app.resume_id)
            assert company is not None and resume is not None
            req = ApplyRequest(
                application_id=app_id,
                company=company.name,
                title=job.title,
                ats=company.ats,
                job_url=job.url,
                resume_pdf=Path(resume.pdf_path),
                screenshot_dir=screenshot_dir,
            )

        auto = req.ats in settings.auto_apply_ats and req.ats in appliers
        applier = appliers[req.ats] if auto else assisted
        if applier is None:
            stats.blocked[app_id] = f"no applier for {req.ats}"
            continue
        try:
            result = await applier.apply(req, dry_run=dry_run)
        except Exception as e:  # browser crashes etc. must not stop the queue
            logger.exception("apply failed for {}", app_id)
            result = ApplyResult(Outcome.failed, note=str(e))
        if result.outcome == Outcome.needs_user and auto and assisted is not None:
            logger.info("handing {} to assisted mode: {}", app_id, result.note)
            result = await assisted.apply(req, dry_run=dry_run)
        _record(engine, app_id, "auto" if auto else "assisted", result)
        stats.results[app_id] = result
        setattr(stats, result.outcome.value, getattr(stats, result.outcome.value) + 1)
    return stats


def _record(engine: Engine, app_id: int, mode: str, result: ApplyResult) -> None:
    with session_scope(engine) as s:
        app = s.get(m.Application, app_id)
        assert app is not None
        app.mode = mode
        app.form_answers_json = json.dumps(
            {"answers": result.answers, "unanswered": result.unanswered}
        )
        if result.screenshot:
            app.confirmation_screenshot = result.screenshot
        if result.outcome == Outcome.submitted:
            app.applied_at = utcnow()
            set_status(s, app, m.ApplicationStatus.applied, mode=mode)
        elif result.outcome == Outcome.failed:
            set_status(s, app, m.ApplicationStatus.failed, note=result.note)
        else:
            s.add(app)
            log_event(s, "application", app_id, result.outcome.value, note=result.note)
