"""Provider-agnostic LLM client, with a Gemini implementation over the REST API.

Callers depend on `LLMClient` only. `GeminiClient` adds client-side rate limiting
(the free tier is a few requests per minute) and retries on 429/5xx/network errors.
"""

from __future__ import annotations

import asyncio
import json
import random
import time
from pathlib import Path
from types import TracebackType
from typing import Any, Protocol, TypeVar

import httpx
from loguru import logger
from pydantic import BaseModel, ValidationError

T = TypeVar("T", bound=BaseModel)

GEMINI_API = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
DEFAULT_MODEL = "gemini-2.5-flash"
PROMPTS_DIR = Path(__file__).parent / "prompts"
_RETRYABLE = {408, 429, 500, 502, 503, 504}


class LLMError(RuntimeError):
    """The provider failed, refused, or returned output that does not fit the schema."""


class LLMClient(Protocol):
    async def generate_text(self, prompt: str, *, system: str | None = None) -> str: ...

    async def generate_json(
        self, prompt: str, schema: type[T], *, system: str | None = None
    ) -> T: ...


def load_prompt(name: str) -> str:
    """Read a versioned prompt from `llm/prompts/<name>.md`."""
    return (PROMPTS_DIR / f"{name}.md").read_text(encoding="utf-8")


def render_prompt(name: str, **values: object) -> str:
    """Fill `{key}` placeholders. Plain replace, so JSON braces in prompts are safe."""
    text = load_prompt(name)
    for key, value in values.items():
        text = text.replace("{" + key + "}", str(value))
    return text


class RateLimiter:
    """Allow at most `rpm` calls in any rolling 60-second window."""

    def __init__(self, rpm: int) -> None:
        self._rpm = rpm
        self._calls: list[float] = []
        self._lock = asyncio.Lock()

    async def acquire(self) -> None:
        if self._rpm <= 0:
            return
        async with self._lock:
            while True:
                now = time.monotonic()
                self._calls = [t for t in self._calls if now - t < 60]
                if len(self._calls) < self._rpm:
                    self._calls.append(now)
                    return
                await asyncio.sleep(60 - (now - self._calls[0]))


class GeminiClient:
    def __init__(
        self,
        api_key: str,
        model: str = DEFAULT_MODEL,
        *,
        rpm: int = 10,
        max_retries: int = 4,
        backoff_base: float = 2.0,
        timeout: float = 60.0,
        temperature: float = 0.2,
    ) -> None:
        self._model = model
        self._limiter = RateLimiter(rpm)
        self._max_retries = max_retries
        self._backoff_base = backoff_base
        self._temperature = temperature
        self._http = httpx.AsyncClient(
            timeout=timeout,
            headers={"x-goog-api-key": api_key, "content-type": "application/json"},
        )

    async def __aenter__(self) -> GeminiClient:
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        await self.aclose()

    async def aclose(self) -> None:
        await self._http.aclose()

    async def generate_text(self, prompt: str, *, system: str | None = None) -> str:
        return await self._generate(prompt, system=system, json_mode=False)

    async def generate_json(self, prompt: str, schema: type[T], *, system: str | None = None) -> T:
        raw = await self._generate(prompt, system=system, json_mode=True)
        try:
            return schema.model_validate(json.loads(raw))
        except (json.JSONDecodeError, ValidationError) as e:
            raise LLMError(f"output does not match {schema.__name__}: {e}") from e

    async def _generate(self, prompt: str, *, system: str | None, json_mode: bool) -> str:
        config: dict[str, Any] = {"temperature": self._temperature}
        if json_mode:
            config["responseMimeType"] = "application/json"
        body: dict[str, Any] = {
            "contents": [{"role": "user", "parts": [{"text": prompt}]}],
            "generationConfig": config,
        }
        if system:
            body["systemInstruction"] = {"parts": [{"text": system}]}
        return _extract_text(await self._post(body))

    async def _post(self, body: dict[str, Any]) -> dict[str, Any]:
        url = GEMINI_API.format(model=self._model)
        for attempt in range(self._max_retries + 1):
            await self._limiter.acquire()
            try:
                resp = await self._http.post(url, json=body)
            except httpx.TransportError as e:
                if attempt == self._max_retries:
                    raise LLMError(f"network error: {e}") from e
                await self._sleep(attempt, None)
                continue
            if resp.status_code == 200:
                data: dict[str, Any] = resp.json()
                return data
            if resp.status_code in _RETRYABLE and attempt < self._max_retries:
                logger.warning("Gemini {} (attempt {}), retrying", resp.status_code, attempt + 1)
                await self._sleep(attempt, resp.headers.get("retry-after"))
                continue
            raise LLMError(f"Gemini HTTP {resp.status_code}: {resp.text[:300]}")
        raise AssertionError("unreachable")

    async def _sleep(self, attempt: int, retry_after: str | None) -> None:
        try:
            delay = float(retry_after) if retry_after else -1.0
        except ValueError:
            delay = -1.0
        if delay < 0:
            delay = self._backoff_base * 2**attempt + random.uniform(0, 1)
        await asyncio.sleep(delay)


def _extract_text(data: dict[str, Any]) -> str:
    candidates = data.get("candidates") or []
    if not candidates:
        reason = (data.get("promptFeedback") or {}).get("blockReason", "no candidates")
        raise LLMError(f"Gemini returned no output: {reason}")
    cand = candidates[0]
    parts = (cand.get("content") or {}).get("parts") or []
    text = "".join(p.get("text", "") for p in parts)
    if not text:
        raise LLMError(f"Gemini returned empty output: {cand.get('finishReason', 'unknown')}")
    return text


def make_client() -> GeminiClient:
    """Build the configured client from `.env`."""
    from kosply.config import get_env

    env = get_env()
    if env.gemini_api_key is None:
        raise LLMError("GEMINI_API_KEY is not set")
    return GeminiClient(
        env.gemini_api_key.get_secret_value(),
        env.llm_model or DEFAULT_MODEL,
        rpm=env.llm_rpm,
    )
