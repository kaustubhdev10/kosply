from __future__ import annotations

from pathlib import Path

import pytest
from pydantic import ValidationError

from kosply.config import Settings, load_settings
from kosply.registry.loader import Company, WorkdayToken, load_companies

ROOT = Path(__file__).resolve().parent.parent


def test_project_settings_load(settings: Settings) -> None:
    assert settings.apply.daily_cap == 12
    assert "bengaluru" in settings.search.locations


def test_unknown_settings_key_rejected(tmp_path: Path) -> None:
    bad = tmp_path / "s.yaml"
    bad.write_text((ROOT / "config/settings.yaml").read_text() + "\nbogus: 1\n")
    with pytest.raises(ValidationError):
        load_settings(bad)


def test_project_registry_is_valid() -> None:
    load_companies(ROOT / "config" / "companies.yaml")


def test_fixture_registry(companies: list[Company]) -> None:
    assert [c.ats for c in companies] == ["greenhouse", "lever", "workday"]
    assert isinstance(companies[2].ats_token, WorkdayToken)


@pytest.mark.parametrize(
    ("yaml_text", "msg"),
    [
        (
            '- {name: X, area: whitefield, campus: C, careers_url: "https://x.io", ats: workday,'
            " ats_token: x}",
            "workday needs",
        ),
        (
            '- {name: X, area: koramangala, campus: C, careers_url: "https://x.io", ats: lever,'
            " ats_token: x}",
            "area",
        ),
        (
            '- {name: X, area: whitefield, campus: C, careers_url: "https://x.io", ats: lever}',
            "string ats_token",
        ),
    ],
)
def test_invalid_companies(tmp_path: Path, yaml_text: str, msg: str) -> None:
    f = tmp_path / "c.yaml"
    f.write_text(yaml_text)
    with pytest.raises(ValidationError, match=msg):
        load_companies(f)


def test_duplicate_company(tmp_path: Path) -> None:
    entry = (
        '- {name: X, area: whitefield, campus: C, careers_url: "https://x.io", ats: lever,'
        " ats_token: x}\n"
    )
    f = tmp_path / "c.yaml"
    f.write_text(entry + entry.replace("name: X", "name: x"))
    with pytest.raises(ValueError, match="duplicate"):
        load_companies(f)


def test_pending_entries_are_skipped(tmp_path: Path) -> None:
    from kosply.registry.loader import load_registry

    f = tmp_path / "c.yaml"
    f.write_text(
        '- {name: A, area: manyata, campus: C, careers_url: "https://a.io", ats: TODO,'
        " ats_token: TODO, location_check: confirmed}\n"
        '- {name: B, area: manyata, campus: C, careers_url: "https://b.io", ats: workday,'
        " ats_token: TODO}\n"
        '- {name: C, area: manyata, campus: C, careers_url: "https://c.io", ats: lever,'
        ' ats_token: c, location_check: tenant_list, fresher_note: "big intake"}\n'
    )
    reg = load_registry(f)
    assert reg.pending == ["A", "B"]
    assert [c.name for c in reg.ready] == ["C"]
