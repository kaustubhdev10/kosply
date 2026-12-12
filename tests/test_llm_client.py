from __future__ import annotations

import json
from typing import Any

import httpx
import pytest
import respx
from pydantic import BaseModel

from kosply.llm.client import GEMINI_API, GeminiClient, LLMError, RateLimiter

URL = GEMINI_API.format(model="test-model")


class Out(BaseModel):
    title: str
    years: int


def ok(text: str) -> dict[str, Any]:
    return {"candidates": [{"content": {"parts": [{"text": text}]}, "finishReason": "STOP"}]}


@pytest.fixture
async def llm() -> Any:
    async with GeminiClient("k", "test-model", rpm=0, backoff_base=0) as c:
        yield c


async def test_generate_json_and_request_shape(llm: GeminiClient) -> None:
    with respx.mock as router:
        route = router.post(URL).respond(json=ok('{"title": "SDE-1", "years": 1}'))
        out = await llm.generate_json("parse", Out, system="be strict")
    assert out == Out(title="SDE-1", years=1)
    req = route.calls.last.request
    assert req.headers["x-goog-api-key"] == "k"
    body = json.loads(req.content)
    assert body["generationConfig"]["responseMimeType"] == "application/json"
    assert body["systemInstruction"]["parts"][0]["text"] == "be strict"


async def test_retries_then_succeeds(llm: GeminiClient) -> None:
    with respx.mock as router:
        route = router.post(URL).mock(
            side_effect=[
                httpx.Response(429, headers={"retry-after": "0"}),
                httpx.ConnectError("boom"),
                httpx.Response(200, json=ok("hello")),
            ]
        )
        assert await llm.generate_text("hi") == "hello"
    assert route.call_count == 3


async def test_non_retryable_error(llm: GeminiClient) -> None:
    with respx.mock as router:
        route = router.post(URL).respond(400, json={"error": "bad"})
        with pytest.raises(LLMError, match="400"):
            await llm.generate_text("hi")
    assert route.call_count == 1


async def test_gives_up_after_max_retries() -> None:
    async with GeminiClient("k", "test-model", rpm=0, max_retries=2, backoff_base=0) as c:
        with respx.mock as router:
            route = router.post(URL).respond(503)
            with pytest.raises(LLMError, match="503"):
                await c.generate_text("hi")
    assert route.call_count == 3


async def test_schema_mismatch_and_blocked(llm: GeminiClient) -> None:
    with respx.mock as router:
        router.post(URL).respond(json=ok('{"title": "x"}'))
        with pytest.raises(LLMError, match="Out"):
            await llm.generate_json("p", Out)
    with respx.mock as router:
        router.post(URL).respond(json={"promptFeedback": {"blockReason": "SAFETY"}})
        with pytest.raises(LLMError, match="SAFETY"):
            await llm.generate_text("p")


async def test_rate_limiter_blocks_when_full(monkeypatch: pytest.MonkeyPatch) -> None:
    slept: list[float] = []
    clock = [1000.0]

    async def fake_sleep(s: float) -> None:
        slept.append(s)
        clock[0] += s

    monkeypatch.setattr("kosply.llm.client.time.monotonic", lambda: clock[0])
    monkeypatch.setattr("kosply.llm.client.asyncio.sleep", fake_sleep)
    rl = RateLimiter(2)
    for _ in range(3):
        await rl.acquire()
    assert slept == [60.0]
