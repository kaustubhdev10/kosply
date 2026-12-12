"""SQLModel tables. See README → Data Model."""

from __future__ import annotations

from datetime import UTC, datetime
from enum import StrEnum

from sqlalchemy import UniqueConstraint
from sqlmodel import Field, SQLModel


def utcnow() -> datetime:
    return datetime.now(UTC)


class ApplicationStatus(StrEnum):
    discovered = "discovered"
    shortlisted = "shortlisted"
    approved = "approved"
    applied = "applied"
    acknowledged = "acknowledged"
    assessment = "assessment"
    interview = "interview"
    offer = "offer"
    skipped = "skipped"
    failed = "failed"
    no_ack_alert = "no_ack_alert"
    rejected = "rejected"


class Company(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    name: str = Field(index=True, unique=True)
    area: str
    campus: str
    careers_url: str
    ats: str
    ats_token: str | None = None  # JSON for structured tokens (workday)
    priority: str = "medium"


class Job(SQLModel, table=True):
    __table_args__ = (UniqueConstraint("company_id", "ats_job_id"),)

    id: int | None = Field(default=None, primary_key=True)
    company_id: int = Field(foreign_key="company.id", index=True)
    ats_job_id: str
    title: str
    url: str
    location: str | None = None
    raw_jd: str = ""
    content_hash: str = Field(index=True)
    first_seen_at: datetime = Field(default_factory=utcnow)
    last_seen_at: datetime = Field(default_factory=utcnow)
    is_open: bool = True


class JobAnalysis(SQLModel, table=True):
    job_id: int = Field(foreign_key="job.id", primary_key=True)
    parsed_jd_json: str | None = None
    is_fresher: bool | None = None
    fit_score: int | None = None
    fit_explanation: str | None = None
    model: str
    prompt_version: str
    analyzed_at: datetime = Field(default_factory=utcnow)


class TailoredResume(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    job_id: int = Field(foreign_key="job.id", index=True)
    pdf_path: str
    diff_json: str
    guardrail_violations: str = "[]"
    created_at: datetime = Field(default_factory=utcnow)


class Application(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    job_id: int = Field(foreign_key="job.id", index=True)
    resume_id: int | None = Field(default=None, foreign_key="tailoredresume.id")
    mode: str | None = None  # auto | assisted
    status: ApplicationStatus = ApplicationStatus.discovered
    applied_at: datetime | None = None
    confirmation_screenshot: str | None = None
    form_answers_json: str | None = None


class InboxEmail(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    gmail_id: str = Field(unique=True)
    from_addr: str
    subject: str
    received_at: datetime
    category: str | None = None
    application_id: int | None = Field(default=None, foreign_key="application.id")


class Event(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    entity: str
    entity_id: int
    type: str
    payload_json: str = "{}"
    created_at: datetime = Field(default_factory=utcnow)
