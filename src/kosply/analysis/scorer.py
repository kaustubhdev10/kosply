"""Deterministic fit score (0-100) from a parsed JD and the master profile.

| Component                     | Weight |
| must-have skill coverage      | 45     |
| nice-to-have skill coverage   | 15     |
| domain match                  | 15     |
| project relevance             | 15     |
| eligibility and location      | 10     |
"""

from __future__ import annotations

from collections.abc import Sequence

from pydantic import BaseModel

from kosply.analysis.jd_parser import ParsedJD
from kosply.config import SearchSettings
from kosply.profile import MasterProfile, skill_matches

SCORER_VERSION = "scorer-v1"


class FitScore(BaseModel):
    score: int
    components: dict[str, float]
    strengths: list[str]
    gaps: list[str]


def _covered(wanted: Sequence[str], have: Sequence[str]) -> tuple[list[str], list[str]]:
    hit = [w for w in wanted if any(skill_matches(w, h) for h in have)]
    miss = [w for w in wanted if w not in hit]
    return hit, miss


def score_fit(parsed: ParsedJD, profile: MasterProfile, search: SearchSettings) -> FitScore:
    skills = profile.all_skills()
    must_hit, must_miss = _covered(parsed.must_have_skills, skills)
    nice_hit, _ = _covered(parsed.nice_to_have_skills, skills)

    must = len(must_hit) / len(parsed.must_have_skills) if parsed.must_have_skills else 0.7
    nice = len(nice_hit) / len(parsed.nice_to_have_skills) if parsed.nice_to_have_skills else 0.5

    domains = set(parsed.domains) - {"other"}
    domain = 1.0 if domains & set(search.target_domains) else (0.5 if not domains else 0.0)

    jd_skills = parsed.must_have_skills + parsed.nice_to_have_skills
    relevant = [
        p.name
        for p in profile.projects
        if any(skill_matches(js, s) for b in p.bullets for s in b.skills for js in jd_skills)
    ]
    project = min(len(relevant) / 2, 1.0)

    elig = 1.0
    grad = profile.graduation_year()
    if parsed.eligible_batches and grad not in parsed.eligible_batches:
        elig -= 0.6
    loc = (parsed.location or "").lower()
    if loc and parsed.work_mode != "remote" and not any(c in loc for c in search.locations):
        elig -= 0.4

    components = {
        "must_have": round(45 * must, 1),
        "nice_to_have": round(15 * nice, 1),
        "domain": round(15 * domain, 1),
        "projects": round(15 * project, 1),
        "eligibility": round(10 * max(elig, 0.0), 1),
    }
    strengths = [f"has {s}" for s in must_hit[:5]] + [
        f"relevant project: {n}" for n in relevant[:2]
    ]
    gaps = [f"missing {s}" for s in must_miss[:5]]
    return FitScore(
        score=round(sum(components.values())),
        components=components,
        strengths=strengths,
        gaps=gaps,
    )
