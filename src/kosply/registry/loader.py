"""Load and validate `config/companies.yaml`."""

from __future__ import annotations

from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict, HttpUrl, TypeAdapter, model_validator

from kosply.config import CONFIG_DIR

Area = Literal["whitefield", "marathahalli", "bellandur", "manyata", "bengaluru"]
Ats = Literal[
    "greenhouse",
    "lever",
    "ashby",
    "smartrecruiters",
    "workday",
    "oracle",
    "phenom",
    "eightfold",
    "generic_html",
]
Priority = Literal["high", "medium", "low"]
LocationCheck = Literal["confirmed", "tenant_list", "hiring"]
TODO = "TODO"


class WorkdayToken(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    tenant: str
    site: str
    host: str  # e.g. "wd5"


class OracleToken(BaseModel):
    """Oracle Recruiting Cloud site, from a URL like
    https://{host}/hcmUI/CandidateExperience/en/sites/{site}/..."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    host: str  # e.g. "jpmc.fa.oraclecloud.com"
    site: str  # e.g. "CX_1001"


class EightfoldToken(BaseModel):
    """Eightfold career site: host serving /api/pcsx, and the customer domain parameter."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    host: str  # e.g. "jobs.ericsson.com"
    domain: str  # e.g. "ericsson.com"


class Company(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    name: str
    area: Area
    campus: str
    careers_url: HttpUrl
    ats: Ats
    ats_token: str | WorkdayToken | OracleToken | EightfoldToken | None = None
    priority: Priority = "medium"
    location_check: LocationCheck | None = None
    fresher_note: str | None = None
    selectors: dict[str, str] | None = None  # generic_html only

    @model_validator(mode="after")
    def _token_matches_ats(self) -> Company:
        if self.ats == "workday" and not isinstance(self.ats_token, WorkdayToken):
            raise ValueError(f"{self.name}: workday needs ats_token {{tenant, site, host}}")
        if self.ats == "oracle" and not isinstance(self.ats_token, OracleToken):
            raise ValueError(f"{self.name}: oracle needs ats_token {{host, site}}")
        if self.ats == "eightfold" and not isinstance(self.ats_token, EightfoldToken):
            raise ValueError(f"{self.name}: eightfold needs ats_token {{host, domain}}")
        string_token = {"greenhouse", "lever", "ashby", "smartrecruiters", "phenom"}
        if self.ats in string_token and not isinstance(self.ats_token, str):
            raise ValueError(f"{self.name}: {self.ats} needs a string ats_token")
        if self.ats == "generic_html" and not self.selectors:
            raise ValueError(f"{self.name}: generic_html needs selectors")
        return self


_companies = TypeAdapter(list[Company])


def _is_pending(entry: object) -> bool:
    """Draft entries whose ATS details haven't been worked out yet."""
    if not isinstance(entry, dict):
        return False
    token = entry.get("ats_token")
    token_todo = token == TODO or (isinstance(token, dict) and TODO in token.values())
    return entry.get("ats") == TODO or token_todo


class Registry(BaseModel):
    ready: list[Company]
    pending: list[str]  # names of draft entries with ats/ats_token still TODO


def load_registry(path: Path | None = None) -> Registry:
    path = path or CONFIG_DIR / "companies.yaml"
    with path.open(encoding="utf-8") as fh:
        raw = yaml.safe_load(fh) or []
    if not isinstance(raw, list):
        raise ValueError("companies.yaml must be a list of companies")
    names = [str(e.get("name", "")) if isinstance(e, dict) else "" for e in raw]
    seen: set[str] = set()
    for name in names:
        if name and name.casefold() in seen:
            raise ValueError(f"duplicate company name: {name}")
        seen.add(name.casefold())
    pending = [n for e, n in zip(raw, names, strict=True) if _is_pending(e)]
    ready = _companies.validate_python([e for e in raw if not _is_pending(e)])
    return Registry(ready=ready, pending=pending)


def load_companies(path: Path | None = None) -> list[Company]:
    """Companies ready for discovery (pending drafts are skipped)."""
    return load_registry(path).ready
