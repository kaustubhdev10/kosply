"""Shared discovery types and a polite HTTP client."""

from __future__ import annotations

import asyncio
import hashlib
import html
import random
import re
import time
from collections.abc import Collection
from typing import Any, Protocol
from urllib.parse import urlsplit
from urllib.robotparser import RobotFileParser

import httpx
from pydantic import BaseModel, ConfigDict
from selectolax.lexbor import LexborHTMLParser as HTMLParser

from kosply.registry.loader import Company


class RawJob(BaseModel):
    model_config = ConfigDict(frozen=True)

    ats_job_id: str
    title: str
    url: str
    location: str | None = None
    description: str = ""  # plain text

    def content_hash(self, company_name: str) -> str:
        norm = " ".join(f"{company_name}|{self.title}|{self.description}".lower().split())
        return hashlib.sha256(norm.encode()).hexdigest()


class DiscoveryAdapter(Protocol):
    ats: str

    async def fetch_jobs(
        self, company: Company, known_ids: Collection[str] = ()
    ) -> list[RawJob]: ...


_WS = re.compile(r"[ \t\r\f\v]+")
_NL = re.compile(r"\n{3,}")


def html_to_text(fragment: str, *, unescape: bool = False) -> str:
    """Convert an HTML fragment to readable plain text."""
    if unescape:
        fragment = html.unescape(fragment)
    if not fragment.strip():
        return ""
    tree = HTMLParser(fragment)
    for tag in tree.css("br, p, li, div, h1, h2, h3, h4, tr"):
        tag.insert_after("\n")
    text = tree.text(separator="")
    text = _WS.sub(" ", text)
    text = "\n".join(line.strip() for line in text.splitlines())
    return _NL.sub("\n\n", text).strip()


class PoliteClient:
    """httpx wrapper: one request per host per `min_interval` (+ jitter), custom UA,
    retries on 429/5xx, optional robots.txt checks for HTML fetches."""

    def __init__(
        self,
        user_agent: str,
        *,
        min_interval: float = 1.0,
        jitter: float = 0.3,
        max_retries: int = 2,
        timeout: float = 20.0,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._client = httpx.AsyncClient(
            headers={"User-Agent": user_agent, "Accept": "application/json, text/html"},
            timeout=timeout,
            follow_redirects=True,
            transport=transport,
        )
        self._ua = user_agent
        self._min_interval = min_interval
        self._jitter = jitter
        self._max_retries = max_retries
        self._locks: dict[str, asyncio.Lock] = {}
        self._last: dict[str, float] = {}
        self._robots: dict[str, RobotFileParser] = {}

    async def __aenter__(self) -> PoliteClient:
        return self

    async def __aexit__(self, *exc: object) -> None:
        await self._client.aclose()

    @staticmethod
    def throttle_key(host: str) -> str:
        """Hosts sharing a parent domain share one rate limit: every Workday tenant
        (acme.wd5.myworkdayjobs.com, ...) sits behind the same edge and rate-limits together."""
        parts = host.lower().split(":")[0].split(".")
        return ".".join(parts[-2:]) if len(parts) > 2 else ".".join(parts)

    async def _throttle(self, host: str) -> None:
        host = self.throttle_key(host)
        lock = self._locks.setdefault(host, asyncio.Lock())
        async with lock:
            wait = self._last.get(host, 0.0) + self._min_interval - time.monotonic()
            if self._min_interval > 0:
                wait += random.uniform(0, self._jitter)
            if wait > 0:
                await asyncio.sleep(wait)
            self._last[host] = time.monotonic()

    @property
    def user_agent(self) -> str:
        return self._ua

    async def throttle_for(self, url: str) -> None:
        """Apply the per-host delay to a request made outside this client (e.g. a browser)."""
        await self._throttle(urlsplit(url).netloc)

    async def request(self, method: str, url: str, **kwargs: Any) -> httpx.Response:
        host = urlsplit(url).netloc
        for attempt in range(self._max_retries + 1):
            await self._throttle(host)
            resp = await self._client.request(method, url, **kwargs)
            retryable = resp.status_code == 429 or resp.status_code >= 500
            if retryable and attempt < self._max_retries:
                await asyncio.sleep(2**attempt * max(self._min_interval, 0.01))
                continue
            resp.raise_for_status()
            return resp
        raise AssertionError("unreachable")

    async def get_json(self, url: str, **kwargs: Any) -> Any:
        return (await self.request("GET", url, **kwargs)).json()

    async def post_json(self, url: str, payload: Any) -> Any:
        return (await self.request("POST", url, json=payload)).json()

    async def allowed_by_robots(self, url: str) -> bool:
        """For HTML careers pages. JSON ATS APIs are public endpoints meant for this use."""
        parts = urlsplit(url)
        base = f"{parts.scheme}://{parts.netloc}"
        parser = self._robots.get(base)
        if parser is None:
            parser = RobotFileParser()
            try:
                resp = await self.request("GET", f"{base}/robots.txt")
                parser.parse(resp.text.splitlines())
            except httpx.HTTPStatusError as e:
                # 4xx: no robots.txt -> allowed. Otherwise be conservative.
                deny_all = ["User-agent: *", "Disallow: /"]
                parser.parse([] if e.response.status_code < 500 else deny_all)
            self._robots[base] = parser
        return parser.can_fetch(self._ua, url)
