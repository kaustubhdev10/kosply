"""Optional WhatsApp notifications via the Meta WhatsApp Cloud API.

Free-form text only reaches a number that messaged your business number in the
last 24 hours; outside that window Meta requires an approved template.
"""

from __future__ import annotations

import httpx

API = "https://graph.facebook.com/v21.0/{phone_id}/messages"


async def send_whatsapp(
    token: str,
    phone_number_id: str,
    to: str,
    text: str,
    *,
    transport: httpx.AsyncBaseTransport | None = None,
) -> None:
    async with httpx.AsyncClient(timeout=20, transport=transport) as client:
        resp = await client.post(
            API.format(phone_id=phone_number_id),
            headers={"Authorization": f"Bearer {token}"},
            json={
                "messaging_product": "whatsapp",
                "to": to,
                "type": "text",
                "text": {"body": text[:4000]},
            },
        )
        resp.raise_for_status()
