"""Workday CXS adapter.

Listing:  POST https://{tenant}.{host}.myworkdayjobs.com/wday/cxs/{tenant}/{site}/jobs
Detail:   GET  https://{tenant}.{host}.myworkdayjobs.com/wday/cxs/{tenant}/{site}{externalPath}

The listing has no descriptions, so we fetch details only for new jobs whose location
could be in one of our target cities.
"""

from __future__ import annotations

from collections.abc import Collection, Sequence

from pydantic import BaseModel, Field

from kosply.discovery.base import PoliteClient, RawJob, html_to_text
from kosply.registry.loader import Company, WorkdayToken

PAGE_SIZE = 20
MAX_PAGES = 25


class _Posting(BaseModel):
    title: str
    externalPath: str
    locationsText: str | None = None


class _ListResponse(BaseModel):
    total: int = 0
    jobPostings: list[_Posting] = Field(default_factory=list)


class _Info(BaseModel):
    jobDescription: str = ""
    location: str | None = None
    externalUrl: str | None = None


class _DetailResponse(BaseModel):
    jobPostingInfo: _Info


def job_id_from_path(path: str) -> str:
    # "/job/Bangalore/Software-Engineer_R-12345" -> "R-12345"
    tail = path.rstrip("/").rsplit("/", 1)[-1]
    return tail.rsplit("_", 1)[-1] if "_" in tail else tail


class WorkdayAdapter:
    ats = "workday"

    def __init__(self, client: PoliteClient, locations: Sequence[str] = ()) -> None:
        self._client = client
        self._locations = [loc.lower() for loc in locations]

    def _maybe_relevant(self, locations_text: str | None) -> bool:
        if not self._locations or not locations_text:
            return True
        text = locations_text.lower()
        # "3 Locations" style summaries can't be ruled out without the detail page.
        return "location" in text or any(loc in text for loc in self._locations)

    async def fetch_jobs(self, company: Company, known_ids: Collection[str] = ()) -> list[RawJob]:
        tok = company.ats_token
        assert isinstance(tok, WorkdayToken)
        origin = f"https://{tok.tenant}.{tok.host}.myworkdayjobs.com"
        base = f"{origin}/wday/cxs/{tok.tenant}/{tok.site}"

        postings: list[_Posting] = []
        for page in range(MAX_PAGES):
            payload = {
                "appliedFacets": {},
                "limit": PAGE_SIZE,
                "offset": page * PAGE_SIZE,
                "searchText": "",
            }
            data = _ListResponse.model_validate(
                await self._client.post_json(f"{base}/jobs", payload)
            )
            postings.extend(data.jobPostings)
            if not data.jobPostings or len(postings) >= data.total:
                break

        jobs: list[RawJob] = []
        known = set(known_ids)
        for p in postings:
            job_id = job_id_from_path(p.externalPath)
            public_url = f"{origin}/{tok.site}{p.externalPath}"
            if job_id in known or not self._maybe_relevant(p.locationsText):
                # Known jobs: the runner only needs the id to mark them as still open.
                jobs.append(
                    RawJob(
                        ats_job_id=job_id, title=p.title, url=public_url, location=p.locationsText
                    )
                )
                continue
            detail = _DetailResponse.model_validate(
                await self._client.get_json(f"{base}{p.externalPath}")
            ).jobPostingInfo
            jobs.append(
                RawJob(
                    ats_job_id=job_id,
                    title=p.title.strip(),
                    url=detail.externalUrl or public_url,
                    location=detail.location or p.locationsText,
                    description=html_to_text(detail.jobDescription),
                )
            )
        return jobs
