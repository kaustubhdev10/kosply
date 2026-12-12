from __future__ import annotations

import pytest
from sqlalchemy import Engine
from sqlmodel import Session

from kosply.analysis.fresher_filter import apply_rules, min_experience_years
from kosply.analysis.runner import run_rule_filter
from kosply.approval.telegram_bot import collect_digest, format_digest
from kosply.config import Settings
from kosply.db import models as m
from kosply.notify.telegram import split_message


@pytest.mark.parametrize(
    ("text", "years"),
    [
        ("0-1 years of experience", 0),
        ("Minimum 3+ years of professional experience", 3),
        ("2 to 4 yrs experience in Python", 2),
        ("We have been around for 25 years.", None),
        ("Founded 10 years ago. Freshers welcome.", None),
        ("", None),
    ],
)
def test_min_experience(text: str, years: int | None) -> None:
    assert min_experience_years(text) == years


@pytest.mark.parametrize(
    ("title", "desc", "loc", "keep"),
    [
        ("Software Engineer I", "0-1 years of experience", "Bengaluru", True),
        ("SDE-1", "", "Bangalore, India", True),
        ("Machine Learning Engineer", "Freshers welcome", "Remote - India", True),
        ("Senior Software Engineer", "", "Bengaluru", False),
        ("Sr. Data Scientist", "", "Bengaluru", False),
        ("Software Engineer", "3+ years of experience", "Bengaluru", False),
        ("Software Engineer", "", "Pune", False),
        ("Internal Tools Recruiter", "", "Bengaluru", False),  # 'intern' must not match
        ("Graduate Engineer Trainee", "A training fee of Rs 20,000 applies.", "Bengaluru", False),
        ("Software Engineer", "", None, True),  # unknown location isn't a reason to drop
    ],
)
def test_apply_rules(
    settings: Settings, title: str, desc: str, loc: str | None, keep: bool
) -> None:
    r = apply_rules(title, desc, loc, settings.search)
    assert r.keep is keep, r.reasons


def test_red_flag_warns(settings: Settings) -> None:
    r = apply_rules("Trainee", "Service bond of 3 years", "Bengaluru", settings.search)
    assert r.warnings == ["red flag: long bond"]
    assert apply_rules("Trainee", "bond of 1 year", "Bengaluru", settings.search).keep


def _seed(engine: Engine) -> None:
    with Session(engine) as s:
        c = m.Company(
            name="Acme",
            area="whitefield",
            campus="ITPL",
            careers_url="https://x.io",
            ats="greenhouse",
            priority="high",
        )
        s.add(c)
        s.flush()
        assert c.id is not None
        s.add(
            m.Job(
                company_id=c.id,
                ats_job_id="1",
                title="SDE-1 <Backend>",
                url="https://x.io/1",
                location="Bengaluru",
                raw_jd="",
                content_hash="a",
            )
        )
        s.add(
            m.Job(
                company_id=c.id,
                ats_job_id="2",
                title="Staff Engineer",
                url="https://x.io/2",
                location="Bengaluru",
                raw_jd="",
                content_hash="b",
            )
        )
        s.commit()


def test_rule_filter_then_digest(engine: Engine, settings: Settings) -> None:
    _seed(engine)
    stats = run_rule_filter(engine, settings.search)
    assert (stats.kept, stats.dropped) == (1, 1)
    assert run_rule_filter(engine, settings.search).kept == 0  # idempotent

    items = collect_digest(engine)
    assert [i.title for i in items] == ["SDE-1 <Backend>"]
    text = format_digest(items)
    assert "SDE-1 &lt;Backend&gt;" in text and "Staff" not in text


def test_split_message() -> None:
    chunks = split_message("\n\n".join(["x" * 30] * 10), limit=100)
    assert all(len(c) <= 100 for c in chunks)
    assert "".join(chunks).count("x") == 300
