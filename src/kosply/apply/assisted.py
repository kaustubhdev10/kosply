"""Assisted mode: open a visible browser, pre-fill what we can, and let the user finish.

Used for Workday, SuccessFactors, Taleo, Darwinbox, and anything with a login,
CAPTCHA or question Kosply cannot answer. Kosply never submits in this mode.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable

from kosply.apply.base import ApplyRequest, ApplyResult, Outcome
from kosply.apply.browser import _screenshot, fill_questions, profile_values
from kosply.apply.greenhouse_apply import GREENHOUSE
from kosply.apply.lever_apply import LEVER
from kosply.profile import AnswerBank, MasterProfile

Confirm = Callable[[str], Awaitable[bool]]
SPECS = {"greenhouse": GREENHOUSE, "lever": LEVER}


class AssistedApplier:
    def __init__(self, profile: MasterProfile, bank: AnswerBank, confirm: Confirm) -> None:
        self.profile, self.bank, self.confirm = profile, bank, confirm

    async def apply(self, req: ApplyRequest, *, dry_run: bool) -> ApplyResult:
        from playwright.async_api import async_playwright

        spec = SPECS.get(req.ats)
        url = spec.apply_url(req.job_url) if spec else req.job_url
        async with async_playwright() as pw:
            browser = await pw.chromium.launch(headless=False)
            page = await browser.new_page()
            await page.goto(url, wait_until="domcontentloaded")
            answers: dict[str, str] = {}
            unanswered: list[str] = []
            if spec:
                values = profile_values(self.profile)
                for selector, key in spec.fields.items():
                    loc = page.locator(selector)
                    if await loc.count() and values.get(key):
                        await loc.first.fill(values[key])
                        answers[key] = values[key]
                upload = page.locator(spec.resume_input)
                if await upload.count():
                    await upload.first.set_input_files(str(req.resume_pdf))
                extra, unanswered = await fill_questions(
                    page,
                    spec.question,
                    spec.question_label,
                    self.profile,
                    self.bank,
                    spec.skip_labels,
                )
                answers.update(extra)
            shot = await _screenshot(page, req, "assisted")
            note = (
                f"Browser open for {req.company}: {req.title}.\n"
                f"Resume: {req.resume_pdf}\n"
                + (f"Needs your answer: {'; '.join(unanswered)}\n" if unanswered else "")
                + ("DRY RUN: review only, do NOT submit.\n" if dry_run else "")
                + "Finish in the browser (log in / CAPTCHA / submit yourself), then close it."
            )
            submitted = await self.confirm(note)
            if browser.is_connected():
                await browser.close()
        if dry_run:
            return ApplyResult(Outcome.dry_run, shot, answers, unanswered, "assisted dry run")
        if submitted:
            return ApplyResult(Outcome.submitted, shot, answers, unanswered, "submitted by user")
        return ApplyResult(Outcome.needs_user, shot, answers, unanswered, "not submitted")
