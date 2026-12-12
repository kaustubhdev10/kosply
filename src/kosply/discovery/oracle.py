"""Oracle Recruiting Cloud (Oracle HCM Candidate Experience) adapter.

Public endpoints used by the candidate-facing career site:
  List:   GET https://{host}/hcmRestApi/resources/latest/recruitingCEJobRequisitions
              ?onlyData=true&finder=findReqs;siteNumber={site},locationId=..,limit=..,offset=..
  Detail: GET https://{host}/hcmRestApi/resources/latest/recruitingCEJobRequisitionDetails
              ?onlyData=true&expand=all&finder=ById;Id="{id}",siteNumber={site}
The location facet maps our target cities to Oracle location IDs, so only Bengaluru jobs
are listed; details are fetched only for new job IDs.
"""

from __future__ import annotations

from collections.abc import Collection, Sequence

from pydantic import BaseModel, Field

from kosply.discovery.base import PoliteClient, RawJob, html_to_text
from kosply.registry.loader import Company, OracleToken

API = "https://{host}/hcmRestApi/resources/latest/{resource}"
PAGE = 25
MAX_PAGES = 20


class _Facet(BaseModel):
    Id: int
    Name: str
    TotalCount: int = 0


class _Req(BaseModel):
    Id: str
    Title: str
    PrimaryLocation: str | None = None
    WorkplaceType: str | None = None
    ShortDescriptionStr: str | None = None


class _SearchItem(BaseModel):
    TotalJobsCount: int = 0
    requisitionList: list[_Req] = Field(default_factory=list)
    locationsFacet: list[_Facet] = Field(default_factory=list)


class _Search(BaseModel):
    items: list[_SearchItem] = Field(default_factory=list)


class _Detail(BaseModel):
    ExternalDescriptionStr: str | None = None
    ExternalResponsibilitiesStr: str | None = None
    ExternalQualificationsStr: str | None = None
    CorporateDescriptionStr: str | None = None


class _Details(BaseModel):
    items: list[_Detail] = Field(default_factory=list)


def search_url(token: OracleToken, *, location_id: int | None, offset: int, facets: bool) -> str:
    finder = f"findReqs;siteNumber={token.site},limit={PAGE},offset={offset}"
    if location_id is not None:
        finder += f",locationId={location_id}"
    if facets:
        finder += ",facetsList=LOCATIONS"
    expand = "requisitionList.secondaryLocations" + (",locationsFacet" if facets else "")
    resource = "recruitingCEJobRequisitions"
    return (
        API.format(host=token.host, resource=resource)
        + f"?onlyData=true&expand={expand}&finder={finder}"
    )


def detail_url(token: OracleToken, job_id: str) -> str:
    resource = "recruitingCEJobRequisitionDetails"
    return (
        API.format(host=token.host, resource=resource)
        + f'?onlyData=true&expand=all&finder=ById;Id="{job_id}",siteNumber={token.site}'
    )


def job_url(token: OracleToken, job_id: str) -> str:
    return f"https://{token.host}/hcmUI/CandidateExperience/en/sites/{token.site}/job/{job_id}"


class OracleAdapter:
    ats = "oracle"

    def __init__(self, client: PoliteClient, locations: Sequence[str] = ()) -> None:
        self._client = client
        self._locations = [x.lower() for x in locations]

    async def _search(self, url: str) -> _SearchItem:
        data = _Search.model_validate(await self._client.get_json(url))
        return data.items[0] if data.items else _SearchItem()

    def _city_facets(self, facets: list[_Facet]) -> list[int]:
        """City-level facets ("Bengaluru, Karnataka, India") whose city is a target."""
        ids = []
        for f in facets:
            city = f.Name.split(",")[0].strip().lower()
            if f.Name.count(",") >= 2 and city in self._locations:
                ids.append(f.Id)
        return ids

    async def fetch_jobs(self, company: Company, known_ids: Collection[str] = ()) -> list[RawJob]:
        token = company.ats_token
        assert isinstance(token, OracleToken)
        first = await self._search(search_url(token, location_id=None, offset=0, facets=True))
        location_ids: list[int | None] = list(self._city_facets(first.locationsFacet))
        if not self._locations:
            location_ids = [None]

        reqs: dict[str, _Req] = {}
        for loc in location_ids:
            for page in range(MAX_PAGES):
                item = await self._search(
                    search_url(token, location_id=loc, offset=page * PAGE, facets=False)
                )
                for r in item.requisitionList:
                    reqs.setdefault(r.Id, r)
                if len(item.requisitionList) < PAGE or (page + 1) * PAGE >= item.TotalJobsCount:
                    break

        known = set(known_ids)
        jobs = []
        for r in reqs.values():
            desc = ""
            if r.Id not in known:
                details = _Details.model_validate(
                    await self._client.get_json(detail_url(token, r.Id))
                )
                if details.items:
                    d = details.items[0]
                    parts = [
                        d.ExternalDescriptionStr,
                        d.ExternalResponsibilitiesStr,
                        d.ExternalQualificationsStr,
                    ]
                    desc = "\n\n".join(html_to_text(p) for p in parts if p)
                desc = desc or (r.ShortDescriptionStr or "")
            location = r.PrimaryLocation
            if r.WorkplaceType and location:
                location = f"{location} ({r.WorkplaceType})"
            jobs.append(
                RawJob(
                    ats_job_id=r.Id,
                    title=r.Title.strip(),
                    url=job_url(token, r.Id),
                    location=location,
                    description=desc.strip(),
                )
            )
        return jobs
