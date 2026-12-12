"""Run discovery adapters and store results with deduplication."""

from __future__ import annotations

import asyncio
import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field

import httpx
from loguru import logger
from sqlalchemy import Engine
from sqlmodel import Session, select

from kosply.db import models as m
from kosply.db.models import utcnow
from kosply.db.session import session_scope
from kosply.discovery.ashby import AshbyAdapter
from kosply.discovery.base import DiscoveryAdapter, PoliteClient, RawJob
from kosply.discovery.eightfold import EightfoldAdapter
from kosply.discovery.generic_html import GenericHtmlAdapter
from kosply.discovery.greenhouse import GreenhouseAdapter
from kosply.discovery.lever import LeverAdapter
from kosply.discovery.oracle import OracleAdapter
from kosply.discovery.phenom import PhenomAdapter
from kosply.discovery.smartrecruiters import SmartRecruitersAdapter
from kosply.discovery.workday import WorkdayAdapter
from kosply.registry.loader import Company


@dataclass
class DiscoveryStats:
    new: int = 0
    updated: int = 0
    reposts: int = 0
    closed: int = 0
    errors: dict[str, str] = field(default_factory=dict)
    skipped: list[str] = field(default_factory=list)


def default_adapters(client: PoliteClient, locations: Sequence[str]) -> dict[str, DiscoveryAdapter]:
    return {
        "greenhouse": GreenhouseAdapter(client),
        "lever": LeverAdapter(client),
        "workday": WorkdayAdapter(client, locations),
        "ashby": AshbyAdapter(client),
        "smartrecruiters": SmartRecruitersAdapter(client, locations),
        "oracle": OracleAdapter(client, locations),
        "phenom": PhenomAdapter(client, locations),
        "eightfold": EightfoldAdapter(client, locations),
        "generic_html": GenericHtmlAdapter(client),
    }


def sync_company(session: Session, c: Company) -> m.Company:
    row = session.exec(select(m.Company).where(m.Company.name == c.name)).first()
    token = c.ats_token if isinstance(c.ats_token, str | None) else c.ats_token.model_dump_json()
    values: dict[str, str | None] = {
        "area": c.area,
        "campus": c.campus,
        "careers_url": str(c.careers_url),
        "ats": c.ats,
        "ats_token": token,
        "priority": c.priority,
    }
    if row is None:
        row = m.Company.model_validate({"name": c.name, **values})
    else:
        for k, v in values.items():
            setattr(row, k, v)
    session.add(row)
    session.flush()
    return row


def store_jobs(
    session: Session, company: m.Company, jobs: Sequence[RawJob], stats: DiscoveryStats
) -> None:
    assert company.id is not None
    existing = {
        j.ats_job_id: j
        for j in session.exec(select(m.Job).where(m.Job.company_id == company.id)).all()
    }
    by_hash = {j.content_hash: j for j in existing.values()}
    now = utcnow()
    seen_ids: set[str] = set()

    for raw in jobs:
        seen_ids.add(raw.ats_job_id)
        row = existing.get(raw.ats_job_id)
        if row is not None:
            row.last_seen_at = now
            row.is_open = True
            if raw.description:  # some adapters skip detail fetches for known jobs
                row.title, row.url, row.location = raw.title, raw.url, raw.location
                row.raw_jd = raw.description
                row.content_hash = raw.content_hash(company.name)
            session.add(row)
            stats.updated += 1
            continue

        h = raw.content_hash(company.name)
        repost = by_hash.get(h) if raw.description else None
        if repost is not None and repost.ats_job_id not in seen_ids:
            # Same posting under a new ID: keep history on the original row.
            logger.info("repost {} -> {} at {}", repost.ats_job_id, raw.ats_job_id, company.name)
            repost.ats_job_id, repost.url = raw.ats_job_id, raw.url
            repost.last_seen_at, repost.is_open = now, True
            existing[raw.ats_job_id] = repost
            session.add(repost)
            stats.reposts += 1
            continue

        row = m.Job(
            company_id=company.id,
            ats_job_id=raw.ats_job_id,
            title=raw.title,
            url=raw.url,
            location=raw.location,
            raw_jd=raw.description,
            content_hash=h,
            first_seen_at=now,
            last_seen_at=now,
        )
        session.add(row)
        existing[raw.ats_job_id] = row
        by_hash[h] = row
        stats.new += 1

    for job in existing.values():
        if job.is_open and job.ats_job_id not in seen_ids:
            job.is_open = False
            session.add(job)
            stats.closed += 1


async def run_discovery(
    engine: Engine,
    companies: Sequence[Company],
    adapters: Mapping[str, DiscoveryAdapter],
) -> DiscoveryStats:
    stats = DiscoveryStats()

    async def one(c: Company) -> None:
        adapter = adapters.get(c.ats)
        if adapter is None:
            stats.skipped.append(c.name)
            return
        with session_scope(engine) as s:
            row = sync_company(s, c)
            known = [j for j in s.exec(select(m.Job.ats_job_id).where(m.Job.company_id == row.id))]
        try:
            jobs = await adapter.fetch_jobs(c, known)
        except (httpx.HTTPError, ValueError) as e:
            # On failure we don't touch stored jobs, so nothing gets wrongly closed.
            logger.warning("{} ({}): {}", c.name, c.ats, e)
            stats.errors[c.name] = str(e)
            return
        with session_scope(engine) as s:
            row = sync_company(s, c)
            store_jobs(s, row, jobs, stats)
            s.add(
                m.Event(
                    entity="company",
                    entity_id=row.id or 0,
                    type="discovered",
                    payload_json=json.dumps({"jobs": len(jobs)}),
                )
            )
        logger.info("{}: {} jobs", c.name, len(jobs))

    await asyncio.gather(*(one(c) for c in companies))
    return stats
