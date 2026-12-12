from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import Engine

from kosply.config import Settings, load_settings
from kosply.db.session import init_db, make_engine
from kosply.discovery.base import PoliteClient
from kosply.profile import AnswerBank, MasterProfile, load_answers, load_profile
from kosply.registry.loader import Company, load_companies

ROOT = Path(__file__).resolve().parent.parent
FIXTURES = Path(__file__).parent / "fixtures"


def load_fixture(name: str) -> Any:
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


@pytest.fixture
def settings() -> Settings:
    return load_settings(ROOT / "config" / "settings.yaml")


@pytest.fixture
def companies() -> list[Company]:
    return load_companies(FIXTURES / "companies_valid.yaml")


@pytest.fixture
def engine(tmp_path: Path) -> Engine:
    e = make_engine(f"sqlite:///{tmp_path / 'test.db'}")
    init_db(e)
    return e


@pytest.fixture
async def client() -> Any:
    async with PoliteClient("KosplyTest/0", min_interval=0, jitter=0) as c:
        yield c


class FakeLLM:
    """Returns queued responses; each item is a JSON-able dict/str or an Exception."""

    def __init__(self, *responses: Any) -> None:
        self.responses = list(responses)
        self.prompts: list[str] = []

    async def generate_text(self, prompt: str, *, system: str | None = None) -> str:
        self.prompts.append(prompt)
        r = self.responses.pop(0)
        if isinstance(r, Exception):
            raise r
        return str(r)

    async def generate_json(self, prompt: str, schema: Any, *, system: str | None = None) -> Any:
        self.prompts.append(prompt)
        r = self.responses.pop(0)
        if isinstance(r, Exception):
            raise r
        return schema.model_validate(r)


@pytest.fixture
def profile() -> MasterProfile:
    return load_profile(FIXTURES / "master_profile.yaml")


@pytest.fixture
def answers() -> AnswerBank:
    return load_answers(FIXTURES / "answer_bank.yaml")


def seed_application(
    engine: Engine,
    *,
    company: str = "Acme",
    title: str = "Software Engineer",
    ats: str = "greenhouse",
    status: str = "approved",
    url: str = "https://boards.greenhouse.io/acme/jobs/1",
    careers_url: str = "https://acme.com/careers",
    applied_at: datetime | None = None,
    pdf: str = "/tmp/r.pdf",
    fit: int = 80,
) -> int:
    from sqlmodel import Session, select

    from kosply.db import models as m

    with Session(engine) as s:
        c = s.exec(select(m.Company).where(m.Company.name == company)).first()
        if c is None:
            c = m.Company(
                name=company, area="whitefield", campus="x", careers_url=careers_url, ats=ats
            )
            s.add(c)
            s.commit()
        assert c.id is not None
        n = len(s.exec(select(m.Job)).all())
        j = m.Job(
            company_id=c.id, ats_job_id=str(n + 1), title=title, url=url, content_hash=f"h{n}"
        )
        s.add(j)
        s.commit()
        assert j.id is not None
        s.add(
            m.JobAnalysis(
                job_id=j.id,
                is_fresher=True,
                fit_score=fit,
                model="g",
                prompt_version="v",
                fit_explanation='{"strengths": ["has Python"], "gaps": []}',
            )
        )
        tr = m.TailoredResume(job_id=j.id, pdf_path=pdf, diff_json="{}")
        s.add(tr)
        s.commit()
        a = m.Application(
            job_id=j.id, resume_id=tr.id, status=m.ApplicationStatus(status), applied_at=applied_at
        )
        s.add(a)
        s.commit()
        assert a.id is not None
        return a.id
