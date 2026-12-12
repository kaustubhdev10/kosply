"""Email notifications through the user's own Gmail account."""

from __future__ import annotations

from typing import Protocol


class MailSender(Protocol):
    async def send(self, to: str, subject: str, body: str) -> None: ...


async def send_email(sender: MailSender, to: str, subject: str, body: str) -> None:
    await sender.send(to, f"[Kosply] {subject}", body)
