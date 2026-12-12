"""Application tracker: rows for `kosply status` and a Google Sheets mirror."""

from __future__ import annotations

from pathlib import Path

from sqlalchemy import Engine
from sqlmodel import Session, col, select

from kosply.db import models as m

HEADER = [
    "id",
    "company",
    "area",
    "role",
    "fit",
    "status",
    "mode",
    "applied_at",
    "last_email",
    "url",
]


def status_rows(engine: Engine) -> list[list[str]]:
    with Session(engine) as s:
        rows = s.exec(
            select(m.Application, m.Job, m.Company, m.JobAnalysis)
            .join(m.Job, col(m.Job.id) == m.Application.job_id)
            .join(m.Company, col(m.Company.id) == m.Job.company_id)
            .outerjoin(m.JobAnalysis, col(m.JobAnalysis.job_id) == m.Job.id)
            .order_by(col(m.Application.id).desc())
        ).all()
        out: list[list[str]] = []
        for app, job, company, a in rows:
            last = s.exec(
                select(m.InboxEmail)
                .where(m.InboxEmail.application_id == app.id)
                .order_by(col(m.InboxEmail.received_at).desc())
            ).first()
            out.append(
                [
                    str(app.id),
                    company.name,
                    company.area,
                    job.title,
                    "" if a is None or a.fit_score is None else str(a.fit_score),
                    app.status.value,
                    app.mode or "",
                    app.applied_at.strftime("%Y-%m-%d %H:%M") if app.applied_at else "",
                    f"{last.category}: {last.subject}" if last else "",
                    job.url,
                ]
            )
    return out


def status_counts(engine: Engine) -> dict[str, int]:
    counts: dict[str, int] = {}
    for row in status_rows(engine):
        counts[row[5]] = counts.get(row[5], 0) + 1
    return counts


def sync_to_sheet(
    engine: Engine, sheet_id: str, token_file: Path, tab: str = "Applications"
) -> int:
    import gspread

    from kosply.inbox.gmail_client import load_credentials

    gc = gspread.authorize(load_credentials(token_file))
    sh = gc.open_by_key(sheet_id)
    try:
        ws = sh.worksheet(tab)
    except gspread.WorksheetNotFound:
        ws = sh.add_worksheet(title=tab, rows=1000, cols=len(HEADER))
    rows = status_rows(engine)
    ws.clear()
    ws.update([HEADER, *rows], "A1")
    return len(rows)
