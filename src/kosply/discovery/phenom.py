"""Phenom career-site adapter (Cisco, GE, Lilly, Lowe's, Quest Global, ...).

Phenom pages are server-rendered with their data embedded as `phApp.ddo = {...}`:
  search:  {base}/search-results?keywords={city}&from={n}&s=1  -> eagerLoadRefineSearch
  detail:  {base}/job/{jobId}                                 -> jobDetail.data.job
`ats_token` is the site base with locale, e.g. "https://careers.cisco.com/global/en".
These are HTML pages, so robots.txt is checked; details are fetched only for new jobs.
"""

from __future__ import annotations

import json
import re
from collections.abc import Collection, Sequence
from typing import Any
from urllib.parse import quote

from pydantic import BaseModel, Field

from kosply.discovery.base import PoliteClient, RawJob, html_to_text
from kosply.registry.loader import Company

PAGE = 10
MAX_PAGES = 15
_DDO = re.compile(r"phApp\.ddo\s*=\s*(\{.*?\});\s*phApp", re.S)


class _PhJob(BaseModel):
    jobId: str
    title: str
    city: str | None = None
    state: str | None = None
    country: str | None = None
    multi_location: list[str] = Field(default_factory=list)
    descriptionTeaser: str | None = None


def extract_ddo(html: str) -> dict[str, Any]:
    m = _DDO.search(html)
    if not m:
        raise ValueError("no phApp.ddo data in page (not a Phenom site, or layout changed)")
    data: dict[str, Any] = json.loads(m.group(1))
    return data


class PhenomAdapter:
    ats = "phenom"

    def __init__(self, client: PoliteClient, locations: Sequence[str] = ()) -> None:
        self._client = client
        self._locations = [x.lower() for x in locations]

    async def _page(self, url: str) -> dict[str, Any]:
        if not await self._client.allowed_by_robots(url):
            raise ValueError(f"robots.txt disallows {url}")
        return extract_ddo((await self._client.request("GET", url)).text)

    def _in_target(self, j: _PhJob) -> bool:
        text = " ".join([j.city or "", *j.multi_location]).lower()
        return not self._locations or any(c in text for c in self._locations)

    async def fetch_jobs(self, company: Company, known_ids: Collection[str] = ()) -> list[RawJob]:
        assert isinstance(company.ats_token, str)
        base = company.ats_token.rstrip("/")
        found: dict[str, _PhJob] = {}
        for keyword in self._locations or [""]:
            for page in range(MAX_PAGES):
                url = f"{base}/search-results?keywords={quote(keyword)}&from={page * PAGE}&s=1"
                search = (await self._page(url)).get("eagerLoadRefineSearch") or {}
                jobs = [
                    _PhJob.model_validate(j) for j in (search.get("data") or {}).get("jobs", [])
                ]
                for j in jobs:
                    if self._in_target(j):
                        found.setdefault(j.jobId, j)
                total = int(search.get("totalHits") or 0)
                if len(jobs) < PAGE or (page + 1) * PAGE >= total:
                    break

        known = set(known_ids)
        out = []
        for j in found.values():
            url = f"{base}/job/{quote(j.jobId)}"
            desc = ""
            if j.jobId not in known:
                job = (
                    ((await self._page(url)).get("jobDetail") or {}).get("data", {}).get("job", {})
                )
                desc = html_to_text(job.get("description") or "") or (j.descriptionTeaser or "")
            location = ", ".join(j.multi_location) or ", ".join(
                x for x in (j.city, j.state, j.country) if x
            )
            out.append(
                RawJob(
                    ats_job_id=j.jobId,
                    title=j.title.strip(),
                    url=url,
                    location=location or None,
                    description=desc.strip(),
                )
            )
        return out
