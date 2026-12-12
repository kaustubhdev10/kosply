"""selector -> rewriter (LLM) -> guardrail -> Typst renderer, for one job."""

from __future__ import annotations

import json
from pathlib import Path

from loguru import logger
from sqlalchemy import Engine
from sqlmodel import select

from kosply.analysis.jd_parser import ParsedJD
from kosply.db import models as m
from kosply.db.session import session_scope
from kosply.llm.client import LLMClient
from kosply.profile import MasterProfile
from kosply.tailoring.guardrail import apply_guardrail
from kosply.tailoring.renderer import (
    build_diff,
    build_resume_data,
    compile_typst,
    resume_path,
)
from kosply.tailoring.rewriter import rewrite_bullets
from kosply.tailoring.selector import select as select_content


class TailorError(RuntimeError):
    pass


async def tailor_job(
    engine: Engine,
    llm: LLMClient | None,
    profile: MasterProfile,
    job_id: int,
    out_dir: Path,
) -> m.TailoredResume:
    """Build and store a tailored resume. With llm=None, bullets keep their original text."""
    with session_scope(engine) as s:
        row = s.exec(
            select(m.Job, m.Company, m.JobAnalysis)
            .join(m.Company)
            .join(m.JobAnalysis)
            .where(m.Job.id == job_id)
        ).first()
        if row is None:
            raise TailorError(f"job {job_id} not found or not analysed")
        job, company, analysis = row
        if not analysis.parsed_jd_json:
            raise TailorError(f"job {job_id} has no parsed JD; run `kosply analyze` first")
        jd = ParsedJD.model_validate_json(analysis.parsed_jd_json)
        company_name, title = company.name, job.title

    selection = select_content(profile, jd)
    chosen = [b for e in selection.experience for b in e.bullets] + [
        b for p in selection.projects for b in p.bullets
    ]
    rewrites = await rewrite_bullets(llm, jd, chosen) if llm else {}
    vocab = jd.must_have_skills + jd.nice_to_have_skills + profile.all_skills()
    results = apply_guardrail(chosen, rewrites, vocab)
    violations = [{"id": r.id, "violations": r.violations} for r in results if r.reverted]
    for v in violations:
        logger.warning("guardrail reverted bullet {}: {}", v["id"], v["violations"])

    data = build_resume_data(profile, selection, {r.id: r.final for r in results})
    pdf = compile_typst("resume.typ", data, resume_path(out_dir, company_name, title))
    diff = build_diff(profile, selection, results)
    pdf.with_suffix(".diff.json").write_text(json.dumps(diff, indent=2), encoding="utf-8")

    with session_scope(engine) as s:
        tr = m.TailoredResume(
            job_id=job_id,
            pdf_path=str(pdf),
            diff_json=json.dumps(diff),
            guardrail_violations=json.dumps(violations),
        )
        s.add(tr)
        s.flush()
        app = s.exec(select(m.Application).where(m.Application.job_id == job_id)).first()
        if app is not None and app.status in {
            m.ApplicationStatus.discovered,
            m.ApplicationStatus.shortlisted,
            m.ApplicationStatus.approved,
        }:
            app.resume_id = tr.id
            s.add(app)
        s.refresh(tr)
        s.expunge(tr)
    return tr
