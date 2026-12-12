"""Send plain Telegram messages through the Bot API."""

from __future__ import annotations

import httpx

API = "https://api.telegram.org/bot{token}/sendMessage"
MAX_LEN = 4000  # Telegram's limit is 4096


def split_message(text: str, limit: int = MAX_LEN) -> list[str]:
    """Split on blank lines so no chunk exceeds `limit`."""
    chunks: list[str] = []
    current = ""
    for block in text.split("\n\n"):
        candidate = f"{current}\n\n{block}" if current else block
        if len(candidate) <= limit:
            current = candidate
            continue
        if current:
            chunks.append(current)
        while len(block) > limit:
            chunks.append(block[:limit])
            block = block[limit:]
        current = block
    if current:
        chunks.append(current)
    return chunks


async def send_message(
    token: str,
    chat_id: str,
    text: str,
    *,
    transport: httpx.AsyncBaseTransport | None = None,
) -> None:
    async with httpx.AsyncClient(timeout=20, transport=transport) as client:
        for chunk in split_message(text):
            resp = await client.post(
                API.format(token=token),
                json={
                    "chat_id": chat_id,
                    "text": chunk,
                    "parse_mode": "HTML",
                    "disable_web_page_preview": True,
                },
            )
            resp.raise_for_status()
