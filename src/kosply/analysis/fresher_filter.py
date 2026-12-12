"""Rule-based fresher filter. Runs before any LLM call.

`apply_rules` covers title, experience, location and red-flag rules on raw text.
`apply_parsed_rules` runs after the LLM parse: experience, domain, batch-year and red flags.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from kosply.config import SearchSettings

if TYPE_CHECKING:
    from kosply.analysis.jd_parser import ParsedJD

RULES_VERSION = "rules-v1"


@dataclass
class FilterResult:
    keep: bool
    reasons: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


def _kw(keyword: str) -> re.Pattern[str]:
    return re.compile(rf"(?<![a-z0-9]){re.escape(keyword.lower())}(?![a-z0-9])")


# "2+ years", "3-5 years", "2 to 4 yrs", "minimum 3 years", "at least 2 years"
_EXP = re.compile(
    r"(?P<lo>\d{1,2})(?:\.\d)?\s*(?:\+|(?:-|\u2013|to)\s*\d{1,2}(?:\.\d)?\s*\+?)?\s*(?:years?|yrs?)",
    re.I,
)
_EXP_CONTEXT = re.compile(r"experience|exp\b|industry|professional|relevant|working", re.I)

_RED_FLAGS = {
    "training fee": re.compile(r"training\s+(?:fee|charges?|cost)", re.I),
    "registration fee": re.compile(r"registration\s+(?:fee|charges?)", re.I),
    "pay to apply": re.compile(r"pay\s+to\s+apply|application\s+fee", re.I),
    "security deposit": re.compile(r"security\s+deposit|refundable\s+deposit", re.I),
    "long bond": re.compile(
        r"(?:service\s+)?bond\s+(?:of|for)\s+(?:[2-9]|\d{2})\s*(?:years?|yrs?)", re.I
    ),
}

_REMOTE = re.compile(r"\bremote\b|work from home|\bwfh\b|anywhere in india", re.I)


def min_experience_years(text: str) -> int | None:
    """Smallest 'N years' requirement that appears in an experience context."""
    found: list[int] = []
    for match in _EXP.finditer(text):
        window = text[max(0, match.start() - 60) : match.end() + 60]
        if _EXP_CONTEXT.search(window):
            found.append(int(match.group("lo")))
    return min(found) if found else None


def apply_rules(
    title: str, description: str, location: str | None, search: SearchSettings
) -> FilterResult:
    result = FilterResult(keep=True)
    t = title.lower()

    for kw in search.exclude_title_keywords:
        if _kw(kw).search(t):
            result.reasons.append(f"title contains excluded keyword '{kw}'")
            break

    if search.include_title_keywords and not any(
        _kw(kw).search(t) for kw in search.include_title_keywords
    ):
        result.reasons.append("title matches no target role keyword")

    years = min_experience_years(f"{title}\n{description}")
    if years is not None and years > search.max_experience_years:
        result.reasons.append(
            f"requires {years}+ years experience (max {search.max_experience_years})"
        )

    loc = (location or "").lower()
    is_remote = bool(_REMOTE.search(loc))
    if loc and not is_remote and not any(city in loc for city in search.locations):
        result.reasons.append(f"location '{location}' not in target cities")
    if is_remote and "remote" not in search.work_modes:
        result.reasons.append("remote roles not wanted")

    for name, pattern in _RED_FLAGS.items():
        if pattern.search(description):
            result.warnings.append(f"red flag: {name}")
            result.reasons.append(f"red flag: {name}")

    result.keep = not result.reasons
    return result


def apply_parsed_rules(
    parsed: ParsedJD, search: SearchSettings, graduation_year: int | None
) -> FilterResult:
    result = FilterResult(keep=True)
    lo = parsed.experience_min_years
    if lo is not None and lo > search.max_experience_years:
        result.reasons.append(
            f"requires {lo:g}+ years experience (max {search.max_experience_years})"
        )
    if parsed.seniority in {"mid", "senior"}:
        result.reasons.append(f"seniority is {parsed.seniority}")
    domains = [d for d in parsed.domains if d != "other"]
    if parsed.domains and not set(domains) & set(search.target_domains):
        result.reasons.append(f"domains {parsed.domains} not targeted")
    if parsed.eligible_batches and graduation_year not in parsed.eligible_batches:
        result.reasons.append(
            f"open to batches {parsed.eligible_batches}, you graduate in {graduation_year}"
        )
    if parsed.work_mode != "unknown" and parsed.work_mode not in search.work_modes:
        result.reasons.append(f"work mode {parsed.work_mode} not wanted")
    for flag in parsed.red_flags:
        result.warnings.append(f"red flag: {flag}")
        result.reasons.append(f"red flag: {flag}")
    result.keep = not result.reasons
    return result
