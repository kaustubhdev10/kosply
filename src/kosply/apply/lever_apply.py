"""Lever hosted application form (jobs.lever.co/<company>/<id>/apply)."""

from __future__ import annotations

import re

from kosply.apply.browser import FormApplier, FormSpec
from kosply.profile import AnswerBank, MasterProfile


def _form_url(job_url: str) -> str:
    url = job_url.split("?")[0].rstrip("/")
    return url if url.endswith("/apply") else f"{url}/apply"


LEVER = FormSpec(
    apply_url=_form_url,
    fields={
        "input[name='name']": "name",
        "input[name='email']": "email",
        "input[name='phone']": "phone",
        "input[name='location']": "location",
        "input[name='urls[LinkedIn]']": "linkedin",
        "input[name='urls[GitHub]']": "github",
        "input[name='urls[Portfolio]']": "portfolio",
    },
    resume_input="input[name='resume'], input[type='file']",
    question=".application-question.custom-question, li.application-question",
    question_label=".application-label, .text",
    submit="#btn-submit, button[type='submit']",
    success=re.compile(r"application submitted|thanks for applying|thank you for applying", re.I),
)


def lever_applier(profile: MasterProfile, bank: AnswerBank) -> FormApplier:
    return FormApplier(LEVER, profile, bank)
