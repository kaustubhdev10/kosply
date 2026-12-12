"""Lever postings API adapter."""

from __future__ import annotations

from collections.abc import Collection

from pydantic import BaseModel, Field

from kosply.discovery.base import PoliteClient, RawJob, html_to_text
from kosply.registry.loader import Company

API = "https://api.lever.co/v0/postings/{company}?mode=json"


class _Categories(BaseModel):
    location: str | None = None
    allLocations: list[str] = Field(default_factory=list)


class _ListBlock(BaseModel):
    text: str = ""
    content: str = ""


class _LeverPosting(BaseModel):
    id: str
    text: str
    hostedUrl: str
    categories: _Categories = Field(default_factory=_Categories)
    workplaceType: str | None = None
    descriptionPlain: str = ""
    lists: list[_ListBlock] = Field(default_factory=list)
    additionalPlain: str = ""


class LeverAdapter:
    ats = "lever"

    def __init__(self, client: PoliteClient) -> None:
        self._client = client

    async def fetch_jobs(self, company: Company, known_ids: Collection[str] = ()) -> list[RawJob]:
        assert isinstance(company.ats_token, str)
        raw = await self._client.get_json(API.format(company=company.ats_token))
        jobs: list[RawJob] = []
        for item in raw:
            p = _LeverPosting.model_validate(item)
            parts = [p.descriptionPlain.strip()]
            for block in p.lists:
                parts.append(f"{block.text}\n{html_to_text(block.content)}")
            parts.append(p.additionalPlain.strip())
            locs = p.categories.allLocations or [p.categories.location or ""]
            location = ", ".join(x for x in locs if x) or None
            if p.workplaceType and location:
                location = f"{location} ({p.workplaceType})"
            jobs.append(
                RawJob(
                    ats_job_id=p.id,
                    title=p.text.strip(),
                    url=p.hostedUrl,
                    location=location,
                    description="\n\n".join(x for x in parts if x),
                )
            )
        return jobs
