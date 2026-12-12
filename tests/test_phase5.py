from __future__ import annotations

from pathlib import Path

import httpx
import respx
from sqlalchemy import Engine

from kosply.discovery.ashby import AshbyAdapter
from kosply.discovery.base import PoliteClient
from kosply.discovery.smartrecruiters import SmartRecruitersAdapter
from kosply.registry.loader import Company
from kosply.tracker.dashboard import render_dashboard
from kosply.tracker.sheets_sync import status_rows

from .conftest import load_fixture, seed_application


def _company(ats: str, token: str) -> Company:
    return Company(
        name="Delta",
        area="bellandur",
        campus="x",
        careers_url="https://delta.example",  # type: ignore[arg-type]
        ats=ats,  # type: ignore[arg-type]
        ats_token=token,
    )


async def test_ashby(client: PoliteClient) -> None:
    with respx.mock as router:
        router.get("https://api.ashbyhq.com/posting-api/job-board/delta").respond(
            json=load_fixture("ashby_board.json")
        )
        jobs = await AshbyAdapter(client).fetch_jobs(_company("ashby", "delta"))
    assert [j.ats_job_id for j in jobs] == ["a-1"]
    assert jobs[0].title == "Software Engineer I"
    assert jobs[0].location == "Bengaluru, Remote - India (Hybrid)"
    assert "0-1 years" in jobs[0].description


async def test_smartrecruiters_fetches_detail_only_when_relevant(client: PoliteClient) -> None:
    base = "https://api.smartrecruiters.com/v1/companies/Epsilon/postings"
    with respx.mock as router:
        router.get(base).respond(json=load_fixture("smartrecruiters_list.json"))
        detail = router.get(f"{base}/744").respond(json=load_fixture("smartrecruiters_detail.json"))
        other = router.get(f"{base}/745")
        adapter = SmartRecruitersAdapter(client, ["bengaluru"])
        jobs = await adapter.fetch_jobs(_company("smartrecruiters", "Epsilon"))
        assert detail.called and not other.called
        jobs_again = await adapter.fetch_jobs(_company("smartrecruiters", "Epsilon"), ["744"])
        assert detail.call_count == 1
    assert jobs[0].url.endswith("744-graduate-engineer-trainee")
    assert "Java" in jobs[0].description and "2025 batch" in jobs[0].description
    assert jobs[1].description == "" and jobs_again[0].description == ""


def test_status_and_dashboard(engine: Engine, tmp_path: Path) -> None:
    seed_application(engine, company="A <b>", status="applied")
    rows = status_rows(engine)
    assert rows[0][1] == "A <b>" and rows[0][5] == "applied"
    out = render_dashboard(engine, tmp_path / "d.html").read_text()
    assert "A &lt;b&gt;" in out and "<b>1</b>applied" in out


async def test_oracle_lists_city_and_fetches_new_details(client: PoliteClient) -> None:
    from kosply.discovery.oracle import OracleAdapter
    from kosply.registry.loader import OracleToken

    company = Company(
        name="Omega",
        area="bengaluru",
        campus="x",
        careers_url="https://omega.example",  # type: ignore[arg-type]
        ats="oracle",
        ats_token=OracleToken(host="omega.fa.oraclecloud.com", site="CX_1"),
    )
    base = "https://omega.fa.oraclecloud.com/hcmRestApi/resources/latest"
    with respx.mock as router:
        search = router.get(url__startswith=f"{base}/recruitingCEJobRequisitions?")

        def reply(request: httpx.Request) -> httpx.Response:
            url = str(request.url)
            if "facetsList=LOCATIONS" in url:
                return httpx.Response(200, json=load_fixture("oracle_facets.json"))
            assert "locationId=3" in url  # only the Bengaluru city facet
            return httpx.Response(200, json=load_fixture("oracle_search.json"))

        search.mock(side_effect=reply)
        detail = router.get(url__startswith=f"{base}/recruitingCEJobRequisitionDetails?").respond(
            json=load_fixture("oracle_detail.json")
        )
        jobs = await OracleAdapter(client, ["bengaluru", "bangalore"]).fetch_jobs(
            company, known_ids=["2102"]
        )
    assert detail.call_count == 1  # 2102 already known
    assert [j.ats_job_id for j in jobs] == ["2101", "2102"]
    assert jobs[0].title == "Associate Software Engineer"
    assert jobs[0].location == "Bengaluru, Karnataka, India (Hybrid)"
    assert "Write Java" in jobs[0].description and "0-1 years" in jobs[0].description
    assert jobs[0].url.endswith("/sites/CX_1/job/2101")
    assert jobs[1].description == ""
