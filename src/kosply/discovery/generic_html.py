"""Generic careers-page adapter (Darwinbox, Keka, Zoho Recruit, SuccessFactors, ...).

Renders the page with Playwright and reads jobs with the CSS selectors given in
companies.yaml. Respects robots.txt and only opens detail pages for new jobs.

selectors:
  job: ".job-card"            # one element per job (required)
  title: ".job-title"         # inside job (required)
  link: "a"                   # inside job; href becomes the job URL (default: "a")
  location: ".job-location"   # inside job (optional)
  description: ".job-description"  # on the detail page (optional; default: body text)
"""

from __future__ import annotations

import hashlib
from collections.abc import Collection
from urllib.parse import urljoin

from kosply.discovery.base import PoliteClient, RawJob
from kosply.registry.loader import Company

MAX_DETAILS = 30


def job_id(url: str) -> str:
    return hashlib.sha1(url.split("#")[0].encode()).hexdigest()[:16]


class GenericHtmlAdapter:
    ats = "generic_html"

    def __init__(self, client: PoliteClient, *, headless: bool = True) -> None:
        self._client = client
        self._headless = headless

    async def fetch_jobs(self, company: Company, known_ids: Collection[str] = ()) -> list[RawJob]:
        from playwright.async_api import async_playwright

        sel = company.selectors or {}
        start = str(company.careers_url)
        if not await self._client.allowed_by_robots(start):
            raise ValueError(f"robots.txt disallows {start}")
        known = set(known_ids)
        async with async_playwright() as pw:
            browser = await pw.chromium.launch(headless=self._headless)
            try:
                page = await browser.new_page(user_agent=self._client.user_agent)
                await page.goto(start, wait_until="networkidle")
                listed: list[tuple[str, str, str | None]] = []
                for card in await page.locator(sel["job"]).all():
                    title_el = card.locator(sel["title"]).first
                    link_el = card.locator(sel.get("link", "a")).first
                    if not await title_el.count() or not await link_el.count():
                        continue
                    href = await link_el.get_attribute("href")
                    if not href:
                        continue
                    loc = None
                    if "location" in sel and await card.locator(sel["location"]).count():
                        loc = " ".join(
                            (await card.locator(sel["location"]).first.inner_text()).split()
                        )
                    title = " ".join((await title_el.inner_text()).split())
                    listed.append((title, urljoin(start, href), loc))

                jobs: list[RawJob] = []
                fetched = 0
                for title, url, loc in listed:
                    desc = ""
                    if (
                        job_id(url) not in known
                        and fetched < MAX_DETAILS
                        and await self._client.allowed_by_robots(url)
                    ):
                        await self._client.throttle_for(url)
                        await page.goto(url, wait_until="domcontentloaded")
                        target = page.locator(sel.get("description", "body")).first
                        desc = (await target.inner_text()) if await target.count() else ""
                        fetched += 1
                    jobs.append(
                        RawJob(
                            ats_job_id=job_id(url),
                            title=title,
                            url=url,
                            location=loc,
                            description=desc.strip(),
                        )
                    )
                return jobs
            finally:
                await browser.close()
