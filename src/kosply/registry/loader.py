"""Load and validate `config/companies.yaml`."""

from __future__ import annotations

from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict, HttpUrl, TypeAdapter, model_validator

from kosply.config import CONFIG_DIR

Area = Literal["whitefield", "marathahalli", "bellandur", "manyata"]
Ats = Literal["greenhouse", "lever", "ashby", "smartrecruiters", "workday", "generic_html"]
Priority = Literal["high", "medium", "low"]


class WorkdayToken(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    tenant: str
    site: str
    host: str  # e.g. "wd5"


class Company(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    name: str
    area: Area
    campus: str
    careers_url: HttpUrl
    ats: Ats
    ats_token: str | WorkdayToken | None = None
    priority: Priority = "medium"
    selectors: dict[str, str] | None = None  # generic_html only

    @model_validator(mode="after")
    def _token_matches_ats(self) -> Company:
        if self.ats == "workday" and not isinstance(self.ats_token, WorkdayToken):
            raise ValueError(f"{self.name}: workday needs ats_token {{tenant, site, host}}")
        if self.ats in {"greenhouse", "lever", "ashby", "smartrecruiters"} and not isinstance(
            self.ats_token, str
        ):
            raise ValueError(f"{self.name}: {self.ats} needs a string ats_token")
        if self.ats == "generic_html" and not self.selectors:
            raise ValueError(f"{self.name}: generic_html needs selectors")
        return self


_companies = TypeAdapter(list[Company])


def load_companies(path: Path | None = None) -> list[Company]:
    path = path or CONFIG_DIR / "companies.yaml"
    with path.open(encoding="utf-8") as fh:
        raw = yaml.safe_load(fh) or []
    companies = _companies.validate_python(raw)
    seen: set[str] = set()
    for c in companies:
        key = c.name.casefold()
        if key in seen:
            raise ValueError(f"duplicate company name: {c.name}")
        seen.add(key)
    return companies
