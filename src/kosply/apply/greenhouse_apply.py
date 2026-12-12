"""Greenhouse hosted application form."""

from __future__ import annotations

import re

from kosply.apply.browser import FormApplier, FormSpec
from kosply.profile import AnswerBank, MasterProfile


def _form_url(job_url: str) -> str:
    # Hosted boards render the form on the job page itself (#app anchor).
    return job_url.split("#")[0]


GREENHOUSE = FormSpec(
    apply_url=_form_url,
    fields={
        "#first_name": "first_name",
        "#last_name": "last_name",
        "#email": "email",
        "#phone": "phone",
        "input[autocomplete='custom-question-linkedin-profile'], input[id*='linkedin' i]": (
            "linkedin"
        ),
    },
    resume_input="input[type='file']#resume, #resume input[type='file'], input[type='file']",
    question=".field, .select, .text-input-wrapper, div[class*='question']",
    submit="#submit_app, button[type='submit']",
    success=re.compile(
        r"thank you for applying|application (?:has been )?(?:received|submitted)", re.I
    ),
)


def greenhouse_applier(profile: MasterProfile, bank: AnswerBank) -> FormApplier:
    return FormApplier(GREENHOUSE, profile, bank)
