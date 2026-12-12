from __future__ import annotations

from datetime import datetime, timedelta

import pytest
from sqlalchemy import Engine
from sqlmodel import Session, select

from kosply.db import models as m
from kosply.db.models import utcnow
from kosply.inbox.classifier import classify, classify_rules
from kosply.inbox.gmail_client import MailMessage, parse_message
from kosply.inbox.matcher import Candidate, company_key, is_relevant_sender, match
from kosply.inbox.poller import check_ack_timeouts, extract_leads, poll_inbox
from kosply.notify import Notifier

from .conftest import FakeLLM, seed_application

NOW = utcnow()


def msg(
    subject: str,
    body: str = "",
    sender: str = "no-reply@us.greenhouse-mail.io",
    when: datetime | None = None,
    gid: str = "g1",
) -> MailMessage:
    return MailMessage(
        gmail_id=gid, from_addr=sender, subject=subject, body=body, received_at=when or NOW
    )


@pytest.mark.parametrize(
    ("subject", "body", "expected"),
    [
        ("Thank you for applying to Acme", "", "acknowledgement"),
        (
            "Your application",
            "Thank you for applying. Unfortunately we will not be moving forward.",
            "rejection",
        ),
        ("Next steps", "Please complete the HackerRank coding test", "assessment_invite"),
        ("Interview with Acme", "", "interview_invite"),
        ("Newsletter", "Our product update", "other"),
    ],
)
def test_classify_rules(subject: str, body: str, expected: str) -> None:
    assert classify_rules(msg(subject, body)) == expected


async def test_classify_llm_fallback() -> None:
    assert await classify(msg("Hi", "hello"), FakeLLM({"category": "offer"})) == "offer"


def test_matcher() -> None:
    applied = NOW - timedelta(hours=2)
    a = Candidate(
        1, "Acme Technologies India Pvt Ltd", "https://acme.com/careers", "SDE 1", applied
    )
    b = Candidate(2, "Beta", "https://beta.io", "Data Analyst", applied)
    assert company_key(a.company) == "acme"
    hit = match(msg("Thank you for applying to Acme", "Role: SDE 1"), [a, b])
    assert hit is a
    assert match(msg("Thanks", "unrelated"), [a, b]) is None
    old = msg("Thank you for applying to Acme", when=applied - timedelta(days=2))
    assert match(old, [a]) is None
    assert is_relevant_sender("us.greenhouse-mail.io", set())
    assert is_relevant_sender("mail.acme.com", {"acme.com"})
    assert not is_relevant_sender("spam.com", {"acme.com"})


def test_parse_gmail_message() -> None:
    import base64

    body = base64.urlsafe_b64encode(b"Thank you for applying").decode().rstrip("=")
    raw = {
        "id": "x1",
        "internalDate": "0",
        "payload": {
            "mimeType": "multipart/alternative",
            "headers": [
                {"name": "From", "value": "Acme Talent <Jobs@Acme.com>"},
                {"name": "Subject", "value": "Application received"},
                {"name": "Date", "value": "Sat, 12 Dec 2026 10:00:00 +0530"},
            ],
            "parts": [{"mimeType": "text/plain", "body": {"data": body}}],
        },
    }
    m_ = parse_message(raw)
    assert (m_.from_addr, m_.from_name, m_.domain) == ("jobs@acme.com", "Acme Talent", "acme.com")
    assert m_.body == "Thank you for applying" and m_.received_at.tzinfo is not None


class FakeSource:
    def __init__(self, messages: list[MailMessage]) -> None:
        self.messages = messages

    async def list_messages(self, since: datetime) -> list[MailMessage]:
        return self.messages


async def test_poll_updates_status_and_collects_leads(engine: Engine) -> None:
    app_id = seed_application(
        engine,
        company="Acme",
        title="SDE 1",
        status="applied",
        applied_at=NOW - timedelta(hours=3),
    )
    source = FakeSource(
        [
            msg("Thank you for applying to Acme", "SDE 1", gid="a"),
            msg(
                "Acme Interview invitation",
                "Let's schedule an interview for SDE 1",
                gid="b",
                sender="talent@acme.com",
                when=NOW + timedelta(minutes=5),
            ),
            msg(
                "Your job alert: 5 new jobs",
                "Software Engineer - Foo\nhttps://x/1\nCooking",
                sender="jobalerts-noreply@linkedin.com",
                gid="c",
            ),
            msg("Random", "hi", sender="friend@gmail.com", gid="d"),
        ]
    )
    stats = await poll_inbox(engine, source, Notifier())
    assert (stats.relevant, stats.matched, stats.leads) == (2, 2, 1)
    with Session(engine) as s:
        app = s.get(m.Application, app_id)
        assert app and app.status == m.ApplicationStatus.interview
        assert len(s.exec(select(m.InboxEmail)).all()) == 2
    again = await poll_inbox(engine, source, Notifier())
    assert again.matched == 0  # already seen


def test_extract_leads() -> None:
    leads = extract_leads(msg("x", "Senior Chef\nML Engineer at Foo\nhtml tips\nSDE Intern"))
    assert leads == ["ML Engineer at Foo", "SDE Intern"]


async def test_ack_timeout(engine: Engine) -> None:
    old = seed_application(engine, status="applied", applied_at=NOW - timedelta(hours=60))
    seed_application(engine, company="B", status="applied", applied_at=NOW - timedelta(hours=1))
    assert await check_ack_timeouts(engine, 48, Notifier()) == 1
    with Session(engine) as s:
        a = s.get(m.Application, old)
        assert a and a.status == m.ApplicationStatus.no_ack_alert
    assert await check_ack_timeouts(engine, 48, Notifier()) == 0
