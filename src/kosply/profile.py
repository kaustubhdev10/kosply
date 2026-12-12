"""Master profile and answer bank: the only sources of facts about the user."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, ConfigDict, Field

from kosply.config import CONFIG_DIR


class _M(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Links(_M):
    github: str = ""
    linkedin: str = ""
    portfolio: str = ""


class Personal(_M):
    name: str
    email: str
    phone: str
    location: str
    links: Links = Field(default_factory=Links)


class Education(_M):
    degree: str
    institution: str
    start: int
    end: int
    cgpa: float | None = None
    coursework: list[str] = Field(default_factory=list)


class Bullet(_M):
    id: str
    text: str
    skills: list[str] = Field(default_factory=list)
    metrics: list[str] = Field(default_factory=list)


class Experience(_M):
    id: str
    role: str
    company: str
    start: str
    end: str
    bullets: list[Bullet]


class Project(_M):
    id: str
    name: str
    link: str = ""
    bullets: list[Bullet]


class MasterProfile(_M):
    personal: Personal
    education: list[Education]
    skills: dict[str, list[str]]
    experience: list[Experience] = Field(default_factory=list)
    projects: list[Project] = Field(default_factory=list)
    achievements: list[str] = Field(default_factory=list)
    certifications: list[str] = Field(default_factory=list)

    def all_skills(self) -> list[str]:
        """Every skill named anywhere in the profile, in first-seen order."""
        seen: dict[str, str] = {}
        for group in self.skills.values():
            for s in group:
                seen.setdefault(norm_skill(s), s)
        for b in self.all_bullets():
            for s in b.skills:
                seen.setdefault(norm_skill(s), s)
        return list(seen.values())

    def all_bullets(self) -> list[Bullet]:
        return [b for e in self.experience for b in e.bullets] + [
            b for p in self.projects for b in p.bullets
        ]

    def graduation_year(self) -> int | None:
        return max((e.end for e in self.education), default=None)

    def for_llm(self) -> dict[str, Any]:
        """Profile without contact details, for prompts."""
        data = self.model_dump(exclude={"personal"})
        data["location"] = self.personal.location
        return data


class AnswerBank(BaseModel):
    model_config = ConfigDict(extra="allow", frozen=True)

    notice_period: str = "Immediate"
    graduation_year: int | None = None
    willing_to_relocate: bool | None = None
    preferred_locations: list[str] = Field(default_factory=list)
    expected_ctc_lpa: str | None = None
    work_authorization_india: bool | None = None
    current_ctc: str | None = None
    how_did_you_hear: str | None = None


_ALIASES = {
    "js": "javascript",
    "ts": "typescript",
    "golang": "go",
    "postgres": "postgresql",
    "k8s": "kubernetes",
    "sklearn": "scikit-learn",
    "ml": "machine learning",
    "dl": "deep learning",
    "hf transformers": "hugging face transformers",
}


def norm_skill(s: str) -> str:
    k = " ".join(s.lower().replace(".js", "js").split())
    k = k.removesuffix(".")
    return _ALIASES.get(k, k)


def skill_matches(jd_skill: str, profile_skill: str) -> bool:
    """Loose match: equal after normalising, or one is a word-prefix of the other
    ("AWS" ~ "AWS (EC2, S3)", "PyTorch" ~ "pytorch")."""
    a, b = norm_skill(jd_skill), norm_skill(profile_skill)
    if a == b:
        return True
    short, long_ = sorted((a, b), key=len)
    return len(short) >= 2 and (long_.startswith(short + " ") or long_.startswith(short + "("))


def _load_yaml(path: Path) -> Any:
    with path.open(encoding="utf-8") as fh:
        return yaml.safe_load(fh) or {}


def load_profile(path: Path | None = None) -> MasterProfile:
    return MasterProfile.model_validate(_load_yaml(path or CONFIG_DIR / "master_profile.yaml"))


def load_answers(path: Path | None = None) -> AnswerBank:
    return AnswerBank.model_validate(_load_yaml(path or CONFIG_DIR / "answer_bank.yaml"))
