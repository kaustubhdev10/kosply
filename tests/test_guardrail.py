from __future__ import annotations

from kosply.profile import Bullet, MasterProfile
from kosply.tailoring.guardrail import apply_guardrail, check_bullet

B = Bullet(
    id="b1",
    text="Built a FastAPI service that reduced report generation time from 10 min to 40 s.",
    skills=["Python", "FastAPI", "SQL"],
    metrics=["10 min -> 40 s"],
)
VOCAB = ["Python", "SQL", "Kubernetes", "AWS", "FastAPI", "React"]


def test_accepts_faithful_rephrase() -> None:
    r = check_bullet(
        B,
        "Developed a Python FastAPI service cutting report generation from 10 min to 40 s.",
        VOCAB,
    )
    assert r.violations == [] and r.final == r.proposed


def test_rejects_new_number() -> None:
    r = check_bullet(B, "Built a FastAPI service that cut report time by 95% for 500 users.", VOCAB)
    assert any("new numbers" in v for v in r.violations)
    assert r.final == B.text


def test_rejects_new_skill() -> None:
    r = check_bullet(B, "Built a FastAPI service on Kubernetes that sped up reports.", VOCAB)
    assert any("kubernetes" in v for v in r.violations)
    r = check_bullet(B, "Built a FastAPI and React service that sped up reports.", VOCAB)
    assert any("react" in v for v in r.violations)


def test_rejects_new_employer_or_project() -> None:
    r = check_bullet(B, "Built a FastAPI service at Google that sped up reports.", VOCAB)
    assert any("Google" in v for v in r.violations)


def test_missing_rewrite_keeps_original(profile: MasterProfile) -> None:
    bullets = profile.all_bullets()
    results = apply_guardrail(bullets, {}, VOCAB)
    assert all(
        r.final == b.text and not r.violations for r, b in zip(results, bullets, strict=True)
    )
