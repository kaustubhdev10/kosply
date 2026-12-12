"""Truth guardrail: a rewritten bullet may not introduce facts absent from its source.

Checks, per bullet:
- every number (metrics, years, dates) in the new text appears in the original text;
- every skill term (from the JD or the profile) in the new text is in the original
  text or the bullet's own `skills` list;
- no new capitalised name (employer, title, project, product) that is not in the
  original text or the bullet's skills.
A bullet that fails is reverted to its original text and the violation is recorded.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping, Sequence

from pydantic import BaseModel

from kosply.profile import Bullet, norm_skill, skill_matches

_NUM = re.compile(r"\d+(?:[.,]\d+)*")
_NAME = re.compile(r"\b[A-Z][A-Za-z0-9&+#.\-]*(?:\s+[A-Z][A-Za-z0-9&+#.\-]*)*")


class GuardrailResult(BaseModel):
    id: str
    original: str
    proposed: str
    final: str
    violations: list[str]

    @property
    def reverted(self) -> bool:
        return bool(self.violations)


def _numbers(text: str) -> set[str]:
    return {n.replace(",", "") for n in _NUM.findall(text)}


def _contains_term(text: str, term: str) -> bool:
    t = re.escape(term.lower())
    return re.search(rf"(?<![a-z0-9]){t}(?![a-z0-9])", text.lower()) is not None


def _words(text: str) -> set[str]:
    return {w.lower().strip(".,;:()") for w in text.split()}


def check_bullet(bullet: Bullet, proposed: str, vocabulary: Iterable[str]) -> GuardrailResult:
    orig = bullet.text
    violations: list[str] = []

    new_nums = _numbers(proposed) - _numbers(orig)
    for metric in bullet.metrics:
        new_nums -= _numbers(metric) & _numbers(orig)
    if new_nums:
        violations.append(f"new numbers: {sorted(new_nums)}")

    allowed = [*bullet.skills]
    for term in {norm_skill(v) for v in vocabulary}:
        if len(term) < 2 or not _contains_term(proposed, term):
            continue
        if _contains_term(orig, term) or any(skill_matches(term, s) for s in allowed):
            continue
        violations.append(f"new skill: {term}")

    allowed_words = _words(orig) | {w for s in allowed for w in _words(s)}
    for i, m in enumerate(_NAME.finditer(proposed)):
        if i == 0 and m.start() == 0:  # leading verb
            name = m.group().split(maxsplit=1)
            if len(name) < 2:
                continue
            candidate = name[1]
        else:
            candidate = m.group()
        new = [w for w in _words(candidate) if w and w not in allowed_words]
        if new:
            violations.append(f"new name: {candidate}")

    final = orig if violations else proposed
    return GuardrailResult(
        id=bullet.id, original=orig, proposed=proposed, final=final, violations=violations
    )


def apply_guardrail(
    bullets: Sequence[Bullet], rewrites: Mapping[str, str], vocabulary: Iterable[str]
) -> list[GuardrailResult]:
    vocab = list(vocabulary)
    return [check_bullet(b, rewrites.get(b.id, b.text), vocab) for b in bullets]
