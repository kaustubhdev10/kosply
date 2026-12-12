"""Fan-out notifier: Telegram, email and (optional) WhatsApp. Failures are logged, not raised."""

from __future__ import annotations

import html
from dataclasses import dataclass

from loguru import logger

from kosply.notify.email import MailSender, send_email
from kosply.notify.telegram import send_message
from kosply.notify.whatsapp import send_whatsapp


@dataclass
class Notifier:
    telegram_token: str | None = None
    telegram_chat_id: str | None = None
    mail: MailSender | None = None
    email_to: str | None = None
    whatsapp_token: str | None = None
    whatsapp_phone_id: str | None = None
    whatsapp_to: str | None = None

    async def notify(self, subject: str, body: str) -> list[str]:
        """Send to every configured channel. Returns the channels that succeeded."""
        sent: list[str] = []
        if self.telegram_token and self.telegram_chat_id:
            try:
                text = f"<b>{html.escape(subject)}</b>\n{html.escape(body)}"
                await send_message(self.telegram_token, self.telegram_chat_id, text)
                sent.append("telegram")
            except Exception as e:
                logger.warning("telegram notify failed: {}", e)
        if self.mail and self.email_to:
            try:
                await send_email(self.mail, self.email_to, subject, body)
                sent.append("email")
            except Exception as e:
                logger.warning("email notify failed: {}", e)
        if self.whatsapp_token and self.whatsapp_phone_id and self.whatsapp_to:
            try:
                await send_whatsapp(
                    self.whatsapp_token,
                    self.whatsapp_phone_id,
                    self.whatsapp_to,
                    f"{subject}\n{body}",
                )
                sent.append("whatsapp")
            except Exception as e:
                logger.warning("whatsapp notify failed: {}", e)
        if not sent:
            logger.info("notification (no channel configured): {} | {}", subject, body)
        return sent
