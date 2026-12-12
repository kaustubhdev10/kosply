"""Ashby public job-board API adapter."""

from __future__ import annotations

from collections.abc import Collection

from pydantic import BaseModel, Field

from kosply.discovery.base import PoliteClient, RawJob, html_to_text
from kosply.registry.loader import Company

API = "https://api.ashbyhq.com/posting-api/job-board/{org}?includeCompensation=false"


class _Loc(BaseModel):
    location: str | None = None


class _AshbyJob(BaseModel):
    id: str
    title: str
    jobUrl: str
    location: str | None = None
    secondaryLocations: list[_Loc] = Field(default_factory=list)
    workplaceType: str | None = None
    isRemote: bool | None = None
    isListed: bool = True
    descriptionPlain: str | None = None
    descriptionHtml: str | None = None


class _AshbyResponse(BaseModel):
    jobs: list[_AshbyJob] = Field(default_factory=list)


class AshbyAdapter:
    ats = "ashby"

    def __init__(self, client: PoliteClient) -> None:
        self._client = client

    async def fetch_jobs(self, company: Company, known_ids: Collection[str] = ()) -> list[RawJob]:
        assert isinstance(company.ats_token, str)
        data = _AshbyResponse.model_validate(
            await self._client.get_json(API.format(org=company.ats_token))
        )
        jobs = []
        for j in data.jobs:
            if not j.isListed:
                continue
            locs = [j.location or ""] + [s.location or "" for s in j.secondaryLocations]
            location = ", ".join(x for x in locs if x) or None
            mode = j.workplaceType or ("Remote" if j.isRemote else None)
            if mode and location:
                location = f"{location} ({mode})"
            desc = j.descriptionPlain or html_to_text(j.descriptionHtml or "")
            jobs.append(
                RawJob(
                    ats_job_id=j.id,
                    title=j.title.strip(),
                    url=j.jobUrl,
                    location=location,
                    description=desc.strip(),
                )
            )
        return jobs
