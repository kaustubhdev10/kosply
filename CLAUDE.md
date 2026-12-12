# CLAUDE.md

## Project
Kosply — a Python agent that discovers fresher tech jobs in Bengaluru,
tailors resumes truthfully, applies with user approval, and verifies acknowledgements.

## Commands
- Install: `uv pip install -e ".[dev]"`
- Test: `pytest -q`
- Lint/format: `ruff check . --fix && ruff format .`
- Types: `mypy src`

## Conventions
- Python 3.11+, type hints everywhere, pydantic v2 models for all external data.
- Async httpx for network calls; every adapter must have fixture-based tests.
- Prompts live in `src/kosply/llm/prompts/*.md` and are versioned.
- Never commit secrets or anything under `data/`, `secrets/`, or personal config files.

## Hard rules
- The tailoring engine must never add skills, metrics, employers or projects not in master_profile.yaml.
- No scraping/automation of LinkedIn, Naukri, Indeed, Glassdoor.
- Never implement CAPTCHA solving or bypass.
- Applier must respect DRY_RUN, daily_cap and cooldown.
