"""Eightfold career-site adapter (e.g. jobs.ericsson.com).

  search: GET https://{host}/api/pcsx/search?domain={domain}&query=&location={city}&start={n}
  detail: GET https://{host}/api/pcsx/position_details?position_id={id}&domain={domain}
Sites allow /api/pcsx in robots.txt; this adapter still checks it.
"""

from __future__ import annotations

from collections.abc import Collection, Sequence
from urllib.parse import quote

from pydantic import BaseModel, Field

from kosply.discovery.base import PoliteClient, RawJob, html_to_text
from kosply.registry.loader import Company, EightfoldToken

PAGE = 10
MAX_PAGES = 20


class _Position(BaseModel):
    id: int
    name: str
    locations: list[str] = Field(default_factory=list)
    standardizedLocations: list[str] = Field(default_factory=list)
    workLocationOption: str | None = None
    positionUrl: str = ""


class _SearchData(BaseModel):
    positions: list[_Position] = Field(default_factory=list)
    count: int = 0


class _Search(BaseModel):
    data: _SearchData = Field(default_factory=_SearchData)


class _DetailData(BaseModel):
    jobDescription: str | None = None


class _Detail(BaseModel):
    data: _DetailData = Field(default_factory=_DetailData)


class EightfoldAdapter:
    ats = "eightfold"

    def __init__(self, client: PoliteClient, locations: Sequence[str] = ()) -> None:
        self._client = client
        self._locations = [x.lower() for x in locations]

    async def _get(self, url: str) -> object:
        if not await self._client.allowed_by_robots(url):
            raise ValueError(f"robots.txt disallows {url}")
        return await self._client.get_json(url)

    def _in_target(self, p: _Position) -> bool:
        text = " ".join(p.locations + p.standardizedLocations).lower()
        return not self._locations or any(c in text for c in self._locations)

    async def fetch_jobs(self, company: Company, known_ids: Collection[str] = ()) -> list[RawJob]:
        token = company.ats_token
        assert isinstance(token, EightfoldToken)
        base = f"https://{token.host}/api/pcsx"
        found: dict[int, _Position] = {}
        for city in self._locations[:1] or [""]:  # Eightfold geocodes, one alias is enough
            for page in range(MAX_PAGES):
                url = (
                    f"{base}/search?domain={token.domain}&query=&location={quote(city)}"
                    f"&start={page * PAGE}"
                )
                data = _Search.model_validate(await self._get(url)).data
                for p in data.positions:
                    if self._in_target(p):
                        found.setdefault(p.id, p)
                if len(data.positions) < PAGE or (page + 1) * PAGE >= data.count:
                    break

        known = set(known_ids)
        jobs = []
        for p in found.values():
            desc = ""
            if str(p.id) not in known:
                detail = _Detail.model_validate(
                    await self._get(
                        f"{base}/position_details?position_id={p.id}&domain={token.domain}&hl=en"
                    )
                )
                desc = html_to_text(detail.data.jobDescription or "")
            location = "; ".join(p.locations) or None
            if p.workLocationOption and location:
                location = f"{location} ({p.workLocationOption})"
            jobs.append(
                RawJob(
                    ats_job_id=str(p.id),
                    title=p.name.strip(),
                    url=f"https://{token.host}{p.positionUrl or f'/careers/job/{p.id}'}",
                    location=location,
                    description=desc.strip(),
                )
            )
        return jobs
