from __future__ import annotations

import json
from typing import Any

from sqlalchemy import Engine
from sqlmodel import Session, select

from kosply.analysis.fresher_filter import apply_parsed_rules
from kosply.analysis.jd_parser import ParsedJD, parse_jd
from kosply.analysis.runner import run_llm_analysis, run_rule_filter
from kosply.analysis.scorer import score_fit
from kosply.config import Settings
from kosply.db import models as m
from kosply.llm.client import LLMError
from kosply.profile import MasterProfile

from .conftest import FakeLLM

JD: dict[str, Any] = {
    "title": "SDE-1",
    "seniority": "fresher",
    "experience_min_years": 0,
    "must_have_skills": ["Python", "SQL", "Kubernetes"],
    "nice_to_have_skills": ["PyTorch"],
    "domains": ["software_development"],
    "eligible_batches": [2025, 2026],
    "location": "Bengaluru",
    "work_mode": "hybrid",
}


async def test_parse_jd_retries_once_then_gives_up() -> None:
    llm = FakeLLM(LLMError("bad"), JD)
    parsed = await parse_jd(llm, "SDE-1", "We need Python", "Bengaluru")
    assert parsed is not None and parsed.must_have_skills[0] == "Python"
    assert "We need Python" in llm.prompts[0] and "{description}" not in llm.prompts[0]
    assert await parse_jd(FakeLLM(LLMError("x"), LLMError("y")), "t", "d", None) is None


def test_parsed_rules(settings: Settings) -> None:
    ok = ParsedJD.model_validate(JD)
    assert apply_parsed_rules(ok, settings.search, 2025).keep
    r = apply_parsed_rules(ok, settings.search, 2024)
    assert not r.keep and "batches" in r.reasons[0]
    senior = ok.model_copy(update={"experience_min_years": 3, "red_flags": ["training fee"]})
    r = apply_parsed_rules(senior, settings.search, 2025)
    assert len(r.reasons) == 2 and r.warnings == ["red flag: training fee"]


def test_score(settings: Settings, profile: MasterProfile) -> None:
    fit = score_fit(ParsedJD.model_validate(JD), profile, settings.search)
    assert fit.components["must_have"] == 30.0  # 2 of 3
    assert fit.components["nice_to_have"] == 15.0
    assert fit.components["eligibility"] == 10.0
    assert "missing Kubernetes" in fit.gaps
    assert 70 <= fit.score <= 100


def _seed_job(engine: Engine, title: str = "Software Engineer") -> int:
    with Session(engine) as s:
        c = m.Company(
            name="Acme", area="whitefield", campus="ITPL", careers_url="https://x", ats="lever"
        )
        s.add(c)
        s.commit()
        assert c.id is not None
        j = m.Job(
            company_id=c.id,
            ats_job_id="1",
            title=title,
            url="https://x/1",
            location="Bengaluru",
            raw_jd="Python, SQL. Freshers welcome.",
            content_hash="h",
        )
        s.add(j)
        s.commit()
        assert j.id is not None
        return j.id


async def test_llm_analysis_shortlists(
    engine: Engine, settings: Settings, profile: MasterProfile
) -> None:
    job_id = _seed_job(engine)
    assert run_rule_filter(engine, settings.search).kept == 1
    stats = await run_llm_analysis(engine, FakeLLM(JD), "gemini-test", profile, settings)
    assert (stats.parsed, stats.shortlisted) == (1, 1)
    with Session(engine) as s:
        a = s.get(m.JobAnalysis, job_id)
        assert a is not None and a.fit_score and a.model == "gemini-test"
        assert json.loads(a.fit_explanation or "")["gaps"] == ["missing Kubernetes"]
        app = s.exec(select(m.Application)).one()
        assert app.status == m.ApplicationStatus.shortlisted
    # Already parsed: nothing to do the second time.
    assert (await run_llm_analysis(engine, FakeLLM(), "g", profile, settings)).parsed == 0


async def test_llm_analysis_flags_manual_review(
    engine: Engine, settings: Settings, profile: MasterProfile
) -> None:
    job_id = _seed_job(engine)
    run_rule_filter(engine, settings.search)
    llm = FakeLLM(LLMError("a"), LLMError("b"))
    assert (await run_llm_analysis(engine, llm, "g", profile, settings)).needs_review == 1
    with Session(engine) as s:
        a = s.get(m.JobAnalysis, job_id)
        assert a is not None and json.loads(a.fit_explanation or "")["needs_review"]
