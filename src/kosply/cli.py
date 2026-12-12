"""Kosply command line."""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import TYPE_CHECKING, Annotated

import typer
from pydantic import ValidationError

from kosply.config import get_env, load_settings

if TYPE_CHECKING:
    from sqlalchemy import Engine

    from kosply.discovery.runner import DiscoveryStats

app = typer.Typer(no_args_is_help=True)
db_app = typer.Typer(no_args_is_help=True, help="Database commands.")
registry_app = typer.Typer(no_args_is_help=True, help="Company registry commands.")
app.add_typer(db_app, name="db")
app.add_typer(registry_app, name="registry")


@app.callback()
def main() -> None:
    """Kosply: fresher job-hunting agent for Bengaluru."""


def _engine() -> Engine:
    from kosply.db.session import init_db, make_engine

    engine = make_engine(get_env().kosply_db_url)
    init_db(engine)
    return engine


@db_app.command("init")
def db_init() -> None:
    """Create database tables."""
    _engine()
    typer.echo(f"Database ready: {get_env().kosply_db_url}")


@registry_app.command("validate")
def registry_validate(
    path: Annotated[Path | None, typer.Option(help="companies.yaml path")] = None,
) -> None:
    """Validate companies.yaml."""
    from kosply.registry.loader import load_registry

    try:
        registry = load_registry(path)
    except (ValidationError, ValueError) as e:
        typer.secho(f"Invalid registry:\n{e}", fg="red", err=True)
        raise typer.Exit(1) from e
    companies = registry.ready
    by_ats: dict[str, int] = {}
    for c in companies:
        by_ats[c.ats] = by_ats.get(c.ats, 0) + 1
    summary = ", ".join(f"{k}={v}" for k, v in sorted(by_ats.items())) or "empty"
    typer.echo(f"OK: {len(companies)} companies ready ({summary})")
    if registry.pending:
        typer.secho(
            f"{len(registry.pending)} pending (ats/ats_token is TODO, skipped by discover):",
            fg="yellow",
        )
        for name in registry.pending:
            typer.echo(f"  - {name}")


@app.command()
def discover(
    company: Annotated[str | None, typer.Option(help="Only this company (by name)")] = None,
) -> None:
    """Fetch jobs from every registered company and store new ones."""
    from kosply.discovery.base import PoliteClient
    from kosply.discovery.runner import default_adapters, run_discovery
    from kosply.registry.loader import load_companies

    companies = load_companies()
    if company:
        companies = [c for c in companies if c.name.casefold() == company.casefold()]
        if not companies:
            typer.secho(f"No company named {company!r}", fg="red", err=True)
            raise typer.Exit(1)
    settings = load_settings()
    engine = _engine()

    async def go() -> DiscoveryStats:
        async with PoliteClient(get_env().kosply_user_agent) as client:
            adapters = default_adapters(client, settings.search.locations)
            return await run_discovery(engine, companies, adapters)

    stats = asyncio.run(go())
    typer.echo(
        f"new={stats.new} updated={stats.updated} reposts={stats.reposts} "
        f"closed={stats.closed} errors={len(stats.errors)}"
    )
    if stats.skipped:
        typer.echo(f"No adapter yet for: {', '.join(stats.skipped)}")
    for name, err in stats.errors.items():
        typer.secho(f"  {name}: {err}", fg="yellow")


@app.command()
def analyze() -> None:
    """Run the fresher filter on new jobs (rules only in Phase 1)."""
    from kosply.analysis.runner import run_rule_filter

    stats = run_rule_filter(_engine(), load_settings().search)
    typer.echo(f"kept={stats.kept} dropped={stats.dropped}")


@app.command()
def digest(
    print_only: Annotated[bool, typer.Option("--print", help="Print instead of sending")] = False,
    since_hours: Annotated[int, typer.Option(help="Window of first-seen jobs")] = 24,
) -> None:
    """Send (or print) the digest of new fresher roles."""
    from kosply.approval.telegram_bot import collect_digest, format_digest, format_digest_plain
    from kosply.notify.telegram import send_message

    items = collect_digest(_engine(), since_hours)
    if print_only:
        typer.echo(format_digest_plain(items))
        return
    env = get_env()
    if env.telegram_bot_token is None or not env.telegram_chat_id:
        typer.secho(
            "TELEGRAM_BOT_TOKEN / TELEGRAM_CHAT_ID not set; use --print", fg="red", err=True
        )
        raise typer.Exit(1)
    asyncio.run(
        send_message(
            env.telegram_bot_token.get_secret_value(), env.telegram_chat_id, format_digest(items)
        )
    )
    typer.echo(f"Sent digest with {len(items)} role(s).")
