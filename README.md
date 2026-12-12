# Kosply

Kosply is a job-search agent for entry-level engineers in Bengaluru. It finds fresher openings in software development, machine learning, data science and AI at companies in Whitefield, Marathahalli, Bellandur and Manyata Tech Park. It then tailors your resume for each role using only facts you supplied, applies after you approve, and checks that each company acknowledged the application.

![Status](https://img.shields.io/badge/status-alpha-yellow)
![Python](https://img.shields.io/badge/python-3.11%2B-blue)
![License](https://img.shields.io/badge/license-MIT-green)

> **Project status: alpha.** Every stage of the pipeline is built and tested: discovery, LLM analysis and scoring, truthful tailoring, Telegram approvals, auto and assisted applying, inbox matching and tracking. It has not yet run against real postings with a real profile, and most of the company registry still needs ATS details. Keep `KOSPLY_DRY_RUN=true` until you have checked a few dry runs. See the [Roadmap](#roadmap).

> **New here?** Follow [SETUP.md](SETUP.md) for step-by-step setup after cloning.

---

## Table of Contents

1. [Overview](#overview)
2. [Features](#features)
3. [Architecture](#architecture)
4. [Tech Stack](#tech-stack)
5. [Project Structure](#project-structure)
6. [Getting Started](#getting-started)
7. [Verifying Your Environment](#verifying-your-environment)
8. [Configuration](#configuration)
9. [Master Profile](#master-profile)
10. [Company Registry](#company-registry)
11. [Job Discovery](#job-discovery)
12. [Analysis, Filtering and Scoring](#analysis-filtering-and-scoring)
13. [Resume Tailoring](#resume-tailoring)
14. [Approval and Applying](#approval-and-applying)
15. [Notifications and Acknowledgement Matching](#notifications-and-acknowledgement-matching)
16. [Data Model](#data-model)
17. [CLI Reference](#cli-reference)
18. [Scheduling](#scheduling)
19. [Development](#development)
20. [Guardrails and Terms of Service](#guardrails-and-terms-of-service)
21. [Roadmap](#roadmap)
22. [Contributing](#contributing)
23. [License and Disclaimer](#license-and-disclaimer)

---

## Overview

Fresher hiring in Bengaluru runs through hundreds of companies concentrated in a few tech parks. Each company has its own careers page and applicant tracking system (ATS). Openings close quickly, and ATS keyword filters reject generic resumes.

Kosply automates finding, filtering, tailoring, tracking and confirming. You still decide what gets sent and where.

### Design principles

| Principle | In practice |
|---|---|
| Truth over keywords | Tailoring may only use facts from your master profile. It never invents skills, projects or numbers. |
| Quality over volume | A daily application cap (default 12) and a minimum fit score. |
| Human in the loop | You approve every application unless you enable auto mode for specific ATS types. |
| Respect for platforms | No scraping or automation of LinkedIn, Naukri, Indeed or Glassdoor. No CAPTCHA bypass. Polite rate limits. |
| Verifiability | Every application is matched to an acknowledgement email or flagged. |

---

## Features

- **Location-aware company registry.** Companies are mapped to campuses: ITPL/EPIP Whitefield, ORR Marathahalli–Bellandur and Manyata Embassy Business Park.
- **Multi-ATS discovery.** Adapters for Greenhouse, Lever, Ashby, SmartRecruiters, Workday and generic HTML careers pages.
- **Structured JD parsing.** An LLM extracts required experience, must-have and nice-to-have skills, eligibility, location and work mode.
- **Fresher filter.** Rules run first and the LLM second. Keeps 0–2 year roles, graduate trainee, SDE-1, associate engineer and entry-level ML/data roles.
- **Fit scoring.** A 0–100 score against your profile, with an explanation of strengths and gaps.
- **Truthful resume tailoring.** Selects and rephrases your real experience and renders a one-page ATS-friendly PDF with Typst.
- **Approval digest.** A daily Telegram message with Approve and Skip buttons.
- **Applier.** Submits simple ATS forms automatically. On complex portals it pre-fills the form and hands it to you to finish.
- **Confirmations and verification.** Sends an email and a Telegram message after each application, and matches the company's acknowledgement email in Gmail.
- **Tracking.** Stores everything in SQLite, with optional Google Sheets sync.

---

## Architecture

```mermaid
flowchart LR
    A[Company Registry<br/>companies.yaml] --> B[Discovery Adapters]
    B --> C[Normalizer and Deduper]
    C --> D[(SQLite)]
    D --> E[JD Analyzer<br/>LLM]
    E --> F[Fresher Filter and Fit Scorer]
    F --> G[Resume Tailor<br/>LLM + Truth Guardrail]
    G --> H[PDF Renderer<br/>Typst]
    H --> I[Approval Bot<br/>Telegram]
    I -->|Approved| J[Applier<br/>Playwright]
    I -->|Skipped| D
    J --> D
    J --> K[Notifier<br/>Email / Telegram]
    L[Inbox Watcher<br/>Gmail API] --> M[Ack Matcher]
    M --> D
    M -->|No ack in 48h| K
    D --> N[Google Sheets Sync]
```

Each stage reads from and writes to the database, so you can run, re-run and test stages on their own.

**Pipeline:** discover, normalize, analyze, filter, score, tailor, approve, apply, confirm, verify, track.

---

## Tech Stack

| Layer | Choice |
|---|---|
| Language | Python 3.11+ |
| Packaging | [uv](https://github.com/astral-sh/uv) (or pip + venv), hatchling build backend |
| HTTP | `httpx` (async) |
| HTML parsing | `selectolax`, `beautifulsoup4` |
| Browser automation | Playwright (Chromium) |
| Database | SQLite via `SQLModel` |
| LLM | Gemini (REST via `httpx`) behind a provider-agnostic client in `src/kosply/llm/client.py` |
| Validation and settings | `pydantic` v2, `pydantic-settings` |
| Resume rendering | [Typst](https://typst.app) |
| Approvals and alerts | Telegram Bot API (`python-telegram-bot`) |
| Email | Gmail API (`google-api-python-client`, `google-auth-oauthlib`) |
| Tracker sync | Google Sheets (`gspread`) |
| Scheduling | `APScheduler` 3.x or system cron |
| CLI | `Typer` |
| Logging | `loguru` |
| Quality | `pytest`, `pytest-asyncio`, `respx`, `pytest-playwright`, `ruff`, `mypy --strict` |

---

## Project Structure

```
kosply/
├── pyproject.toml                # Dependencies and ruff / mypy / pytest config
├── .env.example                  # Template for .env (never commit .env)
├── config/
│   ├── settings.yaml             # Thresholds, caps, schedules, target roles
│   ├── companies.yaml            # Company registry
│   ├── master_profile.example.yaml
│   └── answer_bank.example.yaml
├── templates/resume/
│   ├── resume.typ
│   └── cover_letter.typ
├── src/kosply/
│   ├── cli.py                    # Typer entry point (`kosply`)
│   ├── config.py                 # Settings and env loading
│   ├── profile.py                # Master profile and answer bank models
│   ├── db/                       # SQLModel models and session
│   ├── registry/                 # companies.yaml loader and validator
│   ├── discovery/                # ATS adapters and runner
│   ├── analysis/                 # JD parser, fresher filter, scorer
│   ├── tailoring/                # Selector, rewriter, guardrail, renderer, answers
│   ├── approval/                 # Telegram approval bot
│   ├── apply/                    # Auto and assisted appliers
│   ├── notify/                   # Email, Telegram, WhatsApp
│   ├── inbox/                    # Gmail client, classifier, matcher
│   ├── tracker/                  # Status rows, Google Sheets sync, HTML dashboard
│   ├── llm/                      # LLM client and versioned prompts
│   └── scheduler.py
├── tests/                        # pytest suite and fixtures
└── data/                         # Created at runtime and gitignored: DB, resumes, logs
```

---

## Getting Started

### Prerequisites

| Requirement | Version | Check with |
|---|---|---|
| Python | 3.11 or newer | `python3 --version` |
| uv (recommended) | latest | `uv --version` |
| Git | any recent | `git --version` |
| Typst CLI | 0.11 or newer | `typst --version` |

For the full pipeline you will also need an LLM API key, a Telegram bot, and a Google Cloud project with the Gmail API enabled. See [Configuration](#configuration).

### 1. Clone the repository

```bash
git clone https://github.com/kaustubhdev10/kosply.git
cd kosply
```

### 2. Create a virtual environment and install dependencies

With uv (recommended):

```bash
uv venv --python 3.12
source .venv/bin/activate            # Windows: .venv\Scripts\activate
uv pip install -e ".[dev]"
```

With pip:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
```

### 3. Install the Playwright browser

```bash
playwright install chromium
```

### 4. Install Typst

```bash
brew install typst                   # macOS
winget install --id Typst.Typst      # Windows
cargo install --locked typst-cli     # Linux / any OS with Rust
```

### 5. Create your local configuration

```bash
cp .env.example .env
cp config/master_profile.example.yaml config/master_profile.yaml
cp config/answer_bank.example.yaml config/answer_bank.yaml
```

Fill in the values as described in [Configuration](#configuration). Keep `KOSPLY_DRY_RUN=true` until you trust the pipeline.

### 6. Confirm the installation

```bash
kosply --help
```

Then run the checks in the next section.

---

## Verifying Your Environment

Run these checks from the project root with the virtual environment active. Each one should finish without errors.

```bash
# 1. Interpreter: must be 3.11 or newer and come from .venv
python --version
which python                          # should end in kosply/.venv/bin/python

# 2. Dependencies: no conflicts between installed packages
uv pip check                          # or: pip check

# 3. Core imports resolve
python -c "import httpx, playwright, pydantic, sqlmodel, telegram, gspread, apscheduler, typer; print('imports ok')"

# 4. Entry point is installed
kosply --help

# 5. External tools
typst --version
playwright install --dry-run chromium   # shows the browser install location

# 6. Code quality gates
ruff check .
ruff format --check .
mypy src
pytest -q
```

**Environment and secrets checklist**

- [ ] `.env` exists and is **not** tracked: `git check-ignore .env` should print `.env`.
- [ ] `config/master_profile.yaml` and `config/answer_bank.yaml` exist and are ignored by git.
- [ ] `KOSPLY_DRY_RUN=true` is set in `.env`.
- [ ] `secrets/google_credentials.json` is present if you use Gmail or Sheets.
- [ ] `git status` shows no files from `data/`, `secrets/` or personal config.

> **Note:** `pytest -q` runs the Phase 1 suite offline against recorded fixtures. Tests marked `live` are skipped.

### Troubleshooting

| Symptom | Fix |
|---|---|
| `kosply: command not found` | Activate the venv (`source .venv/bin/activate`) and rerun `uv pip install -e ".[dev]"`. |
| `requires-python >=3.11` error | Recreate the venv with a newer interpreter: `uv venv --python 3.12`. |
| Playwright says the browser executable doesn't exist | Run `playwright install chromium`. |
| `typst: command not found` | Install Typst (step 4) and make sure it is on your `PATH`. |
| `mypy` reports missing stubs | Reinstall the dev extras: `uv pip install -e ".[dev]"`. |

---

## Configuration

### `.env`

The template is in `.env.example`.

| Variable | Required | Purpose |
|---|---|---|
| `GEMINI_API_KEY` | Yes (LLM stages) | Gemini API key (free from Google AI Studio) |
| `LLM_RPM` | No | Client-side request cap per minute (default 10) |
| `LLM_MODEL` | No | Gemini model ID (default `gemini-2.5-flash`) |
| `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID` | Yes (approvals) | Telegram bot credentials |
| `GOOGLE_CREDENTIALS_FILE`, `GOOGLE_TOKEN_FILE` | Yes (Gmail) | OAuth client file and stored token |
| `NOTIFY_EMAIL_TO` | Yes (email) | Recipient for confirmation emails |
| `SHEETS_TRACKER_ID` | Optional | Google Sheet ID for tracker sync |
| `WHATSAPP_TOKEN`, `WHATSAPP_PHONE_NUMBER_ID`, `WHATSAPP_TO` | Optional | WhatsApp Cloud API notifications |
| `KOSPLY_ENV` | Yes | `dev` or `prod` |
| `KOSPLY_DRY_RUN` | Yes | `true` stops just before every submit click |

### `config/settings.yaml`

```yaml
search:
  target_domains: [software_development, machine_learning, deep_learning, data_science, artificial_intelligence]
  exclude_title_keywords: ["senior", "sr.", "lead", "staff", "principal", "manager", "architect", "director"]
  max_experience_years: 1
  locations: ["bengaluru", "bangalore"]
  work_modes: [onsite, hybrid, remote]

scoring:
  min_fit_score: 65

apply:
  daily_cap: 12
  auto_apply_ats: []               # e.g. ["greenhouse", "lever"] once trusted
  cooldown_days_same_company: 30

schedule:
  discover_cron: "0 8,13,19 * * *" # IST
  digest_cron: "30 19 * * *"
  inbox_poll_minutes: 30
  ack_timeout_hours: 48
```

### Telegram setup

1. Message [@BotFather](https://t.me/BotFather), run `/newbot` and copy the token.
2. Send your bot a message, then read your chat ID from `https://api.telegram.org/bot<TOKEN>/getUpdates`.

### Google (Gmail and Sheets) setup

1. Create a project in Google Cloud Console.
2. Enable the Gmail API, and the Google Sheets API if you want tracker sync.
3. Configure the OAuth consent screen (External) and add yourself as a test user.
4. Create an OAuth client ID of type **Desktop app** and save the JSON as `secrets/google_credentials.json`.

Kosply requests only these scopes: `gmail.send`, `gmail.readonly` and, if enabled, `spreadsheets`.

> **Never commit** `.env`, `secrets/`, `config/master_profile.yaml`, `config/answer_bank.yaml` or `data/`. All of them are listed in `.gitignore`.

---

## Master Profile

`config/master_profile.yaml` is the only source of facts the tailoring engine may use. Record every true detail about yourself here, and the selector will pick what is relevant for each job. See `config/master_profile.example.yaml` for the full schema. It contains personal details, education, skills, experience, projects, achievements and certifications. Each experience and project bullet carries an ID, its text, the skills it supports and its metrics.

`config/answer_bank.yaml` holds standard screening answers such as notice period, graduation year and relocation. The applier flags unknown questions for you and never guesses an answer.

---

## Company Registry

`config/companies.yaml` lists the companies to monitor. The `ats` field selects the discovery adapter.

```yaml
- name: "Example Corp"
  area: whitefield              # whitefield | marathahalli | bellandur | manyata | bengaluru (elsewhere in the city)
  campus: "ITPL"
  careers_url: "https://boards.greenhouse.io/examplecorp"
  ats: greenhouse
  ats_token: "examplecorp"
  priority: high                # high | medium | low
```

To identify a company's ATS, look at its careers URL:

| URL pattern | `ats` value |
|---|---|
| `boards.greenhouse.io`, `job-boards.greenhouse.io` | `greenhouse` |
| `jobs.lever.co` | `lever` |
| `jobs.ashbyhq.com` | `ashby` |
| `jobs.smartrecruiters.com`, `careers.smartrecruiters.com` | `smartrecruiters` |
| `*.myworkdayjobs.com` | `workday` |
| `*.oraclecloud.com/hcmUI/CandidateExperience/.../sites/CX_123` | `oracle` (token `{host, site}`) |
| Phenom sites (`.../global/en/search-results`, page source has `phApp.ddo`) | `phenom` (token: site base, e.g. `https://careers.cisco.com/global/en`) |
| Eightfold sites (`/careers?...`, requests to `/api/pcsx/`) | `eightfold` (token `{host, domain}`) |
| Darwinbox, Keka, Zoho Recruit, SuccessFactors, Taleo, iCIMS, Avature | `generic_html` |

For `generic_html`, add CSS selectors so the adapter can read the careers page:

```yaml
  ats: generic_html
  selectors:
    job: ".job-card"                 # one element per job (required)
    title: ".job-title"              # inside the job element (required)
    link: "a"                        # inside the job element (default "a")
    location: ".job-location"        # optional
    description: ".job-description"  # on the job's own page (default: whole page text)
```

A list of 80–150 companies is a good target.

---

## Job Discovery

All adapters implement a common interface:

```python
class DiscoveryAdapter(Protocol):
    ats: str
    async def fetch_jobs(self, company: Company) -> list[RawJob]: ...
```

| ATS | Public endpoint |
|---|---|
| Greenhouse | `GET https://boards-api.greenhouse.io/v1/boards/{token}/jobs?content=true` |
| Lever | `GET https://api.lever.co/v0/postings/{company}?mode=json` |
| Ashby | `GET https://api.ashbyhq.com/posting-api/job-board/{org}` |
| SmartRecruiters | `GET https://api.smartrecruiters.com/v1/companies/{id}/postings` |
| Workday | `POST https://{tenant}.{host}.myworkdayjobs.com/wday/cxs/{tenant}/{site}/jobs` |
| Oracle Recruiting Cloud | `GET https://{host}/hcmRestApi/resources/latest/recruitingCEJobRequisitions?finder=findReqs;siteNumber={site},locationId=...` |
| Phenom | `GET {base}/search-results?keywords={city}` and `{base}/job/{id}` (data embedded as `phApp.ddo`) |
| Eightfold | `GET https://{host}/api/pcsx/search?domain={domain}&location={city}` |
| Generic HTML | Playwright with CSS selectors defined in `companies.yaml` |

`discovery/base.py` enforces these politeness rules:

- Respect `robots.txt` for HTML pages and site APIs (RFC 9309: the longest matching rule wins).
- Send at most one request per second per host, with jitter.
- Send a descriptive User-Agent.
- Fetch JD details only for new job IDs.

Jobs are deduplicated by `(company_id, ats_job_id)`. A content hash catches reposts that come back with new IDs.

---

## Analysis, Filtering and Scoring

**JD parsing.** The LLM returns a strict JSON schema that is validated into a `ParsedJD` pydantic model. The model holds title, seniority, experience range, skills, domains, eligibility, location, work mode, deadline and red flags. Invalid output is retried once. If it fails again, the job is flagged for manual review.

**Fresher filter.** Rules run first so that most jobs never reach the LLM. A job is dropped when any of the following is true:

1. The title contains an excluded keyword.
2. The minimum experience exceeds `max_experience_years`.
3. The domain is not in `target_domains`.
4. Batch-year eligibility excludes you.
5. The posting has red flags such as training fees, long bonds or "pay to apply". These also raise a warning.

**Fit score (0–100).**

| Component | Weight |
|---|---|
| Must-have skill coverage | 45% |
| Nice-to-have skill coverage | 15% |
| Domain match | 15% |
| Project relevance | 15% |
| Eligibility and location | 10% |

---

## Resume Tailoring

```
master_profile.yaml -> selector -> rewriter (LLM) -> guardrail -> Typst template -> PDF
```

1. **Selector** ranks your projects, bullets and skills by how relevant they are to the JD.
2. **Rewriter** rephrases the selected bullets to use the JD's terminology, but only where the wording stays accurate.
3. **Guardrail** checks that every skill exists in the profile and every number appears in the source bullet. It also checks that no new employer, title, date or project has been introduced. If a bullet fails, it reverts to its original text and the violation is logged.
4. **Renderer** produces a single-column, one-page PDF in `data/resumes/<date>_<company>_<role>.pdf`. It also writes a JSON diff showing exactly what changed from your base resume.

---

## Approval and Applying

Each evening the Telegram bot sends a digest. Each entry shows the role, fit score, strengths, gaps and the tailored resume, with **Approve**, **Skip** and **Open JD** buttons. Entries you don't answer within 48 hours expire.

| Mode | Used for | Behaviour |
|---|---|---|
| Auto | ATS types listed in `apply.auto_apply_ats` | Fills the form, uploads the PDF, submits and saves a screenshot of the confirmation |
| Assisted | Workday, SuccessFactors, Taleo, Darwinbox, anything with a login or CAPTCHA | Opens a visible browser, pre-fills the form and waits for you to finish |

**Rules that cannot be disabled:**

- No CAPTCHA solving or bypass.
- No account creation and no password entry on your behalf.
- No duplicate applications, and `cooldown_days_same_company` is enforced.
- `daily_cap` is enforced.
- `KOSPLY_DRY_RUN=true` stops before the final submit.

---

## Notifications and Acknowledgement Matching

After every application Kosply sends a confirmation by Telegram and email (WhatsApp is optional).

Every 30 minutes the inbox watcher:

1. Fetches new Gmail messages.
2. Keeps only messages from known ATS domains or registry company domains.
3. Classifies each message as `acknowledgement`, `assessment_invite`, `interview_invite`, `rejection`, `offer` or `other`.
4. Matches the message to an application by company, role similarity and time window.
5. Updates the application status and notifies you.

If no acknowledgement arrives within `ack_timeout_hours`, Kosply alerts you.

---

## Data Model

```
Company(id, name, area, campus, careers_url, ats, ats_token, priority)
Job(id, company_id, ats_job_id, title, url, location, raw_jd, content_hash,
    first_seen_at, last_seen_at, is_open)
JobAnalysis(job_id, parsed_jd_json, is_fresher, fit_score, fit_explanation, model, prompt_version)
TailoredResume(id, job_id, pdf_path, diff_json, guardrail_violations, created_at)
Application(id, job_id, resume_id, mode, status, applied_at,
            confirmation_screenshot, form_answers_json)
InboxEmail(id, gmail_id, from_addr, subject, received_at, category, application_id)
Event(id, entity, entity_id, type, payload_json, created_at)
```

**Application lifecycle:** `discovered -> shortlisted -> approved -> applied -> acknowledged -> assessment -> interview -> offer`. The side exits are `skipped`, `failed`, `no_ack_alert` and `rejected`.

---

## CLI Reference


```bash
kosply db init                      # Create database tables
kosply registry validate            # Validate companies.yaml
kosply auth google                  # Run the Google OAuth flow
kosply discover [--company NAME] [--dry-run]
kosply analyze [--rules-only] [--limit N]  # Filter, parse and score new jobs
kosply tailor --job-id 42 | --shortlisted [--no-llm]  # Build tailored resume(s)
kosply digest [--print]             # Send or print the digest and Approve/Skip cards
kosply approvals poll               # Record button taps, expire cards after 48h
kosply approvals set 7 approve      # Approve or skip from the terminal
kosply apply --approved             # Process the approved queue (honours DRY_RUN)
kosply inbox poll                   # Check for acknowledgements, alert on missing ones
kosply leads                        # Jobs pulled from LinkedIn/Naukri alert emails
kosply status                       # Summary table
kosply sheets sync                  # Push the tracker to Google Sheets
kosply dashboard                    # Write data/dashboard.html
kosply prep --application-id 7      # Interview preparation pack (Markdown)
kosply run                          # Start the scheduler (never auto-applies)
```

---

## Scheduling

- **Built-in scheduler:** `kosply run` uses the cron expressions in `settings.yaml`.
- **System cron (macOS/Linux):**

  ```cron
  0 8,13,19 * * *  cd ~/kosply && .venv/bin/kosply discover && .venv/bin/kosply analyze
  30 19 * * *      cd ~/kosply && .venv/bin/kosply digest
  */30 * * * *     cd ~/kosply && .venv/bin/kosply inbox poll
  ```

- **Windows Task Scheduler** or a **systemd service** on a VPS running `kosply run`.

---

## Development

```bash
pytest -q                               # Tests
ruff check . --fix && ruff format .     # Lint and format
mypy src                                # Strict type checking
```

Conventions:

- Type hints everywhere. All external data goes through pydantic v2 models.
- Network calls use async `httpx`, and every adapter has fixture-based tests. CI makes no live calls; tests marked `live` are skipped.
- Prompts live in `src/kosply/llm/prompts/*.md` and are versioned.
- Pytest markers: `live` (real network) and `browser` (needs Playwright browsers).

---

## Guardrails and Terms of Service

- **Honesty:** Kosply never fabricates experience. If you are not a fit, it says so.
- **Platform terms:** LinkedIn, Naukri, Indeed and Glassdoor are never scraped or automated.
- **CAPTCHAs and logins:** always handed to you.
- **Rate limits:** crawling is polite and respects `robots.txt`.
- **Data locality:** your data stays in `data/` and `secrets/` on your machine. The LLM receives only JD text and the relevant parts of your profile, with personal contact details removed.
- **Volume:** the daily cap protects your reputation with employers.

---

## Roadmap

### Phase 0: Scaffolding (complete)
- [x] Package layout, `pyproject.toml`, ruff, mypy, pytest configuration
- [x] `.env.example`, `.gitignore`, example configuration files
- [x] Typst resume and cover letter templates
- [x] Typer entry point

### Phase 1: Discovery and digest
- [x] Config loading with pydantic
- [x] SQLite models and `db init`
- [x] Company registry: 56 companies ready; 17 pending, each with a note on why (no public endpoint, blocks headless browsers, or needs a login)
- [x] Greenhouse, Lever and Workday adapters with fixture tests
- [x] Deduplication and storage
- [x] Rule-based fresher filter
- [x] Read-only Telegram digest

### Phase 2: Analysis and tailoring
- [x] LLM client with rate limiting and retries (Gemini)
- [x] JD parser with schema validation
- [x] Fit scorer
- [x] Selector, rewriter and guardrail
- [x] Typst renderer and per-resume diff

### Phase 3: Approval and applying
- [x] Telegram Approve/Skip buttons
- [x] Greenhouse and Lever auto-apply (dry-run first)
- [x] Assisted mode for Workday and others
- [x] Daily cap, cooldown and duplicate protection
- [x] Email and Telegram confirmations

### Phase 4: Verification and tracking
- [x] Gmail OAuth and inbox poller
- [x] Email classifier and acknowledgement matcher
- [x] Google Sheets sync and `kosply status`

### Phase 5: Extensions
- [x] Ashby, SmartRecruiters, Oracle Recruiting Cloud, Phenom and Eightfold adapters; Darwinbox and others via `generic_html` selectors
- [x] Turn LinkedIn/Naukri alert emails into leads for manual review
- [x] Dashboard (static HTML, `kosply dashboard`)
- [x] Interview preparation pack per application

---

## Contributing

1. Create a feature branch, for example `git checkout -b feat/lever-adapter`.
2. Write tests alongside your code.
3. Run `ruff`, `mypy` and `pytest` before pushing.
4. Follow [Conventional Commits](https://www.conventionalcommits.org/): `feat:`, `fix:`, `docs:`, `test:`, `refactor:`.
5. Open a pull request with a short description.

---

## License and Disclaimer

Released under the MIT License. See [LICENSE](LICENSE).

Kosply is intended for personal job searching. You are responsible for following the terms of service of every website you interact with, and for the accuracy of every application submitted in your name. The authors are not affiliated with any company or platform mentioned.
