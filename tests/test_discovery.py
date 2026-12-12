from __future__ import annotations

import httpx
import pytest
import respx
from sqlalchemy import Engine
from sqlmodel import Session, select

from kosply.db import models as m
from kosply.discovery.base import PoliteClient, html_to_text
from kosply.discovery.greenhouse import GreenhouseAdapter
from kosply.discovery.lever import LeverAdapter
from kosply.discovery.runner import default_adapters, run_discovery
from kosply.discovery.workday import WorkdayAdapter, job_id_from_path
from kosply.registry.loader import Company

from .conftest import load_fixture

GH = "https://boards-api.greenhouse.io/v1/boards/acme/jobs"
LV = "https://api.lever.co/v0/postings/beta"
WD = "https://gamma.wd5.myworkdayjobs.com/wday/cxs/gamma/External"


def mock_all(router: respx.MockRouter) -> None:
    router.get(GH).respond(json=load_fixture("greenhouse_jobs.json"))
    router.get(LV).respond(json=load_fixture("lever_postings.json"))
    router.post(f"{WD}/jobs").respond(json=load_fixture("workday_list.json"))
    router.get(f"{WD}/job/Bangalore/Graduate-Engineer-Trainee_R-1001").respond(
        json=load_fixture("workday_detail.json")
    )


def test_html_to_text() -> None:
    assert (
        html_to_text(
            "&lt;p&gt;a&lt;/p&gt;&lt;ul&gt;&lt;li&gt;b&lt;/li&gt;&lt;/ul&gt;", unescape=True
        )
        == "a\nb"
    )
    assert html_to_text("") == ""


async def test_greenhouse(client: PoliteClient, companies: list[Company]) -> None:
    with respx.mock as router:
        router.get(GH).respond(json=load_fixture("greenhouse_jobs.json"))
        jobs = await GreenhouseAdapter(client).fetch_jobs(companies[0])
    assert [j.ats_job_id for j in jobs] == ["4001", "4002"]
    assert jobs[0].location == "Bengaluru, Karnataka, India"
    assert "0-1 years of experience" in jobs[0].description
    assert "<" not in jobs[0].description


async def test_lever(client: PoliteClient, companies: list[Company]) -> None:
    with respx.mock as router:
        router.get(LV).respond(json=load_fixture("lever_postings.json"))
        jobs = await LeverAdapter(client).fetch_jobs(companies[1])
    assert jobs[0].title == "Associate Engineer - ML"
    assert jobs[0].location == "Bangalore (hybrid)"
    assert "PyTorch basics" in jobs[0].description
    assert jobs[1].location == "Pune"


async def test_workday_fetches_details_only_for_relevant_new_jobs(
    client: PoliteClient, companies: list[Company]
) -> None:
    with respx.mock as router:
        mock_all(router)
        jobs = await WorkdayAdapter(client, ["bangalore"]).fetch_jobs(companies[2])
        detail_calls = [c for c in router.calls if c.request.method == "GET"]
    assert len(detail_calls) == 1  # Chennai job skipped
    assert {j.ats_job_id for j in jobs} == {"R-1001", "R-1002"}
    assert "2026 graduates" in jobs[0].description

    with respx.mock as router:
        mock_all(router)
        await WorkdayAdapter(client, ["bangalore"]).fetch_jobs(companies[2], ["R-1001"])
        assert not [c for c in router.calls if c.request.method == "GET"]


def test_job_id_from_path() -> None:
    assert job_id_from_path("/job/Bangalore/SE_R-12") == "R-12"
    assert job_id_from_path("/job/x/plain") == "plain"


async def test_retry_on_server_error(client: PoliteClient) -> None:
    with respx.mock as router:
        route = router.get("https://x.io/a")
        route.side_effect = [httpx.Response(503), httpx.Response(200, json={"ok": 1})]
        assert await client.get_json("https://x.io/a") == {"ok": 1}


async def test_robots(client: PoliteClient) -> None:
    with respx.mock as router:
        router.get("https://c.io/robots.txt").respond(text="User-agent: *\nDisallow: /private")
        assert await client.allowed_by_robots("https://c.io/careers")
        assert not await client.allowed_by_robots("https://c.io/private/jobs")


async def test_run_discovery_dedupes_and_closes(
    engine: Engine, client: PoliteClient, companies: list[Company]
) -> None:
    adapters = default_adapters(client, ["bengaluru", "bangalore"])
    with respx.mock as router:
        mock_all(router)
        first = await run_discovery(engine, companies, adapters)
    assert (first.new, first.updated, first.errors) == (6, 0, {})

    # Second run: Greenhouse 4002 is gone, 4001 is reposted under a new ID.
    gh = load_fixture("greenhouse_jobs.json")
    gh["jobs"] = [dict(gh["jobs"][0], id=4999)]
    with respx.mock as router:
        mock_all(router)
        router.get(GH).respond(json=gh)
        second = await run_discovery(engine, companies, adapters)
    assert (second.new, second.reposts, second.closed) == (0, 1, 1)

    with Session(engine) as s:
        acme_jobs = s.exec(select(m.Job).join(m.Company).where(m.Company.name == "Acme")).all()
        by_id = {j.ats_job_id: j for j in acme_jobs}
    assert set(by_id) == {"4999", "4002"}
    assert by_id["4999"].is_open and not by_id["4002"].is_open


async def test_failed_company_does_not_close_jobs(
    engine: Engine, client: PoliteClient, companies: list[Company]
) -> None:
    adapters = default_adapters(client, ["bangalore"])
    with respx.mock as router:
        mock_all(router)
        await run_discovery(engine, companies[:1], adapters)
    with respx.mock as router:
        router.get(GH).respond(500)
        stats = await run_discovery(engine, companies[:1], adapters)
    assert "Acme" in stats.errors and stats.closed == 0


@pytest.mark.live
async def test_live_greenhouse_smoke() -> None:  # pragma: no cover
    pytest.skip("live tests are opt-in")


def test_throttle_key_groups_workday_tenants() -> None:
    k = PoliteClient.throttle_key
    assert k("acme.wd5.myworkdayjobs.com") == k("beta.wd1.myworkdayjobs.com") == "myworkdayjobs.com"
    assert k("api.lever.co") == "lever.co"


def test_robots_longest_match() -> None:
    from kosply.discovery.base import Robots

    r = Robots.parse(
        "User-agent: *\nDisallow: /\nAllow: /$\nAllow: /api/pcsx\nDisallow: /api/pcsx/private\n"
        "User-agent: BadBot\nDisallow: /\n"
    )
    ua = "KosplyBot/0.1 (polite)"
    assert r.allowed(ua, "/api/pcsx/search?x=1")
    assert r.allowed(ua, "/")
    assert not r.allowed(ua, "/careers")
    assert not r.allowed(ua, "/api/pcsx/private/1")
    assert not r.allowed("BadBot/1", "/api/pcsx/search")
    assert Robots.parse("").allowed(ua, "/anything")
    assert not Robots.parse("User-agent: *\nDisallow: /*.pdf$").allowed(ua, "/a/b.pdf")
