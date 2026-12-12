"""Analysis pipeline: rule filter on new jobs, then LLM parse + re-filter + fit score."""

from __future__ import annotations

import json
from dataclasses import dataclass

from sqlalchemy import Engine
from sqlmodel import col, select

from kosply.analysis.fresher_filter import RULES_VERSION, apply_parsed_rules, apply_rules
from kosply.analysis.jd_parser import PROMPT, parse_jd
from kosply.analysis.scorer import score_fit
from kosply.config import SearchSettings, Settings
from kosply.db import models as m
from kosply.db.models import utcnow
from kosply.db.session import session_scope
from kosply.llm.client import LLMClient
from kosply.profile import MasterProfile


@dataclass
class AnalyzeStats:
    kept: int = 0
    dropped: int = 0


def run_rule_filter(engine: Engine, search: SearchSettings) -> AnalyzeStats:
    stats = AnalyzeStats()
    with session_scope(engine) as s:
        analyzed = select(m.JobAnalysis.job_id)
        jobs = s.exec(select(m.Job).where(m.Job.is_open, col(m.Job.id).not_in(analyzed))).all()
        for job in jobs:
            assert job.id is not None
            r = apply_rules(job.title, job.raw_jd, job.location, search)
            s.add(
                m.JobAnalysis(
                    job_id=job.id,
                    is_fresher=r.keep,
                    fit_explanation=json.dumps({"reasons": r.reasons, "warnings": r.warnings}),
                    model="rules",
                    prompt_version=RULES_VERSION,
                )
            )
            if r.keep:
                stats.kept += 1
            else:
                stats.dropped += 1
    return stats


@dataclass
class LLMStats:
    parsed: int = 0
    dropped: int = 0
    shortlisted: int = 0
    needs_review: int = 0


async def run_llm_analysis(
    engine: Engine,
    llm: LLMClient,
    model_name: str,
    profile: MasterProfile,
    settings: Settings,
    limit: int | None = None,
) -> LLMStats:
    """Parse, re-filter and score jobs that passed the rule filter but have no parse yet."""
    stats = LLMStats()
    with session_scope(engine) as s:
        q = (
            select(m.Job, m.JobAnalysis)
            .join(m.JobAnalysis, col(m.JobAnalysis.job_id) == m.Job.id)
            .where(m.Job.is_open, m.JobAnalysis.is_fresher == True)  # noqa: E712
            .where(col(m.JobAnalysis.parsed_jd_json).is_(None))
            .where(m.JobAnalysis.model == "rules")
            .order_by(col(m.Job.first_seen_at).desc())
        )
        if limit:
            q = q.limit(limit)
        todo = [(j.id, j.title, j.raw_jd, j.location) for j, _ in s.exec(q).all()]

    for job_id, title, jd, location in todo:
        assert job_id is not None
        parsed = await parse_jd(llm, title, jd, location)
        with session_scope(engine) as s:
            a = s.get(m.JobAnalysis, job_id)
            assert a is not None
            old = json.loads(a.fit_explanation or "{}")
            a.model, a.prompt_version = model_name, PROMPT
            a.analyzed_at = utcnow()
            if parsed is None:
                old["needs_review"] = True
                a.fit_explanation = json.dumps(old)
                s.add(a)
                stats.needs_review += 1
                continue
            stats.parsed += 1
            a.parsed_jd_json = parsed.model_dump_json()
            r = apply_parsed_rules(parsed, settings.search, profile.graduation_year())
            fit = score_fit(parsed, profile, settings.search)
            a.is_fresher = r.keep
            a.fit_score = fit.score
            a.fit_explanation = json.dumps(
                {
                    "reasons": old.get("reasons", []) + r.reasons,
                    "warnings": old.get("warnings", []) + r.warnings,
                    "strengths": fit.strengths,
                    "gaps": fit.gaps,
                    "components": fit.components,
                }
            )
            s.add(a)
            if not r.keep:
                stats.dropped += 1
            elif fit.score >= settings.scoring.min_fit_score:
                exists = s.exec(select(m.Application).where(m.Application.job_id == job_id)).first()
                if exists is None:
                    s.add(m.Application(job_id=job_id, status=m.ApplicationStatus.shortlisted))
                    stats.shortlisted += 1
    return stats
