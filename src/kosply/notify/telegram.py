"""Telegram Bot API over httpx: messages, documents, inline buttons and updates."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import httpx

BASE = "https://api.telegram.org/bot{token}/{method}"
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


class TelegramError(RuntimeError):
    pass


class TelegramAPI:
    def __init__(self, token: str, *, transport: httpx.AsyncBaseTransport | None = None) -> None:
        self._token = token
        self._client = httpx.AsyncClient(timeout=40, transport=transport)

    async def __aenter__(self) -> TelegramAPI:
        return self

    async def __aexit__(self, *exc: object) -> None:
        await self._client.aclose()

    async def call(self, method: str, **payload: Any) -> Any:
        resp = await self._client.post(BASE.format(token=self._token, method=method), json=payload)
        data = resp.json()
        if not data.get("ok"):
            raise TelegramError(f"{method}: {data.get('description', resp.status_code)}")
        return data["result"]

    async def send_text(
        self, chat_id: str, text: str, reply_markup: dict[str, Any] | None = None
    ) -> None:
        chunks = split_message(text)
        for i, chunk in enumerate(chunks):
            payload: dict[str, Any] = {
                "chat_id": chat_id,
                "text": chunk,
                "parse_mode": "HTML",
                "disable_web_page_preview": True,
            }
            if reply_markup and i == len(chunks) - 1:
                payload["reply_markup"] = reply_markup
            await self.call("sendMessage", **payload)

    async def send_document(self, chat_id: str, path: Path, caption: str = "") -> None:
        url = BASE.format(token=self._token, method="sendDocument")
        with path.open("rb") as fh:
            resp = await self._client.post(
                url,
                data={"chat_id": chat_id, "caption": caption[:1000], "parse_mode": "HTML"},
                files={"document": (path.name, fh, "application/pdf")},
            )
        if not resp.json().get("ok"):
            raise TelegramError(f"sendDocument: {resp.text[:200]}")

    async def get_updates(self, offset: int | None, long_poll: int = 0) -> list[dict[str, Any]]:
        payload: dict[str, Any] = {"timeout": long_poll, "allowed_updates": ["callback_query"]}
        if offset is not None:
            payload["offset"] = offset
        result: list[dict[str, Any]] = await self.call("getUpdates", **payload)
        return result


async def send_message(
    token: str,
    chat_id: str,
    text: str,
    *,
    transport: httpx.AsyncBaseTransport | None = None,
) -> None:
    async with TelegramAPI(token, transport=transport) as api:
        await api.send_text(chat_id, text)
