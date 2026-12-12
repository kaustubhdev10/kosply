"""Playwright form filling shared by the auto and assisted appliers.

Never solves CAPTCHAs, never types passwords, never creates accounts: when any of
those appear, the applier returns `needs_user` and the job goes to assisted mode.
"""

from __future__ import annotations

import contextlib
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from loguru import logger
from playwright.async_api import Locator, Page

from kosply.apply.base import ApplyRequest, ApplyResult, Outcome
from kosply.profile import AnswerBank, MasterProfile
from kosply.tailoring.answers import answer_question

CAPTCHA = (
    "iframe[src*='recaptcha'], iframe[src*='hcaptcha'], iframe[src*='turnstile'], "
    ".g-recaptcha, .h-captcha, .cf-turnstile, iframe[title*='captcha' i]"
)
LOGIN = "input[type='password']"


@dataclass(frozen=True)
class FormSpec:
    apply_url: Callable[[str], str]
    fields: dict[str, str]  # css selector -> profile value key
    resume_input: str
    question: str  # css selector for one custom-question block
    submit: str
    success: re.Pattern[str]
    question_label: str = "label"
    extra_wait_ms: int = 500
    skip_labels: tuple[str, ...] = field(default=("resume", "cv", "cover letter", "attach"))


def profile_values(p: MasterProfile) -> dict[str, str]:
    parts = p.personal.name.split()
    return {
        "name": p.personal.name,
        "first_name": parts[0],
        "last_name": parts[-1] if len(parts) > 1 else "",
        "email": p.personal.email,
        "phone": p.personal.phone,
        "location": p.personal.location,
        "linkedin": p.personal.links.linkedin,
        "github": p.personal.links.github,
        "portfolio": p.personal.links.portfolio,
    }


async def has_blocker(page: Page) -> str | None:
    if await page.locator(CAPTCHA).count():
        return "captcha present"
    if await page.locator(LOGIN).count():
        return "login required"
    return None


async def _fill_control(control: Locator, answer: str) -> bool:
    tag = await control.evaluate("e => e.tagName.toLowerCase()")
    kind = (await control.get_attribute("type") or "").lower()
    if tag == "select":
        try:
            await control.select_option(label=answer)
            return True
        except Exception:
            options = await control.locator("option").all_inner_texts()
            match = next((o for o in options if answer.lower() in o.lower()), None)
            if match is None:
                return False
            await control.select_option(label=match)
            return True
    if kind in {"radio", "checkbox", "file", "hidden", "submit"}:
        return False
    await control.fill(answer)
    return True


async def fill_questions(
    page: Page,
    spec_question: str,
    label_sel: str,
    profile: MasterProfile,
    bank: AnswerBank,
    skip: tuple[str, ...],
) -> tuple[dict[str, str], list[str]]:
    answers: dict[str, str] = {}
    unanswered: list[str] = []
    for block in await page.locator(spec_question).all():
        labels = block.locator(label_sel)
        if not await labels.count():
            continue
        label = " ".join((await labels.first.inner_text()).split())
        if not label or any(w in label.lower() for w in skip):
            continue
        control = block.locator("input, textarea, select").first
        if not await control.count():
            continue
        required = "*" in label or await control.get_attribute("required") is not None
        current = ""
        with contextlib.suppress(Exception):
            current = await control.input_value()
        if current:
            continue
        answer = answer_question(label.rstrip("* "), bank, profile)
        if answer is not None and await _fill_control(control, answer):
            answers[label] = answer
        elif required:
            unanswered.append(label)
    return answers, unanswered


class FormApplier:
    """Auto applier driven by a FormSpec. Use as `async with`."""

    def __init__(
        self,
        spec: FormSpec,
        profile: MasterProfile,
        bank: AnswerBank,
        *,
        headless: bool = True,
    ) -> None:
        self.spec, self.profile, self.bank, self.headless = spec, profile, bank, headless

    async def apply(self, req: ApplyRequest, *, dry_run: bool) -> ApplyResult:
        from playwright.async_api import async_playwright

        async with async_playwright() as pw:
            browser = await pw.chromium.launch(headless=self.headless)
            try:
                page = await browser.new_page()
                return await self.run(page, req, dry_run=dry_run)
            finally:
                await browser.close()

    async def run(self, page: Page, req: ApplyRequest, *, dry_run: bool) -> ApplyResult:
        spec = self.spec
        await page.goto(spec.apply_url(req.job_url), wait_until="domcontentloaded")
        await page.wait_for_timeout(spec.extra_wait_ms)
        if blocker := await has_blocker(page):
            return ApplyResult(Outcome.needs_user, note=blocker)

        values = profile_values(self.profile)
        filled: dict[str, str] = {}
        for selector, key in spec.fields.items():
            loc = page.locator(selector)
            if await loc.count() and values.get(key):
                await loc.first.fill(values[key])
                filled[key] = values[key]
        upload = page.locator(spec.resume_input)
        if not await upload.count():
            return ApplyResult(Outcome.needs_user, answers=filled, note="resume upload not found")
        await upload.first.set_input_files(str(req.resume_pdf))

        answers, unanswered = await fill_questions(
            page, spec.question, spec.question_label, self.profile, self.bank, spec.skip_labels
        )
        answers = {**filled, **answers}
        shot = await _screenshot(page, req, "prefilled")
        if unanswered:
            return ApplyResult(
                Outcome.needs_user, shot, answers, unanswered, "questions need your answer"
            )
        if dry_run:
            return ApplyResult(Outcome.dry_run, shot, answers, note="DRY_RUN: not submitted")
        if blocker := await has_blocker(page):
            return ApplyResult(Outcome.needs_user, shot, answers, note=blocker)

        await page.locator(spec.submit).first.click()
        try:
            await page.get_by_text(spec.success).first.wait_for(timeout=20_000)
        except Exception:
            blocker = await has_blocker(page)
            shot = await _screenshot(page, req, "after-submit")
            if blocker:
                return ApplyResult(Outcome.needs_user, shot, answers, note=blocker)
            return ApplyResult(Outcome.failed, shot, answers, note="no confirmation seen")
        shot = await _screenshot(page, req, "confirmation")
        logger.info("submitted application {}", req.application_id)
        return ApplyResult(Outcome.submitted, shot, answers)


async def _screenshot(page: Page, req: ApplyRequest, tag: str) -> str:
    req.screenshot_dir.mkdir(parents=True, exist_ok=True)
    path = Path(req.screenshot_dir) / f"app{req.application_id}_{tag}.png"
    await page.screenshot(path=str(path), full_page=True)
    return str(path)
