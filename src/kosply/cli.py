"""Kosply command line."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import TYPE_CHECKING, Annotated

import typer
from pydantic import ValidationError

from kosply.config import DATA_DIR, get_env, load_settings
from kosply.llm.client import DEFAULT_MODEL

if TYPE_CHECKING:
    from sqlalchemy import Engine

    from kosply.discovery.runner import DiscoveryStats
    from kosply.inbox.gmail_client import GmailClient
    from kosply.llm.client import GeminiClient
    from kosply.notify import Notifier
    from kosply.profile import AnswerBank, MasterProfile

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


def _profile() -> MasterProfile:
    from kosply.profile import load_profile

    try:
        return load_profile()
    except FileNotFoundError as e:
        typer.secho(
            "config/master_profile.yaml missing; copy master_profile.example.yaml and fill it in",
            fg="red",
            err=True,
        )
        raise typer.Exit(1) from e


def _answers() -> AnswerBank:
    from kosply.profile import AnswerBank, load_answers

    try:
        return load_answers()
    except FileNotFoundError:
        typer.secho("config/answer_bank.yaml missing; using defaults", fg="yellow", err=True)
        return AnswerBank()


def _llm(required: bool = True) -> GeminiClient | None:
    from kosply.llm.client import LLMError, make_client

    try:
        return make_client()
    except LLMError as e:
        if required:
            typer.secho(f"{e}. Add it to .env.", fg="red", err=True)
            raise typer.Exit(1) from e
        return None


def _telegram() -> tuple[str, str] | None:
    env = get_env()
    if env.telegram_bot_token is None or not env.telegram_chat_id:
        return None
    return env.telegram_bot_token.get_secret_value(), env.telegram_chat_id


def _gmail(required: bool) -> GmailClient | None:
    from kosply.inbox.gmail_client import GmailClient

    env = get_env()
    if not env.google_token_file.exists():
        if required:
            typer.secho("Google not connected; run `kosply auth google`", fg="red", err=True)
            raise typer.Exit(1)
        return None
    return GmailClient(env.google_token_file)


def _notifier(mail: GmailClient | None = None) -> Notifier:
    from kosply.notify import Notifier

    env = get_env()
    tg = _telegram()
    return Notifier(
        telegram_token=tg[0] if tg else None,
        telegram_chat_id=tg[1] if tg else None,
        mail=mail if mail is not None else _gmail(required=False),
        email_to=env.notify_email_to,
        whatsapp_token=env.whatsapp_token.get_secret_value() if env.whatsapp_token else None,
        whatsapp_phone_id=env.whatsapp_phone_number_id,
        whatsapp_to=env.whatsapp_to,
    )


auth_app = typer.Typer(no_args_is_help=True, help="Connect accounts.")
inbox_app = typer.Typer(no_args_is_help=True, help="Inbox commands.")
sheets_app = typer.Typer(no_args_is_help=True, help="Google Sheets tracker.")
approvals_app = typer.Typer(no_args_is_help=True, help="Telegram approval buttons.")
app.add_typer(auth_app, name="auth")
app.add_typer(inbox_app, name="inbox")
app.add_typer(sheets_app, name="sheets")
app.add_typer(approvals_app, name="approvals")


@auth_app.command("google")
def auth_google() -> None:
    """Run the Google OAuth flow (Gmail read/send and Sheets)."""
    from kosply.inbox.gmail_client import run_oauth_flow

    env = get_env()
    if not env.google_credentials_file.exists():
        typer.secho(f"{env.google_credentials_file} not found; see README", fg="red", err=True)
        raise typer.Exit(1)
    run_oauth_flow(env.google_credentials_file, env.google_token_file)
    typer.echo(f"Saved token to {env.google_token_file}")


async def _analyze(rules_only: bool, limit: int | None) -> str:
    from kosply.analysis.runner import run_llm_analysis, run_rule_filter

    settings = load_settings()
    engine = _engine()
    r = run_rule_filter(engine, settings.search)
    msg = f"rules: kept={r.kept} dropped={r.dropped}"
    if rules_only:
        return msg
    llm = _llm(required=False)
    if llm is None:
        return msg + " (LLM skipped: GEMINI_API_KEY not set)"
    async with llm:
        st = await run_llm_analysis(
            engine, llm, get_env().llm_model or DEFAULT_MODEL, _profile(), settings, limit
        )
    return (
        f"{msg}\nllm: parsed={st.parsed} dropped={st.dropped} "
        f"shortlisted={st.shortlisted} needs_review={st.needs_review}"
    )


@app.command()
def analyze(
    rules_only: Annotated[bool, typer.Option(help="Skip the LLM stage")] = False,
    limit: Annotated[int | None, typer.Option(help="Max jobs to send to the LLM")] = None,
) -> None:
    """Filter new jobs by rules, then parse, re-filter and score them with the LLM."""
    typer.echo(asyncio.run(_analyze(rules_only, limit)))


async def _tailor(job_ids: list[int], use_llm: bool) -> None:
    from kosply.tailoring.pipeline import TailorError, tailor_job
    from kosply.tailoring.renderer import RenderError

    engine, profile = _engine(), _profile()
    llm = _llm() if use_llm else None
    try:
        for jid in job_ids:
            try:
                tr = await tailor_job(engine, llm, profile, jid, DATA_DIR / "resumes")
            except (TailorError, RenderError) as e:
                typer.secho(f"job {jid}: {e}", fg="red", err=True)
                continue
            n = len(json.loads(tr.guardrail_violations))
            note = f" ({n} bullet(s) reverted by guardrail)" if n else ""
            typer.echo(f"job {jid}: {tr.pdf_path}{note}")
    finally:
        if llm is not None:
            await llm.aclose()


@app.command()
def tailor(
    job_id: Annotated[int | None, typer.Option(help="Job to tailor for")] = None,
    shortlisted: Annotated[
        bool, typer.Option(help="All shortlisted jobs without a resume")
    ] = False,
    no_llm: Annotated[bool, typer.Option(help="Select only; keep bullet wording")] = False,
) -> None:
    """Build a truthful tailored resume (PDF + diff) for one job or the shortlist."""
    from sqlmodel import Session, col, select

    from kosply.db import models as m

    if job_id is None and not shortlisted:
        typer.secho("Give --job-id or --shortlisted", fg="red", err=True)
        raise typer.Exit(1)
    ids = [job_id] if job_id is not None else []
    if shortlisted:
        with Session(_engine()) as s:
            ids += list(
                s.exec(
                    select(m.Application.job_id).where(
                        m.Application.status == m.ApplicationStatus.shortlisted,
                        col(m.Application.resume_id).is_(None),
                    )
                ).all()
            )
    asyncio.run(_tailor(ids, not no_llm))


@app.command()
def digest(
    print_only: Annotated[bool, typer.Option("--print", help="Print instead of sending")] = False,
    since_hours: Annotated[int, typer.Option(help="Window of first-seen jobs")] = 24,
) -> None:
    """Send the digest of new fresher roles plus Approve/Skip cards for the shortlist."""
    from kosply.approval.telegram_bot import (
        collect_approval_cards,
        collect_digest,
        format_digest,
        format_digest_plain,
        send_approval_requests,
    )
    from kosply.notify.telegram import TelegramAPI

    engine = _engine()
    items = collect_digest(engine, since_hours)
    if print_only:
        typer.echo(format_digest_plain(items))
        for card in collect_approval_cards(engine):
            typer.echo(f"\n[approve? application {card.application_id}]\n{card.text}")
        return
    tg = _telegram()
    if tg is None:
        typer.secho(
            "TELEGRAM_BOT_TOKEN / TELEGRAM_CHAT_ID not set; use --print", fg="red", err=True
        )
        raise typer.Exit(1)

    async def go() -> int:
        async with TelegramAPI(tg[0]) as api:
            await api.send_text(tg[1], format_digest(items))
            return await send_approval_requests(engine, api, tg[1])

    cards = asyncio.run(go())
    typer.echo(f"Sent digest with {len(items)} role(s) and {cards} approval card(s).")


async def _approvals_poll() -> str:
    from kosply.approval.telegram_bot import expire_stale, process_updates
    from kosply.notify.telegram import TelegramAPI

    tg = _telegram()
    if tg is None:
        return "Telegram not configured"
    engine = _engine()
    async with TelegramAPI(tg[0]) as api:
        handled = await process_updates(engine, api, tg[1])
    return f"decisions={handled} expired={expire_stale(engine)}"


@approvals_app.command("poll")
def approvals_poll() -> None:
    """Record Approve/Skip taps and expire cards older than 48 hours."""
    typer.echo(asyncio.run(_approvals_poll()))


@approvals_app.command("set")
def approvals_set(
    application_id: int,
    decision: Annotated[str, typer.Argument(help="approve or skip")],
) -> None:
    """Approve or skip from the terminal instead of Telegram."""
    from kosply.approval.telegram_bot import apply_decision

    if decision not in {"approve", "skip"}:
        raise typer.BadParameter("approve or skip")
    typer.echo(apply_decision(_engine(), decision, application_id))


@app.command()
def apply(
    approved: Annotated[
        bool, typer.Option("--approved", help="Process the approved queue")
    ] = False,
) -> None:
    """Apply to approved jobs (auto where allowed, assisted otherwise). Honors KOSPLY_DRY_RUN."""
    from kosply.apply.assisted import AssistedApplier
    from kosply.apply.base import Applier, process_approved
    from kosply.apply.greenhouse_apply import greenhouse_applier
    from kosply.apply.lever_apply import lever_applier

    if not approved:
        typer.secho("Nothing to do: pass --approved", fg="yellow")
        raise typer.Exit(0)
    env, settings = get_env(), load_settings()
    profile, bank = _profile(), _answers()
    if env.kosply_dry_run:
        typer.secho("DRY RUN: forms are filled but never submitted.", fg="yellow")

    async def confirm(note: str) -> bool:
        typer.echo("\n" + note)
        return await asyncio.to_thread(typer.confirm, "Did you submit the application?")

    appliers: dict[str, Applier] = {
        "greenhouse": greenhouse_applier(profile, bank),
        "lever": lever_applier(profile, bank),
    }

    async def go() -> str:
        stats = await process_approved(
            _engine(),
            appliers,
            AssistedApplier(profile, bank, confirm),
            settings.apply,
            dry_run=env.kosply_dry_run,
            screenshot_dir=DATA_DIR / "screenshots",
        )
        notifier = _notifier()
        for app_id, res in stats.results.items():
            if res.outcome.value == "submitted":
                await notifier.notify("Application submitted", f"application {app_id}")
        lines = [
            f"submitted={stats.submitted} dry_run={stats.dry_run} "
            f"needs_you={stats.needs_user} failed={stats.failed} blocked={len(stats.blocked)}"
        ]
        lines += [f"  #{k} blocked: {v}" for k, v in stats.blocked.items()]
        lines += [
            f"  #{k} {r.outcome.value}: {r.note} {r.unanswered or ''}".rstrip()
            for k, r in stats.results.items()
        ]
        return "\n".join(lines)

    typer.echo(asyncio.run(go()))


@inbox_app.command("poll")
def inbox_poll() -> None:
    """Check Gmail for acknowledgements and updates; alert on missing acknowledgements."""
    from kosply.inbox.poller import check_ack_timeouts, poll_inbox

    gmail = _gmail(required=True)
    assert gmail is not None
    settings = load_settings()

    async def go() -> str:
        engine = _engine()
        notifier = _notifier(gmail)
        llm = _llm(required=False)
        try:
            st = await poll_inbox(engine, gmail, notifier, llm)
        finally:
            if llm is not None:
                await llm.aclose()
        alerts = await check_ack_timeouts(engine, settings.schedule.ack_timeout_hours, notifier)
        return (
            f"fetched={st.fetched} relevant={st.relevant} matched={st.matched} "
            f"leads={st.leads} no_ack_alerts={alerts}" + "".join(f"\n  {u}" for u in st.updates)
        )

    typer.echo(asyncio.run(go()))


@app.command()
def leads() -> None:
    """Show jobs pulled from LinkedIn/Naukri alert emails, for you to review manually."""
    from sqlmodel import Session, col, select

    from kosply.db import models as m

    with Session(_engine()) as s:
        rows = s.exec(
            select(m.Event)
            .where(m.Event.entity == "lead")
            .order_by(col(m.Event.created_at).desc())
            .limit(20)
        ).all()
    if not rows:
        typer.echo("No leads yet.")
    for ev in rows:
        p = json.loads(ev.payload_json)
        typer.echo(f"[{p['source']}] {p['subject']}")
        for line in p["leads"]:
            typer.echo(f"   - {line}")


@app.command()
def status() -> None:
    """Summary table of applications."""
    from kosply.tracker.sheets_sync import status_rows

    rows = status_rows(_engine())
    if not rows:
        typer.echo("No applications yet.")
        return
    counts: dict[str, int] = {}
    for r in rows:
        counts[r[5]] = counts.get(r[5], 0) + 1
    typer.echo("  ".join(f"{k}={v}" for k, v in sorted(counts.items())))
    for r in rows:
        typer.echo(f"#{r[0]:>4} {r[5]:<13} fit={r[4]:>3} {r[1]} — {r[3]}  {r[7]}")


@sheets_app.command("sync")
def sheets_sync() -> None:
    """Push the tracker to Google Sheets."""
    from kosply.tracker.sheets_sync import sync_to_sheet

    env = get_env()
    if not env.sheets_tracker_id:
        typer.secho("SHEETS_TRACKER_ID not set", fg="red", err=True)
        raise typer.Exit(1)
    n = sync_to_sheet(_engine(), env.sheets_tracker_id, env.google_token_file)
    typer.echo(f"Synced {n} row(s).")


@app.command()
def dashboard() -> None:
    """Write a static HTML dashboard to data/dashboard.html."""
    from kosply.tracker.dashboard import render_dashboard

    typer.echo(render_dashboard(_engine(), DATA_DIR / "dashboard.html"))


@app.command()
def prep(application_id: Annotated[int, typer.Option(help="Application id")]) -> None:
    """Write an interview preparation pack (Markdown) for one application."""
    from kosply.tailoring.prep import build_prep_pack

    async def go() -> Path:
        llm = _llm()
        assert llm is not None
        async with llm:
            return await build_prep_pack(
                _engine(), llm, _profile(), application_id, DATA_DIR / "prep"
            )

    typer.echo(asyncio.run(go()))


@app.command()
def run() -> None:
    """Start the scheduler (discover/analyze, digest, approvals, inbox). Never auto-applies."""
    from kosply.scheduler import build_scheduler, run_forever

    settings = load_settings()

    async def discover_and_analyze() -> None:
        await asyncio.to_thread(discover)
        typer.echo(await _analyze(False, None))
        if get_env().gemini_api_key is not None:
            await asyncio.to_thread(tailor, None, True, False)

    async def do_digest() -> None:
        await asyncio.to_thread(digest, False, 24)

    async def do_inbox() -> None:
        if get_env().google_token_file.exists():
            await asyncio.to_thread(inbox_poll)

    async def do_approvals() -> None:
        await _approvals_poll()

    sched = build_scheduler(
        settings,
        discover_and_analyze=discover_and_analyze,
        digest=do_digest,
        inbox=do_inbox,
        approvals=do_approvals,
    )
    asyncio.run(run_forever(sched))
