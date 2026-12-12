"""Settings: secrets from `.env`, behaviour from `config/settings.yaml`."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path.cwd()
CONFIG_DIR = PROJECT_ROOT / "config"
DATA_DIR = PROJECT_ROOT / "data"


class Env(BaseSettings):
    """Values read from the environment / `.env`. Each stage checks what it needs."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    gemini_api_key: SecretStr | None = None
    llm_model: str | None = None
    llm_rpm: int = 10
    telegram_bot_token: SecretStr | None = None
    telegram_chat_id: str | None = None
    google_credentials_file: Path = Path("secrets/google_credentials.json")
    google_token_file: Path = Path("secrets/google_token.json")
    notify_email_to: str | None = None
    sheets_tracker_id: str | None = None
    whatsapp_token: SecretStr | None = None
    whatsapp_phone_number_id: str | None = None
    whatsapp_to: str | None = None

    kosply_env: Literal["dev", "prod"] = "dev"
    kosply_dry_run: bool = True
    kosply_db_url: str = f"sqlite:///{DATA_DIR / 'kosply.db'}"
    kosply_user_agent: str = "KosplyBot/0.1 (personal job-search agent; polite crawler)"


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class SearchSettings(_Strict):
    target_domains: list[str]
    include_title_keywords: list[str] = Field(default_factory=list)
    exclude_title_keywords: list[str] = Field(default_factory=list)
    max_experience_years: int = Field(ge=0, default=1)
    locations: list[str]
    work_modes: list[Literal["onsite", "hybrid", "remote"]]


class ScoringSettings(_Strict):
    min_fit_score: int = Field(ge=0, le=100, default=65)


class ApplySettings(_Strict):
    daily_cap: int = Field(ge=0, default=12)
    auto_apply_ats: list[str] = Field(default_factory=list)
    cooldown_days_same_company: int = Field(ge=0, default=30)


class ScheduleSettings(_Strict):
    discover_cron: str
    digest_cron: str
    inbox_poll_minutes: int = Field(gt=0)
    ack_timeout_hours: int = Field(gt=0)


class Settings(_Strict):
    search: SearchSettings
    scoring: ScoringSettings
    apply: ApplySettings
    schedule: ScheduleSettings


def load_settings(path: Path | None = None) -> Settings:
    path = path or CONFIG_DIR / "settings.yaml"
    with path.open(encoding="utf-8") as fh:
        raw = yaml.safe_load(fh) or {}
    return Settings.model_validate(raw)


@lru_cache(maxsize=1)
def get_env() -> Env:
    return Env()
