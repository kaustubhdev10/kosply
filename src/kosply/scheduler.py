"""`kosply run`: in-process scheduler using the cron expressions in settings.yaml.

Each job shells into the same functions the CLI uses, so behaviour matches cron runs.
Applying is never scheduled: it needs your approval and `kosply apply --approved`.
"""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable

from loguru import logger

from kosply.config import Settings

Task = Callable[[], Awaitable[object]]


def build_scheduler(
    settings: Settings,
    *,
    discover_and_analyze: Task,
    digest: Task,
    inbox: Task,
    approvals: Task,
) -> object:
    from apscheduler.schedulers.asyncio import AsyncIOScheduler
    from apscheduler.triggers.cron import CronTrigger
    from apscheduler.triggers.interval import IntervalTrigger

    sched = AsyncIOScheduler(timezone="Asia/Kolkata")

    def safe(name: str, fn: Task) -> Task:
        async def run() -> object:
            try:
                return await fn()
            except Exception:
                logger.exception("scheduled job {} failed", name)
                return None

        return run

    sc = settings.schedule
    sched.add_job(
        safe("discover", discover_and_analyze), CronTrigger.from_crontab(sc.discover_cron)
    )
    sched.add_job(safe("digest", digest), CronTrigger.from_crontab(sc.digest_cron))
    sched.add_job(safe("inbox", inbox), IntervalTrigger(minutes=sc.inbox_poll_minutes))
    sched.add_job(safe("approvals", approvals), IntervalTrigger(minutes=1))
    return sched


async def run_forever(sched: object) -> None:
    sched.start()  # type: ignore[attr-defined]
    logger.info("Kosply scheduler running (Ctrl+C to stop)")
    await asyncio.Event().wait()
