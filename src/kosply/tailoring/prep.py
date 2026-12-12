"""Interview preparation pack for one application (Markdown)."""

from __future__ import annotations

import json
from pathlib import Path

from sqlalchemy import Engine
from sqlmodel import Session, col, select

from kosply.db import models as m
from kosply.llm.client import LLMClient, render_prompt
from kosply.profile import MasterProfile
from kosply.tailoring.renderer import slug

PROMPT = "prep.v1"


async def build_prep_pack(
    engine: Engine, llm: LLMClient, profile: MasterProfile, application_id: int, out_dir: Path
) -> Path:
    with Session(engine) as s:
        row = s.exec(
            select(m.Application, m.Job, m.Company, m.JobAnalysis)
            .join(m.Job, col(m.Job.id) == m.Application.job_id)
            .join(m.Company, col(m.Company.id) == m.Job.company_id)
            .outerjoin(m.JobAnalysis, col(m.JobAnalysis.job_id) == m.Job.id)
            .where(m.Application.id == application_id)
        ).first()
        if row is None:
            raise ValueError(f"application {application_id} not found")
        _, job, company, analysis = row
        jd = analysis.parsed_jd_json if analysis and analysis.parsed_jd_json else job.raw_jd[:8000]
        title, company_name = job.title, company.name
    prompt = render_prompt(
        PROMPT,
        title=title,
        company=company_name,
        jd=jd,
        profile=json.dumps(profile.for_llm(), ensure_ascii=False),
    )
    text = await llm.generate_text(prompt)
    path = out_dir / f"app{application_id}_{slug(company_name)}_{slug(title)}.md"
    return _write(path, f"# {title} at {company_name}\n\n{text.strip()}\n")


def _write(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path
