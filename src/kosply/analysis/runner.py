"""Apply the rule-based fresher filter to jobs that have no analysis yet."""

from __future__ import annotations

import json
from dataclasses import dataclass

from sqlalchemy import Engine
from sqlmodel import col, select

from kosply.analysis.fresher_filter import RULES_VERSION, apply_rules
from kosply.config import SearchSettings
from kosply.db import models as m
from kosply.db.session import session_scope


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
