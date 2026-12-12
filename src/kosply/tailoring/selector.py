"""Rank profile content by relevance to a parsed JD. Selection only: no text changes."""

from __future__ import annotations

import re

from pydantic import BaseModel

from kosply.analysis.jd_parser import ParsedJD
from kosply.profile import Bullet, MasterProfile, skill_matches

_WORD = re.compile(r"[a-z][a-z0-9+#.]{2,}")
_STOP = {"and", "the", "for", "with", "using", "engineer", "software", "intern", "role"}


class SelectedExperience(BaseModel):
    id: str
    bullets: list[Bullet]


class SelectedProject(BaseModel):
    id: str
    bullets: list[Bullet]


class Selection(BaseModel):
    experience: list[SelectedExperience]
    projects: list[SelectedProject]
    skills: dict[str, list[str]]  # group -> skills, JD matches first; groups reordered


def bullet_score(b: Bullet, jd: ParsedJD) -> float:
    score = 0.0
    for s in b.skills:
        if any(skill_matches(m, s) for m in jd.must_have_skills):
            score += 2
        elif any(skill_matches(n, s) for n in jd.nice_to_have_skills):
            score += 1
    title_words = set(_WORD.findall(jd.title.lower())) - _STOP
    score += 0.5 * len(title_words & set(_WORD.findall(b.text.lower())))
    score += 0.25 * bool(b.metrics)
    return score


def _jd_match(skill: str, jd: ParsedJD) -> bool:
    return any(skill_matches(j, skill) for j in jd.must_have_skills + jd.nice_to_have_skills)


def select(
    profile: MasterProfile,
    jd: ParsedJD,
    *,
    max_projects: int = 3,
    max_bullets: int = 3,
    max_exp_bullets: int = 4,
) -> Selection:
    def top(bullets: list[Bullet], n: int) -> list[Bullet]:
        return sorted(bullets, key=lambda b: -bullet_score(b, jd))[:n]

    experience = [
        SelectedExperience(id=e.id, bullets=top(e.bullets, max_exp_bullets))
        for e in profile.experience
    ]
    ranked = sorted(profile.projects, key=lambda p: -sum(bullet_score(b, jd) for b in p.bullets))
    projects = [
        SelectedProject(id=p.id, bullets=top(p.bullets, max_bullets)) for p in ranked[:max_projects]
    ]
    groups = {
        g: sorted(items, key=lambda s: not _jd_match(s, jd)) for g, items in profile.skills.items()
    }
    order = sorted(groups, key=lambda g: -sum(_jd_match(s, jd) for s in groups[g]))
    return Selection(experience=experience, projects=projects, skills={g: groups[g] for g in order})
