from __future__ import annotations

import json
import shutil
from datetime import date
from pathlib import Path

import pytest
from sqlalchemy import Engine
from sqlmodel import Session

from kosply.analysis.jd_parser import ParsedJD
from kosply.db import models as m
from kosply.profile import AnswerBank, MasterProfile
from kosply.tailoring.answers import answer_question
from kosply.tailoring.guardrail import apply_guardrail
from kosply.tailoring.pipeline import tailor_job
from kosply.tailoring.renderer import build_diff, build_resume_data, compile_typst, resume_path
from kosply.tailoring.selector import select

from .conftest import FakeLLM

JD = ParsedJD(
    title="ML Engineer",
    must_have_skills=["Python", "PyTorch"],
    nice_to_have_skills=["Docker"],
    domains=["machine_learning"],
)
needs_typst = pytest.mark.skipif(shutil.which("typst") is None, reason="typst not installed")


def test_selector_prefers_relevant(profile: MasterProfile) -> None:
    sel = select(profile, JD, max_projects=1)
    assert [p.id for p in sel.projects] == ["proj_rag"]
    assert next(iter(sel.skills)) == "languages"
    assert sel.skills["tools"][0] == "Docker"


def test_resume_data_and_diff(profile: MasterProfile) -> None:
    sel = select(profile, JD)
    bullets = [b for e in sel.experience for b in e.bullets]
    results = apply_guardrail(bullets, {"b1": "Built a Kubernetes thing."}, ["Kubernetes"])
    data = build_resume_data(profile, sel, {r.id: r.final for r in results})
    assert data["experience"][0]["bullets"][0] == profile.experience[0].bullets[0].text
    diff = build_diff(profile, sel, results)
    assert diff["bullets"][0]["reverted"] is True
    assert resume_path(Path("d"), "Acme Inc.", "SDE 1", date(2026, 1, 2)).name == (
        "2026-01-02_acme-inc_sde-1.pdf"
    )


@needs_typst
def test_compile_pdf(profile: MasterProfile, tmp_path: Path) -> None:
    sel = select(profile, JD)
    pdf = compile_typst("resume.typ", build_resume_data(profile, sel, {}), tmp_path / "r.pdf")
    assert pdf.read_bytes()[:4] == b"%PDF"


@needs_typst
async def test_tailor_job_end_to_end(
    engine: Engine, profile: MasterProfile, tmp_path: Path
) -> None:
    with Session(engine) as s:
        c = m.Company(
            name="Acme", area="whitefield", campus="x", careers_url="https://x", ats="lever"
        )
        s.add(c)
        s.commit()
        assert c.id
        j = m.Job(company_id=c.id, ats_job_id="1", title="ML Engineer", url="u", content_hash="h")
        s.add(j)
        s.commit()
        assert j.id
        s.add(
            m.JobAnalysis(
                job_id=j.id, parsed_jd_json=JD.model_dump_json(), model="g", prompt_version="v"
            )
        )
        s.add(m.Application(job_id=j.id, status=m.ApplicationStatus.shortlisted))
        s.commit()
        job_id = j.id
    llm = FakeLLM(
        {
            "bullets": [
                {"id": "p1", "text": "Built a retrieval QA system over 2,000 PDFs with PyTorch."},
                {"id": "b1", "text": "Built a FastAPI service on AWS serving 1M users."},
            ]
        }
    )
    tr = await tailor_job(engine, llm, profile, job_id, tmp_path)
    assert tr.pdf_path.endswith(".pdf")
    violations = json.loads(tr.guardrail_violations)
    assert [v["id"] for v in violations] == ["b1"]
    diff = json.loads(Path(tr.pdf_path).with_suffix(".diff.json").read_text())
    p1 = next(b for b in diff["bullets"] if b["id"] == "p1")
    assert p1["changed"] and not p1["reverted"]
    with Session(engine) as s:
        app = s.get(m.Application, 1)
        assert app is not None and app.resume_id == tr.id


@pytest.mark.parametrize(
    ("q", "expected"),
    [
        ("What is your notice period?", "Immediate"),
        ("Year of graduation", "2025"),
        ("Are you willing to relocate?", "Yes"),
        ("Will you now or in future require visa sponsorship?", "No"),
        ("Email address", "asha@example.com"),
        ("Describe a time you failed", None),
    ],
)
def test_answers(q: str, expected: str | None, answers: AnswerBank, profile: MasterProfile) -> None:
    assert answer_question(q, answers, profile) == expected
