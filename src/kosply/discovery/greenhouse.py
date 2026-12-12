"""Greenhouse job board API adapter."""

from __future__ import annotations

from collections.abc import Collection

from pydantic import BaseModel

from kosply.discovery.base import PoliteClient, RawJob, html_to_text
from kosply.registry.loader import Company

API = "https://boards-api.greenhouse.io/v1/boards/{token}/jobs?content=true"


class _Location(BaseModel):
    name: str | None = None


class _GhJob(BaseModel):
    id: int
    title: str
    absolute_url: str
    location: _Location | None = None
    content: str = ""


class _GhResponse(BaseModel):
    jobs: list[_GhJob]


class GreenhouseAdapter:
    ats = "greenhouse"

    def __init__(self, client: PoliteClient) -> None:
        self._client = client

    async def fetch_jobs(self, company: Company, known_ids: Collection[str] = ()) -> list[RawJob]:
        assert isinstance(company.ats_token, str)
        # content=true returns descriptions inline, so there is no per-job detail fetch.
        data = _GhResponse.model_validate(
            await self._client.get_json(API.format(token=company.ats_token))
        )
        return [
            RawJob(
                ats_job_id=str(j.id),
                title=j.title.strip(),
                url=j.absolute_url,
                location=j.location.name if j.location else None,
                description=html_to_text(j.content, unescape=True),
            )
            for j in data.jobs
        ]
