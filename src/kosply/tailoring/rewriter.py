"""LLM rewrite of selected bullets. Output always goes through the guardrail."""

from __future__ import annotations

import json
from collections.abc import Sequence

from loguru import logger
from pydantic import BaseModel

from kosply.analysis.jd_parser import ParsedJD
from kosply.llm.client import LLMClient, LLMError, render_prompt
from kosply.profile import Bullet

PROMPT = "rewriter.v1"


class _Rewritten(BaseModel):
    id: str
    text: str


class _RewriteOut(BaseModel):
    bullets: list[_Rewritten]


async def rewrite_bullets(
    llm: LLMClient, jd: ParsedJD, bullets: Sequence[Bullet]
) -> dict[str, str]:
    """Return {bullet_id: new_text}. On any failure, returns {} (originals are used)."""
    if not bullets:
        return {}
    payload = [{"id": b.id, "text": b.text, "skills": b.skills} for b in bullets]
    prompt = render_prompt(
        PROMPT,
        title=jd.title,
        must=", ".join(jd.must_have_skills) or "none",
        nice=", ".join(jd.nice_to_have_skills) or "none",
        bullets=json.dumps(payload, ensure_ascii=False, indent=1),
    )
    try:
        out = await llm.generate_json(prompt, _RewriteOut)
    except LLMError as e:
        logger.warning("rewrite failed, keeping originals: {}", e)
        return {}
    ids = {b.id for b in bullets}
    return {r.id: r.text.strip() for r in out.bullets if r.id in ids and r.text.strip()}
