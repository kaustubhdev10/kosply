from __future__ import annotations

from datetime import timedelta
from pathlib import Path

import pytest
from sqlalchemy import Engine
from sqlmodel import Session

from kosply.apply.base import ApplyRequest, ApplyResult, Outcome, block_reason, process_approved
from kosply.apply.browser import FormApplier
from kosply.apply.greenhouse_apply import GREENHOUSE
from kosply.apply.lever_apply import _form_url as lever_url
from kosply.config import ApplySettings
from kosply.db import models as m
from kosply.db.models import utcnow
from kosply.profile import AnswerBank, MasterProfile

from .conftest import seed_application

SETTINGS = ApplySettings(daily_cap=2, auto_apply_ats=["greenhouse"], cooldown_days_same_company=30)


class FakeApplier:
    def __init__(self, outcome: Outcome) -> None:
        self.outcome = outcome
        self.calls: list[tuple[int, bool]] = []

    async def apply(self, req: ApplyRequest, *, dry_run: bool) -> ApplyResult:
        self.calls.append((req.application_id, dry_run))
        return ApplyResult(self.outcome, note="fake")


def test_limits(engine: Engine) -> None:
    now = utcnow()
    seed_application(engine, company="A", status="applied", applied_at=now)
    seed_application(engine, company="B", status="applied", applied_at=now)
    app_c = seed_application(engine, company="C")
    app_a = seed_application(engine, company="A", title="Other")
    with Session(engine) as s:
        a = s.get(m.Application, app_c)
        assert a is not None
        assert "daily cap" in (block_reason(s, a, SETTINGS) or "")
        roomy = SETTINGS.model_copy(update={"daily_cap": 10})
        assert block_reason(s, a, roomy) is None
        b = s.get(m.Application, app_a)
        assert b is not None
        assert "last 30 days" in (block_reason(s, b, roomy) or "")


async def test_queue_routes_and_records(engine: Engine, tmp_path: Path) -> None:
    gh = seed_application(engine, company="G", ats="greenhouse")
    wd = seed_application(engine, company="W", ats="workday")
    auto = FakeApplier(Outcome.submitted)
    assisted = FakeApplier(Outcome.dry_run)
    stats = await process_approved(
        engine,
        {"greenhouse": auto},
        assisted,
        SETTINGS,
        dry_run=False,
        screenshot_dir=tmp_path,
    )
    assert auto.calls == [(gh, False)] and assisted.calls == [(wd, False)]
    assert (stats.submitted, stats.dry_run) == (1, 1)
    with Session(engine) as s:
        a, b = s.get(m.Application, gh), s.get(m.Application, wd)
        assert a and a.status == m.ApplicationStatus.applied and a.applied_at and a.mode == "auto"
        assert b and b.status == m.ApplicationStatus.approved and b.applied_at is None


async def test_needs_user_hands_over_and_dry_run_never_applies(
    engine: Engine, tmp_path: Path
) -> None:
    app_id = seed_application(engine)
    auto = FakeApplier(Outcome.needs_user)
    assisted = FakeApplier(Outcome.dry_run)
    await process_approved(
        engine, {"greenhouse": auto}, assisted, SETTINGS, dry_run=True, screenshot_dir=tmp_path
    )
    assert auto.calls == [(app_id, True)] and assisted.calls == [(app_id, True)]
    with Session(engine) as s:
        a = s.get(m.Application, app_id)
        assert a and a.status == m.ApplicationStatus.approved and a.applied_at is None


async def test_closed_job_blocked(engine: Engine, tmp_path: Path) -> None:
    app_id = seed_application(engine)
    with Session(engine) as s:
        a = s.get(m.Application, app_id)
        assert a
        j = s.get(m.Job, a.job_id)
        assert j
        j.is_open = False
        s.add(j)
        s.commit()
    auto = FakeApplier(Outcome.submitted)
    stats = await process_approved(
        engine, {"greenhouse": auto}, None, SETTINGS, dry_run=False, screenshot_dir=tmp_path
    )
    assert stats.blocked == {app_id: "job is closed"} and auto.calls == []


def test_lever_url() -> None:
    assert lever_url("https://jobs.lever.co/x/abc") == "https://jobs.lever.co/x/abc/apply"
    assert lever_url("https://jobs.lever.co/x/abc/apply") == "https://jobs.lever.co/x/abc/apply"


FORM = """<!DOCTYPE html><html><body><form onsubmit="event.preventDefault();
document.body.innerHTML='<h1>Thank you for applying</h1>'">
<div class="field"><label>First Name *</label><input id="first_name" required></div>
<div class="field"><label>Last Name *</label><input id="last_name" required></div>
<div class="field"><label>Email *</label><input id="email" required></div>
<div class="field"><label>Phone</label><input id="phone"></div>
<div class="field"><label>Resume *</label><input type="file" id="resume"></div>
<div class="field"><label>What is your notice period? *</label><input id="q1" required></div>
{extra}
<button type="submit" id="submit_app">Submit</button></form></body></html>"""


def _req(tmp_path: Path, html: str) -> ApplyRequest:
    page = tmp_path / "job.html"
    page.write_text(html, encoding="utf-8")
    pdf = tmp_path / "r.pdf"
    pdf.write_bytes(b"%PDF-1.4")
    return ApplyRequest(1, "Acme", "SDE", "greenhouse", page.as_uri(), pdf, tmp_path / "shots")


@pytest.mark.browser
async def test_form_applier_submits_and_dry_runs(
    tmp_path: Path, profile: MasterProfile, answers: AnswerBank
) -> None:
    applier = FormApplier(GREENHOUSE, profile, answers)
    req = _req(tmp_path, FORM.format(extra=""))
    dry = await applier.apply(req, dry_run=True)
    assert dry.outcome == Outcome.dry_run
    assert dry.answers["What is your notice period? *"] == "Immediate"
    real = await applier.apply(req, dry_run=False)
    assert real.outcome == Outcome.submitted and real.screenshot
    assert Path(real.screenshot).exists()


@pytest.mark.browser
async def test_form_applier_hands_over(
    tmp_path: Path, profile: MasterProfile, answers: AnswerBank
) -> None:
    applier = FormApplier(GREENHOUSE, profile, answers)
    unknown = '<div class="field"><label>Why us? *</label><textarea required></textarea></div>'
    r = await applier.apply(_req(tmp_path, FORM.format(extra=unknown)), dry_run=False)
    assert r.outcome == Outcome.needs_user and r.unanswered == ["Why us? *"]
    captcha = '<div class="g-recaptcha"></div>'
    r = await applier.apply(_req(tmp_path, FORM.format(extra=captcha)), dry_run=False)
    assert r.outcome == Outcome.needs_user and r.note == "captcha present"


def test_cooldown_ignores_old(engine: Engine) -> None:
    seed_application(
        engine, company="A", status="applied", applied_at=utcnow() - timedelta(days=40)
    )
    app_id = seed_application(engine, company="A", title="New")
    with Session(engine) as s:
        a = s.get(m.Application, app_id)
        assert a and block_reason(s, a, SETTINGS) is None
