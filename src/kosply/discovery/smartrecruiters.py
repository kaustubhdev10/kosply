"""SmartRecruiters public postings API adapter.

List:   GET https://api.smartrecruiters.com/v1/companies/{id}/postings?limit=100&offset=N
Detail: GET https://api.smartrecruiters.com/v1/companies/{id}/postings/{postingId}
Details are fetched only for new postings in a target city (or remote).
"""

from __future__ import annotations

from collections.abc import Collection, Sequence

from pydantic import BaseModel, Field

from kosply.discovery.base import PoliteClient, RawJob, html_to_text
from kosply.registry.loader import Company

BASE = "https://api.smartrecruiters.com/v1/companies/{company}/postings"
PAGE = 100
MAX_PAGES = 10


class _Loc(BaseModel):
    city: str | None = None
    region: str | None = None
    country: str | None = None
    remote: bool = False

    def text(self) -> str:
        parts = ", ".join(x for x in (self.city, self.region, self.country) if x)
        return f"{parts} (Remote)" if self.remote else parts


class _Posting(BaseModel):
    id: str
    name: str
    location: _Loc = Field(default_factory=_Loc)


class _ListResponse(BaseModel):
    totalFound: int = 0
    content: list[_Posting] = Field(default_factory=list)


class _Section(BaseModel):
    title: str = ""
    text: str = ""


class _Sections(BaseModel):
    companyDescription: _Section = Field(default_factory=_Section)
    jobDescription: _Section = Field(default_factory=_Section)
    qualifications: _Section = Field(default_factory=_Section)
    additionalInformation: _Section = Field(default_factory=_Section)


class _JobAd(BaseModel):
    sections: _Sections = Field(default_factory=_Sections)


class _Detail(BaseModel):
    postingUrl: str | None = None
    jobAd: _JobAd = Field(default_factory=_JobAd)


class SmartRecruitersAdapter:
    ats = "smartrecruiters"

    def __init__(self, client: PoliteClient, locations: Sequence[str] = ()) -> None:
        self._client = client
        self._locations = [x.lower() for x in locations]

    def _relevant(self, loc: _Loc) -> bool:
        text = loc.text().lower()
        return loc.remote or not self._locations or any(c in text for c in self._locations)

    async def fetch_jobs(self, company: Company, known_ids: Collection[str] = ()) -> list[RawJob]:
        assert isinstance(company.ats_token, str)
        base = BASE.format(company=company.ats_token)
        postings: list[_Posting] = []
        for page in range(MAX_PAGES):
            data = _ListResponse.model_validate(
                await self._client.get_json(base, params={"limit": PAGE, "offset": page * PAGE})
            )
            postings += data.content
            if len(data.content) < PAGE or len(postings) >= data.totalFound:
                break
        known = set(known_ids)
        jobs = []
        for p in postings:
            url = f"https://jobs.smartrecruiters.com/{company.ats_token}/{p.id}"
            desc = ""
            if p.id not in known and self._relevant(p.location):
                d = _Detail.model_validate(await self._client.get_json(f"{base}/{p.id}"))
                sec = d.jobAd.sections
                desc = "\n\n".join(
                    f"{s.title}\n{html_to_text(s.text)}".strip()
                    for s in (sec.jobDescription, sec.qualifications, sec.additionalInformation)
                    if s.text
                )
                url = d.postingUrl or url
            jobs.append(
                RawJob(
                    ats_job_id=p.id,
                    title=p.name.strip(),
                    url=url,
                    location=p.location.text() or None,
                    description=desc,
                )
            )
        return jobs
