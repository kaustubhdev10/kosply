from __future__ import annotations

import json
from datetime import timedelta
from typing import Any

import httpx
import respx
from sqlalchemy import Engine
from sqlmodel import Session, select

from kosply.approval.telegram_bot import (
    collect_approval_cards,
    expire_stale,
    process_updates,
    send_approval_requests,
)
from kosply.db import models as m
from kosply.db.models import utcnow
from kosply.notify import Notifier
from kosply.notify.telegram import TelegramAPI

from .conftest import seed_application

TG = "https://api.telegram.org/botT"


def tap(update_id: int, data: str, chat: int = 42) -> dict[str, Any]:
    return {
        "update_id": update_id,
        "callback_query": {"id": f"cb{update_id}", "data": data, "message": {"chat": {"id": chat}}},
    }


async def test_cards_sent_once(engine: Engine) -> None:
    app_id = seed_application(engine, status="shortlisted")
    cards = collect_approval_cards(engine)
    assert cards[0].application_id == app_id and "fit <b>80</b>" in cards[0].text
    assert cards[0].pdf_path is None  # file does not exist
    with respx.mock as router:
        send = router.post(f"{TG}/sendMessage").respond(json={"ok": True, "result": {}})
        async with TelegramAPI("T") as api:
            assert await send_approval_requests(engine, api, "42") == 1
            assert await send_approval_requests(engine, api, "42") == 0
    body = json.loads(send.calls.last.request.content)
    buttons = body["reply_markup"]["inline_keyboard"][0]
    assert buttons[0]["callback_data"] == f"approve:{app_id}"


async def test_process_updates(engine: Engine) -> None:
    a1 = seed_application(engine, status="shortlisted")
    a2 = seed_application(engine, company="B", status="shortlisted")
    a3 = seed_application(engine, company="C", status="shortlisted")
    updates = [tap(10, f"approve:{a1}"), tap(11, f"skip:{a2}"), tap(12, f"approve:{a3}", chat=7)]
    with respx.mock as router:
        get = router.post(f"{TG}/getUpdates").mock(
            side_effect=[
                httpx.Response(200, json={"ok": True, "result": updates}),
                httpx.Response(200, json={"ok": True, "result": []}),
            ]
        )
        router.post(f"{TG}/answerCallbackQuery").respond(json={"ok": True, "result": True})
        async with TelegramAPI("T") as api:
            assert await process_updates(engine, api, "42") == 2
            await process_updates(engine, api, "42")
    assert json.loads(get.calls.last.request.content)["offset"] == 13
    with Session(engine) as s:
        status = {a.id: a.status for a in s.exec(select(m.Application)).all()}
    assert status[a1] == m.ApplicationStatus.approved
    assert status[a2] == m.ApplicationStatus.skipped
    assert status[a3] == m.ApplicationStatus.shortlisted  # wrong chat ignored


def test_expire(engine: Engine) -> None:
    app_id = seed_application(engine, status="shortlisted")
    with Session(engine) as s:
        s.add(
            m.Event(
                entity="application",
                entity_id=app_id,
                type="approval_requested",
                created_at=utcnow() - timedelta(hours=49),
            )
        )
        s.commit()
    assert expire_stale(engine) == 1
    with Session(engine) as s:
        a = s.get(m.Application, app_id)
        assert a and a.status == m.ApplicationStatus.skipped


async def test_notifier_fans_out() -> None:
    class Mail:
        def __init__(self) -> None:
            self.sent: list[str] = []

        async def send(self, to: str, subject: str, body: str) -> None:
            self.sent.append(subject)

    mail = Mail()
    n = Notifier("T", "42", mail, "me@example.com", "W", "PID", "9199")
    with respx.mock as router:
        router.post(f"{TG}/sendMessage").respond(json={"ok": True, "result": {}})
        router.post("https://graph.facebook.com/v21.0/PID/messages").respond(500)
        assert await n.notify("Hi", "there") == ["telegram", "email"]
    assert mail.sent == ["[Kosply] Hi"]
