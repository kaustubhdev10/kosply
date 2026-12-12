from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import Engine

from kosply.config import Settings, load_settings
from kosply.db.session import init_db, make_engine
from kosply.discovery.base import PoliteClient
from kosply.registry.loader import Company, load_companies

ROOT = Path(__file__).resolve().parent.parent
FIXTURES = Path(__file__).parent / "fixtures"


def load_fixture(name: str) -> Any:
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


@pytest.fixture
def settings() -> Settings:
    return load_settings(ROOT / "config" / "settings.yaml")


@pytest.fixture
def companies() -> list[Company]:
    return load_companies(FIXTURES / "companies_valid.yaml")


@pytest.fixture
def engine(tmp_path: Path) -> Engine:
    e = make_engine(f"sqlite:///{tmp_path / 'test.db'}")
    init_db(e)
    return e


@pytest.fixture
async def client() -> Any:
    async with PoliteClient("KosplyTest/0", min_interval=0, jitter=0) as c:
        yield c
