"""Gmail access: OAuth (installed-app flow), listing new messages, sending mail.

The Google client library is synchronous; calls run in a worker thread.
"""

from __future__ import annotations

import asyncio
import base64
from datetime import UTC, datetime
from email.message import EmailMessage
from email.utils import parseaddr, parsedate_to_datetime
from pathlib import Path
from typing import Any, Protocol

from pydantic import BaseModel

from kosply.discovery.base import html_to_text

SCOPES = [
    "https://www.googleapis.com/auth/gmail.readonly",
    "https://www.googleapis.com/auth/gmail.send",
    "https://www.googleapis.com/auth/spreadsheets",
]


class MailMessage(BaseModel):
    gmail_id: str
    from_addr: str
    from_name: str = ""
    subject: str
    received_at: datetime
    body: str = ""

    @property
    def domain(self) -> str:
        return self.from_addr.rpartition("@")[2].lower()


class MailSource(Protocol):
    async def list_messages(self, since: datetime) -> list[MailMessage]: ...


def run_oauth_flow(credentials_file: Path, token_file: Path) -> None:
    from google_auth_oauthlib.flow import InstalledAppFlow

    flow = InstalledAppFlow.from_client_secrets_file(str(credentials_file), SCOPES)
    creds = flow.run_local_server(port=0)
    token_file.parent.mkdir(parents=True, exist_ok=True)
    token_file.write_text(creds.to_json(), encoding="utf-8")


def load_credentials(token_file: Path) -> Any:
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials

    if not token_file.exists():
        raise FileNotFoundError(f"{token_file} missing; run `kosply auth google` first")
    creds = Credentials.from_authorized_user_file(  # type: ignore[no-untyped-call]
        str(token_file), SCOPES
    )
    if creds.expired and creds.refresh_token:
        creds.refresh(Request())
        token_file.write_text(creds.to_json(), encoding="utf-8")
    return creds


def _header(headers: list[dict[str, str]], name: str) -> str:
    return next((h["value"] for h in headers if h["name"].lower() == name.lower()), "")


def _body(payload: dict[str, Any]) -> str:
    """Prefer text/plain, fall back to stripped text/html."""
    plain: list[str] = []
    html: list[str] = []

    def walk(part: dict[str, Any]) -> None:
        data = (part.get("body") or {}).get("data")
        mime = part.get("mimeType", "")
        if data:
            text = base64.urlsafe_b64decode(data + "==").decode("utf-8", "replace")
            (plain if mime == "text/plain" else html if mime == "text/html" else plain).append(text)
        for p in part.get("parts") or []:
            walk(p)

    walk(payload)
    return "\n".join(plain) if plain else html_to_text("\n".join(html))


def parse_message(raw: dict[str, Any]) -> MailMessage:
    headers = raw["payload"].get("headers", [])
    name, addr = parseaddr(_header(headers, "From"))
    date_hdr = _header(headers, "Date")
    try:
        received = parsedate_to_datetime(date_hdr)
    except (TypeError, ValueError):
        received = datetime.fromtimestamp(int(raw.get("internalDate", "0")) / 1000, UTC)
    if received.tzinfo is None:
        received = received.replace(tzinfo=UTC)
    return MailMessage(
        gmail_id=raw["id"],
        from_addr=addr.lower(),
        from_name=name,
        subject=_header(headers, "Subject"),
        received_at=received,
        body=_body(raw["payload"])[:20_000],
    )


class GmailClient:
    def __init__(self, token_file: Path) -> None:
        from googleapiclient.discovery import build

        self._svc = build(
            "gmail", "v1", credentials=load_credentials(token_file), cache_discovery=False
        )

    def _list(self, since: datetime) -> list[MailMessage]:
        q = f"after:{int(since.timestamp())} -in:sent -in:chats"
        users = self._svc.users()
        ids: list[str] = []
        token = None
        while True:
            resp = (
                users.messages().list(userId="me", q=q, pageToken=token, maxResults=100).execute()
            )
            ids += [m["id"] for m in resp.get("messages", [])]
            token = resp.get("nextPageToken")
            if not token or len(ids) >= 500:
                break
        return [
            parse_message(users.messages().get(userId="me", id=i, format="full").execute())
            for i in ids
        ]

    async def list_messages(self, since: datetime) -> list[MailMessage]:
        return await asyncio.to_thread(self._list, since)

    def _send(self, to: str, subject: str, body: str) -> None:
        msg = EmailMessage()
        msg["To"], msg["From"], msg["Subject"] = to, "me", subject
        msg.set_content(body)
        raw = base64.urlsafe_b64encode(msg.as_bytes()).decode()
        self._svc.users().messages().send(userId="me", body={"raw": raw}).execute()

    async def send(self, to: str, subject: str, body: str) -> None:
        await asyncio.to_thread(self._send, to, subject, body)
