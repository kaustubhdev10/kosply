"""Render a tailored resume to PDF with Typst, plus a JSON diff against the base resume."""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import tempfile
from collections.abc import Mapping, Sequence
from datetime import date
from pathlib import Path
from typing import Any

from kosply.config import PROJECT_ROOT
from kosply.profile import MasterProfile
from kosply.tailoring.guardrail import GuardrailResult
from kosply.tailoring.selector import Selection

TEMPLATES = PROJECT_ROOT / "templates" / "resume"


class RenderError(RuntimeError):
    pass


def slug(text: str, max_len: int = 40) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return s[:max_len].rstrip("-") or "x"


def _contact(p: MasterProfile) -> list[str]:
    links = [p.personal.links.github, p.personal.links.linkedin, p.personal.links.portfolio]
    items = [p.personal.email, p.personal.phone, p.personal.location]
    items += [x.removeprefix("https://").removeprefix("www.") for x in links if x]
    return [x for x in items if x]


def build_resume_data(
    profile: MasterProfile, selection: Selection, final_text: Mapping[str, str]
) -> dict[str, Any]:
    """Template data. Every string comes from the profile or from guardrail-approved text."""
    exp_by_id = {e.id: e for e in profile.experience}
    proj_by_id = {p.id: p for p in profile.projects}
    return {
        "name": profile.personal.name,
        "contact": _contact(profile),
        "skills": [
            {"label": g.replace("_", " / ").title().replace("Ml / Dl", "ML / DL"), "items": items}
            for g, items in selection.skills.items()
            if items
        ],
        "experience": [
            {
                "role": exp_by_id[e.id].role,
                "company": exp_by_id[e.id].company,
                "dates": f"{exp_by_id[e.id].start} - {exp_by_id[e.id].end}",
                "bullets": [final_text.get(b.id, b.text) for b in e.bullets],
            }
            for e in selection.experience
        ],
        "projects": [
            {
                "name": proj_by_id[p.id].name,
                "link": proj_by_id[p.id].link,
                "bullets": [final_text.get(b.id, b.text) for b in p.bullets],
            }
            for p in selection.projects
        ],
        "education": [
            {
                "degree": e.degree,
                "institution": e.institution,
                "dates": f"{e.start} - {e.end}",
                "cgpa": e.cgpa,
            }
            for e in profile.education
        ],
        "achievements": profile.achievements,
        "certifications": profile.certifications,
    }


def build_diff(
    profile: MasterProfile, selection: Selection, results: Sequence[GuardrailResult]
) -> dict[str, Any]:
    chosen = {b.id for e in selection.experience for b in e.bullets} | {
        b.id for p in selection.projects for b in p.bullets
    }
    return {
        "bullets": [
            {
                "id": r.id,
                "original": r.original,
                "final": r.final,
                "changed": r.final != r.original,
                "reverted": r.reverted,
                "violations": r.violations,
            }
            for r in results
        ],
        "omitted_bullets": [b.id for b in profile.all_bullets() if b.id not in chosen],
        "projects_order": [p.id for p in selection.projects],
        "omitted_projects": [
            p.id for p in profile.projects if p.id not in {s.id for s in selection.projects}
        ],
        "skills_order": selection.skills,
    }


def compile_typst(template: str, data: Mapping[str, Any], out_pdf: Path) -> Path:
    exe = shutil.which("typst")
    if exe is None:
        raise RenderError("typst is not installed (brew install typst)")
    out_pdf.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        build = Path(tmp)
        shutil.copy(TEMPLATES / template, build / "main.typ")
        (build / "data.json").write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        proc = subprocess.run(
            [exe, "compile", str(build / "main.typ"), str(out_pdf.resolve())],
            capture_output=True,
            text=True,
            check=False,
        )
    if proc.returncode != 0:
        raise RenderError(proc.stderr.strip() or "typst failed")
    return out_pdf


def resume_path(out_dir: Path, company: str, role: str, when: date | None = None) -> Path:
    d = (when or date.today()).isoformat()
    return out_dir / f"{d}_{slug(company)}_{slug(role)}.pdf"
