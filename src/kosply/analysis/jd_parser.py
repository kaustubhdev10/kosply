"""LLM job-description parser with schema validation and one retry."""

from __future__ import annotations

from datetime import date
from typing import Literal

from loguru import logger
from pydantic import BaseModel, Field, field_validator

from kosply.llm.client import LLMClient, LLMError, render_prompt

PROMPT = "jd_parser.v1"
MAX_JD_CHARS = 12_000

Domain = Literal[
    "software_development",
    "machine_learning",
    "deep_learning",
    "data_science",
    "artificial_intelligence",
    "other",
]


class ParsedJD(BaseModel):
    title: str
    seniority: Literal["intern", "fresher", "junior", "mid", "senior", "unknown"] = "unknown"
    experience_min_years: float | None = Field(default=None, ge=0)
    experience_max_years: float | None = Field(default=None, ge=0)
    must_have_skills: list[str] = Field(default_factory=list)
    nice_to_have_skills: list[str] = Field(default_factory=list)
    domains: list[Domain] = Field(default_factory=list)
    eligible_batches: list[int] = Field(default_factory=list)
    location: str | None = None
    work_mode: Literal["onsite", "hybrid", "remote", "unknown"] = "unknown"
    deadline: date | None = None
    red_flags: list[str] = Field(default_factory=list)

    @field_validator("must_have_skills", "nice_to_have_skills", "red_flags")
    @classmethod
    def _strip(cls, v: list[str]) -> list[str]:
        return [x.strip() for x in v if x and x.strip()]


async def parse_jd(
    llm: LLMClient, title: str, description: str, location: str | None
) -> ParsedJD | None:
    """Return the parsed JD, or None if the model fails twice (job goes to manual review)."""
    prompt = render_prompt(
        PROMPT,
        title=title,
        location=location or "unknown",
        description=description[:MAX_JD_CHARS],
    )
    for attempt in (1, 2):
        try:
            return await llm.generate_json(prompt, ParsedJD)
        except LLMError as e:
            logger.warning("JD parse failed for {!r} (attempt {}): {}", title, attempt, e)
    return None
