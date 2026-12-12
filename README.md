# 🚀 Kosply

> An AI job-hunting agent for freshers in Bengaluru. It finds entry-level **Software Development, ML/DL, Data Science and AI** openings at companies in **Whitefield, Marathahalli, Bellandur and Manyata Tech Park**, tailors your resume truthfully for each role, applies (with your approval), and confirms every application by email/Telegram — then double-checks that the company actually acknowledged it.

![Status](https://img.shields.io/badge/status-in%20development-orange)
![Python](https://img.shields.io/badge/python-3.11%2B-blue)
![License](https://img.shields.io/badge/license-MIT-green)

---

## 📑 Table of Contents

1. [Why this project exists](#-why-this-project-exists)
2. [Features](#-features)
3. [How it works](#-how-it-works)
4. [Architecture](#-architecture)
5. [Tech stack](#-tech-stack)
6. [Project structure](#-project-structure)
7. [Getting started](#-getting-started)
8. [Configuration](#-configuration)
9. [The master profile (your source of truth)](#-the-master-profile-your-source-of-truth)
10. [Company registry](#-company-registry)
11. [Job discovery adapters](#-job-discovery-adapters)
12. [JD analysis, fresher filter & fit scoring](#-jd-analysis-fresher-filter--fit-scoring)
13. [Resume tailoring](#-resume-tailoring)
14. [Approval flow](#-approval-flow)
15. [Applier](#-applier)
16. [Notifications](#-notifications)
17. [Acknowledgement matching](#-acknowledgement-matching)
18. [Staying on the free tier](#-staying-on-the-free-tier)
19. [Data model](#-data-model)
20. [CLI usage](#-cli-usage)
21. [Scheduling](#-scheduling)
22. [Testing](#-testing)
23. [Guardrails, ethics & terms of service](#-guardrails-ethics--terms-of-service)
24. [Roadmap](#-roadmap)
25. [Working on this repo with Claude Code](#-working-on-this-repo-with-claude-code)
26. [Contributing](#-contributing)
27. [License & disclaimer](#-license--disclaimer)

---

## 💡 Why this project exists

Job hunting as a fresher in Bengaluru is a volume game played against strict filters:

- Hundreds of companies sit inside a few tech parks, each with its own careers page and its own ATS (Workday, Greenhouse, Lever, SuccessFactors, Darwinbox…).
- Fresher openings appear and close fast.
- Generic resumes get filtered out by ATS keyword matching; mass-applying with a bad resume can lock you out of a company for 3–6 months.

**Kosply** automates the boring parts (finding, filtering, tailoring, tracking, confirming) while keeping a human in the loop for the parts that matter (what gets sent, and where).

### Design principles

| Principle | What it means in practice |
|---|---|
| **Truth over keywords** | The tailoring engine can only use facts from your master profile. It never invents skills, projects or numbers. |
| **Quality over volume** | Daily application cap (default 12). Only jobs above a fit threshold are considered. |
| **Human in the loop** | Every application is approved by you until you explicitly enable auto mode for specific ATS types. |
| **Respect the platforms** | No scraping or automation of LinkedIn/Naukri/Indeed. No CAPTCHA bypassing. Polite rate limits. |
| **Verifiable** | Every application is matched to a company acknowledgement email or flagged. |

---

## ✨ Features

- 🏢 **Location-aware company registry** — companies mapped to campuses (ITPL/EPIP Whitefield, ORR Marathahalli–Bellandur, Manyata Embassy Business Park).
- 🔎 **Multi-ATS job discovery** — adapters for Greenhouse, Lever, Ashby, SmartRecruiters, Workday and generic HTML career pages.
- 🧠 **LLM-powered JD parsing** — extracts experience required, must-have/nice-to-have skills, eligibility (degree, batch year), location and work mode.
- 🎓 **Fresher filter** — keeps 0–2 year roles, Graduate Engineer Trainee, SDE-1, Associate Engineer, ML/AI Engineer I, entry-level Data Analyst/Scientist, PPO internships.
- 📊 **Fit scoring** — 0–100 score against your profile, with an explanation.
- 📝 **Truthful resume tailoring** — selects and rephrases your real experience to match each JD; outputs a one-page ATS-friendly PDF.
- ✅ **One-tap approval** — daily Telegram digest with Approve / Skip buttons.
- 🤖 **Applier** — full auto for simple ATS forms; assisted (pre-filled, you finish) for complex portals.
- 📬 **Confirmations** — email + Telegram message after every application.
- 💸 **100% free stack** — Gemini API free tier, Telegram, Gmail API, Google Sheets, Typst, GitHub. No paid services required.
- 🔁 **Acknowledgement matching** — watches your Gmail for the company's "we received your application" email; alerts you if none arrives in 48h.
- 📈 **Tracker** — SQLite database + optional Google Sheets sync.

---

## ⚙️ How it works

```
1. DISCOVER   → poll careers pages of companies in your target areas (2–3× per day)
2. NORMALIZE  → clean, dedupe, store new jobs
3. ANALYZE    → LLM parses each JD into structured fields
4. FILTER     → keep fresher roles in your target domains
5. SCORE      → fit score vs your master profile; drop below threshold
6. TAILOR     → generate a truthful, job-specific resume PDF + screening answers
7. APPROVE    → you get a digest; tap Approve or Skip
8. APPLY      → bot submits (or pre-fills and hands off)
9. CONFIRM    → you get an email + Telegram confirmation
10. VERIFY    → inbox watcher matches the company's acknowledgement email
11. TRACK     → status updates: Applied → Acknowledged → OA → Interview → Offer/Rejected
```

---

## 🏗 Architecture

```mermaid
flowchart LR
    A[Company Registry<br/>companies.yaml] --> B[Discovery Adapters<br/>Greenhouse / Lever / Workday / HTML]
    B --> C[Normalizer & Deduper]
    C --> D[(SQLite DB)]
    D --> E[JD Analyzer<br/>LLM]
    E --> F[Fresher Filter + Fit Scorer]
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

Every stage reads from and writes to the database, so each stage can be run, re-run and tested independently.

---

## 🧰 Tech stack

| Layer | Choice | Why |
|---|---|---|
| Language | Python 3.11+ | Ecosystem for scraping, LLMs, automation |
| Dependency mgmt | [uv](https://github.com/astral-sh/uv) (or pip + venv) | Fast, reproducible |
| HTTP | `httpx` | Async, timeouts, retries |
| HTML parsing | `selectolax` / `BeautifulSoup4` | Fast and forgiving |
| Browser automation | `Playwright` | Reliable form filling, headed mode for handoff |
| Database | SQLite via `SQLModel` | Zero setup; swap to Postgres later |
| LLM | Google Gemini API, free tier (`google-genai` SDK), behind a pluggable client | JD parsing, scoring, tailoring at zero cost |
| LLM fallback (optional) | [Ollama](https://ollama.com) running a local model | Fully offline, no rate limits, if your laptop has the RAM |
| Validation | `pydantic` v2 | Typed configs and LLM outputs |
| Resume rendering | [Typst](https://typst.app) (LaTeX optional) | Clean, ATS-friendly PDFs, fast compile |
| Approval & alerts | Telegram Bot API (`python-telegram-bot`) | Free, instant, inline buttons |
| Email | Gmail API | Send confirmations + read acknowledgements |
| Tracker sync | Google Sheets API (`gspread`) | Easy to view on phone |
| Scheduling | `APScheduler` or cron | Simple, local |
| CLI | `Typer` | Friendly commands |
| Logging | `loguru` | Readable logs |
| Testing | `pytest`, `respx`, `pytest-playwright` | Unit + HTTP mocks + browser tests |
| Lint/format | `ruff`, `mypy` | Consistent code |

---

## 📁 Project structure

```
kosply/
├── README.md
├── CLAUDE.md                     # Instructions for Claude Code (see below)
├── LICENSE
├── pyproject.toml
├── .env.example                  # Copy to .env — never commit .env
├── .gitignore
├── config/
│   ├── settings.yaml             # Thresholds, caps, schedules, target roles
│   ├── companies.yaml            # Company registry (area, careers URL, ATS)
│   ├── master_profile.yaml       # YOUR facts — gitignored; example provided
│   ├── master_profile.example.yaml
│   └── answer_bank.yaml          # Standard screening answers — gitignored
├── templates/
│   └── resume/
│       ├── resume.typ            # Typst resume template
│       └── cover_letter.typ
├── src/kosply/
│   ├── __init__.py
│   ├── cli.py                    # Typer entrypoint: `kosply ...`
│   ├── config.py                 # Loads settings + env with pydantic
│   ├── db/
│   │   ├── models.py             # Company, Job, Application, Ack, Event
│   │   └── session.py
│   ├── registry/
│   │   └── loader.py             # Loads and validates companies.yaml
│   ├── discovery/
│   │   ├── base.py               # Adapter interface
│   │   ├── greenhouse.py
│   │   ├── lever.py
│   │   ├── ashby.py
│   │   ├── smartrecruiters.py
│   │   ├── workday.py
│   │   ├── generic_html.py       # Playwright/selector-based fallback
│   │   └── runner.py             # Runs adapters, dedupes, saves
│   ├── analysis/
│   │   ├── jd_parser.py          # LLM → structured JD
│   │   ├── fresher_filter.py
│   │   └── scorer.py             # Fit score + explanation
│   ├── tailoring/
│   │   ├── selector.py           # Picks relevant projects/bullets
│   │   ├── rewriter.py           # LLM rephrasing within facts
│   │   ├── guardrail.py          # Rejects anything not in master profile
│   │   ├── renderer.py           # Typst → PDF
│   │   └── answers.py            # Screening answers from answer bank
│   ├── approval/
│   │   └── telegram_bot.py       # Digest + Approve/Skip buttons
│   ├── apply/
│   │   ├── base.py
│   │   ├── greenhouse_apply.py
│   │   ├── lever_apply.py
│   │   └── assisted.py           # Pre-fill & hand off to user
│   ├── notify/
│   │   ├── email.py
│   │   └── telegram.py
│   ├── inbox/
│   │   ├── gmail_client.py
│   │   ├── classifier.py         # ack / OA / interview / rejection
│   │   └── matcher.py            # Email ↔ application matching
│   ├── tracker/
│   │   └── sheets_sync.py
│   ├── llm/
│   │   ├── client.py             # Provider-agnostic wrapper
│   │   └── prompts/              # Versioned prompt files (.md)
│   └── scheduler.py
├── data/                         # gitignored: db, generated resumes, logs
│   ├── kosply.db
│   ├── resumes/
│   └── logs/
└── tests/
    ├── fixtures/                 # Sample JDs, ATS JSON responses, emails
    ├── test_discovery.py
    ├── test_fresher_filter.py
    ├── test_guardrail.py
    ├── test_matcher.py
    └── test_renderer.py
```

---

## 🏁 Getting started

### Prerequisites

- Python **3.11+**
- Git
- [uv](https://github.com/astral-sh/uv) (recommended) — or plain `pip` + `venv`
- [Typst](https://github.com/typst/typst) CLI (for PDF rendering)
- A Telegram account (for the approval bot)
- A Google account (Gmail API + optional Sheets)
- A free Gemini API key from [Google AI Studio](https://aistudio.google.com/apikey) (no billing account needed)

### 1. Clone

```bash
git clone https://github.com/kaustubhdev10/kosply.git
cd kosply
```

### 2. Create the environment and install

**With uv (recommended):**
```bash
uv venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
uv pip install -e ".[dev]"
```

**With pip:**
```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
```

### 3. Install Playwright browsers

```bash
playwright install chromium
```

### 4. Install Typst

```bash
# macOS
brew install typst
# Windows
winget install --id Typst.Typst
# Linux (or any OS with Rust)
cargo install --locked typst-cli
```

### 5. Configure

```bash
cp .env.example .env
cp config/master_profile.example.yaml config/master_profile.yaml
cp config/answer_bank.example.yaml config/answer_bank.yaml
```
Fill in the values (see [Configuration](#-configuration)).

### 6. Initialise the database

```bash
kosply db init
```

### 7. First run (dry run — nothing is submitted)

```bash
kosply discover --dry-run
kosply analyze
kosply digest --print
```

---

## 🔧 Configuration

### `.env`

```dotenv
# LLM
LLM_PROVIDER=gemini                  # gemini | ollama
GEMINI_API_KEY=                      # from aistudio.google.com/apikey
GEMINI_MODEL_FAST=                   # a Flash-Lite model id, for JD parsing/filtering
GEMINI_MODEL_SMART=                  # a Flash model id, for scoring/tailoring
# check current model ids + your free limits in AI Studio
LLM_MAX_REQUESTS_PER_MINUTE=8        # stay below your free-tier RPM
LLM_MAX_REQUESTS_PER_DAY=200         # stay below your free-tier RPD
OLLAMA_MODEL=                        # optional local fallback, e.g. a small instruct model

# Telegram
TELEGRAM_BOT_TOKEN=123456:ABC...
TELEGRAM_CHAT_ID=123456789

# Gmail / Google
GOOGLE_CREDENTIALS_FILE=secrets/google_credentials.json
GOOGLE_TOKEN_FILE=secrets/google_token.json
NOTIFY_EMAIL_TO=you@example.com

# Google Sheets (optional)
SHEETS_TRACKER_ID=


# Runtime
KOSPLY_ENV=dev
KOSPLY_DRY_RUN=true                # keep true until you trust the pipeline
```

### `config/settings.yaml`

```yaml
search:
  target_domains: [software_development, machine_learning, deep_learning, data_science, artificial_intelligence]
  include_title_keywords:
    - "software engineer"
    - "sde"
    - "associate engineer"
    - "graduate engineer trainee"
    - "trainee"
    - "machine learning"
    - "ml engineer"
    - "ai engineer"
    - "data scientist"
    - "data analyst"
    - "deep learning"
    - "nlp"
    - "computer vision"
    - "intern"
  exclude_title_keywords: ["senior", "sr.", "lead", "staff", "principal", "manager", "architect", "director"]
  max_experience_years: 1          # accept roles requiring <= this (0–1 by default; set 2 to widen)
  locations: ["bengaluru", "bangalore"]
  work_modes: [onsite, hybrid, remote]

scoring:
  min_fit_score: 65

apply:
  daily_cap: 12
  auto_apply_ats: []               # e.g. ["greenhouse", "lever"] once you trust it
  cooldown_days_same_company: 30

schedule:
  discover_cron: "0 8,13,19 * * *" # 8am, 1pm, 7pm IST
  digest_cron: "30 19 * * *"
  inbox_poll_minutes: 30
  ack_timeout_hours: 48
```

> 🔒 **Never commit** `.env`, `secrets/`, `config/master_profile.yaml`, `config/answer_bank.yaml` or `data/`. They are in `.gitignore`.

---

## 👤 The master profile (your source of truth)

The tailoring engine can **only** use what is in this file. Write every true fact about yourself here — more is better; the selector picks what's relevant.

```yaml
# config/master_profile.example.yaml
personal:
  name: "Your Name"
  email: "you@example.com"
  phone: "+91-XXXXXXXXXX"
  location: "Bengaluru, Karnataka"
  links:
    github: "https://github.com/you"
    linkedin: "https://linkedin.com/in/you"
    portfolio: ""

education:
  - degree: "B.E. Computer Science"
    institution: "Your College"
    start: 2021
    end: 2025
    cgpa: 8.2
    coursework: ["Data Structures", "DBMS", "Operating Systems", "Machine Learning"]

skills:
  languages: ["Python", "Java", "SQL", "JavaScript"]
  ml_dl: ["scikit-learn", "PyTorch", "TensorFlow", "Hugging Face Transformers"]
  data: ["Pandas", "NumPy", "Matplotlib", "Power BI"]
  web: ["React", "FastAPI", "Node.js"]
  tools: ["Git", "Docker", "Linux", "AWS (EC2, S3)"]

experience:
  - id: exp_intern_1
    role: "Software Engineering Intern"
    company: "Company"
    start: "2024-06"
    end: "2024-08"
    bullets:
      - id: b1
        text: "Built a FastAPI service that reduced report generation time from 10 min to 40 s."
        skills: ["Python", "FastAPI", "SQL"]
        metrics: ["10 min → 40 s"]

projects:
  - id: proj_rag
    name: "RAG-based Document Q&A"
    link: "https://github.com/you/rag-qa"
    bullets:
      - id: p1
        text: "Built a retrieval-augmented QA system over 2,000 PDFs using LangChain and FAISS."
        skills: ["Python", "LangChain", "FAISS", "LLMs"]
        metrics: ["2,000 PDFs"]

achievements:
  - "Top 5% in XYZ Hackathon 2024"

certifications:
  - "Deep Learning Specialization — Coursera"
```

### `config/answer_bank.yaml`

```yaml
notice_period: "Immediate"
graduation_year: 2025
willing_to_relocate: true
preferred_locations: ["Bengaluru"]
expected_ctc_lpa: "As per company standards"
work_authorization_india: true
current_ctc: "Fresher"
how_did_you_hear: "Company careers page"
```

---

## 🏢 Company registry

`config/companies.yaml` lists the companies to watch. The **ATS type** decides which adapter is used.

```yaml
- name: "Example Corp"
  area: whitefield              # whitefield | marathahalli | bellandur | manyata
  campus: "ITPL"
  careers_url: "https://boards.greenhouse.io/examplecorp"
  ats: greenhouse
  ats_token: "examplecorp"      # board token / tenant id, depends on ATS
  priority: high                # high | medium | low

- name: "Another Co"
  area: manyata
  campus: "Manyata Embassy Business Park"
  careers_url: "https://anotherco.wd5.myworkdayjobs.com/External"
  ats: workday
  ats_token: { tenant: "anotherco", site: "External", host: "wd5" }
  priority: medium
```

### Building the list

1. Collect tenant lists for each tech park (park websites, Google Maps "companies in <park>", LinkedIn company search filtered by Bengaluru).
2. Open each company's careers page and **identify the ATS** from the URL:
   - `boards.greenhouse.io/...` or `job-boards.greenhouse.io/...` → `greenhouse`
   - `jobs.lever.co/...` → `lever`
   - `jobs.ashbyhq.com/...` → `ashby`
   - `jobs.smartrecruiters.com/...` / `careers.smartrecruiters.com/...` → `smartrecruiters`
   - `*.myworkdayjobs.com/...` → `workday`
   - `*.darwinbox.in`, `*.keka.com`, `*.zohorecruit.in`, SuccessFactors, Taleo, iCIMS → `generic_html`
3. Run `kosply registry validate` to check every entry resolves.

> Tip: Aim for 80–150 companies. Mark the ones you'd genuinely love to join as `priority: high` — they get pinged first in the digest.

---

## 🔎 Job discovery adapters

Every adapter implements the same interface:

```python
class DiscoveryAdapter(Protocol):
    ats: str
    async def fetch_jobs(self, company: Company) -> list[RawJob]: ...
```

| ATS | Source (public endpoints) | Notes |
|---|---|---|
| Greenhouse | `GET https://boards-api.greenhouse.io/v1/boards/{token}/jobs?content=true` | Clean JSON, includes full JD |
| Lever | `GET https://api.lever.co/v0/postings/{company}?mode=json` | Clean JSON |
| Ashby | `GET https://api.ashbyhq.com/posting-api/job-board/{org}` | Clean JSON |
| SmartRecruiters | `GET https://api.smartrecruiters.com/v1/companies/{id}/postings` | Paginated JSON |
| Workday | `POST https://{tenant}.{host}.myworkdayjobs.com/wday/cxs/{tenant}/{site}/jobs` | JSON used by the careers site; paginate with `offset`/`limit`, filter by location facet |
| Generic HTML | Playwright + CSS selectors from `companies.yaml` | Fallback for everything else |

**Politeness rules (enforced in `discovery/base.py`):**
- Respect `robots.txt` for HTML pages.
- Max 1 request/second per host, randomized jitter.
- Identify with a clear User-Agent.
- Cache responses; only fetch JD details for new job IDs.

**Deduplication:** jobs are keyed by `(company_id, ats_job_id)`; a content hash catches reposts with new IDs.

**Not supported by design:** LinkedIn, Naukri, Indeed, Glassdoor scraping or automation (ToS). Use their own email job alerts — the inbox module can optionally parse those alert emails into leads for manual review.

---

## 🧠 JD analysis, fresher filter & fit scoring

### JD parser output (pydantic model)

```python
class ParsedJD(BaseModel):
    title: str
    seniority: Literal["intern", "fresher", "junior", "mid", "senior", "unknown"]
    min_experience_years: float | None
    max_experience_years: float | None
    must_have_skills: list[str]
    nice_to_have_skills: list[str]
    domains: list[str]                 # e.g. ["machine_learning", "data_science"]
    eligibility: Eligibility            # degree, batch years, CGPA cutoff
    location: str | None
    work_mode: Literal["onsite", "hybrid", "remote", "unknown"]
    deadline: date | None
    red_flags: list[str]               # e.g. "bond of 3 years", "training fee"
```

The LLM is called with a strict JSON schema; invalid output is retried once, then the job is flagged for manual review.

### Fresher filter (rules first, LLM second)

1. Title contains an exclude keyword → drop.
2. `min_experience_years > max_experience_years` setting → drop.
3. Domain not in target domains → drop.
4. Batch-year eligibility excludes you → drop.
5. **Red flags** (training fees, long bonds, "pay to apply") → drop and warn.

### Fit score (0–100)

| Component | Weight |
|---|---|
| Must-have skill coverage | 45% |
| Nice-to-have skill coverage | 15% |
| Domain match | 15% |
| Project relevance (semantic similarity) | 15% |
| Eligibility & location | 10% |

The scorer also returns a one-paragraph **"why this fits / gaps"** explanation that appears in the digest.

---

## 📝 Resume tailoring

```
master_profile.yaml ─► selector ─► rewriter (LLM) ─► guardrail ─► Typst template ─► PDF
```

1. **Selector** ranks projects, experience bullets and skills by relevance to the JD.
2. **Rewriter** rephrases selected bullets to mirror JD terminology **only when accurate** (e.g., "built an API" → "built a REST API with FastAPI" if FastAPI is listed for that bullet).
3. **Guardrail** (`tailoring/guardrail.py`) verifies:
   - Every skill in the output exists in the master profile.
   - Every metric/number in the output exists in the source bullet.
   - No new employers, titles, dates or projects appear.
   - Any violation → the bullet is reverted to its original text and the event is logged.
4. **Renderer** produces a single-column, one-page PDF with standard section headings (ATS-parsable).
5. Output: `data/resumes/<date>_<company>_<role>.pdf` plus a JSON diff showing exactly what changed vs your base resume.

Also generated: optional short cover letter and screening answers (from `answer_bank.yaml`; unknown questions are flagged for you, never guessed).

---

## ✅ Approval flow

Every evening (configurable) the Telegram bot sends a digest:

```
🟢 SDE-1 — Example Corp (Whitefield, ITPL)
Fit: 82/100 · 0–1 yrs · Hybrid
Why: Python, FastAPI, SQL match; your RAG project fits their GenAI team.
Gaps: Kubernetes (nice-to-have)
📄 Resume: Example_SDE1.pdf
[✅ Approve] [⏭ Skip] [🔗 Open JD]
```

- **Approve** → queued for the applier.
- **Skip** → never shown again.
- No response in 48h → expires (openings move fast; stale queues are useless).

---

## 🤖 Applier

| Mode | Used for | Behaviour |
|---|---|---|
| **Auto** | ATS types listed in `apply.auto_apply_ats` (e.g. Greenhouse, Lever) | Fills form, uploads PDF, answers from answer bank, submits, screenshots confirmation page |
| **Assisted** | Workday, SuccessFactors, Taleo, Darwinbox, anything with login/CAPTCHA | Opens a headed browser, pre-fills what it can, pauses and pings you to finish |

**Hard rules (cannot be disabled):**
- Never solves or bypasses CAPTCHAs — hands off to you.
- Never creates accounts or enters passwords on your behalf — you do that during assisted mode.
- Never applies twice to the same `(company, role)`; respects `cooldown_days_same_company`.
- Enforces `daily_cap`.
- `KOSPLY_DRY_RUN=true` stops right before the submit click.

Each submission stores: timestamp, resume version, form answers, confirmation screenshot, and confirmation page text.

---

## 🔔 Notifications

After every application:

```
✅ Applied: SDE-1 @ Example Corp
📍 Whitefield · Fit 82
📄 Resume v: 2026-12-12_examplecorp_sde1.pdf
🔗 <job link>
⏳ Waiting for company acknowledgement…
```

| Channel | Setup |
|---|---|
| **Telegram** (recommended) | Talk to [@BotFather](https://t.me/BotFather) → `/newbot` → copy token. Send your bot a message, then get your chat ID from `https://api.telegram.org/bot<TOKEN>/getUpdates`. |
| **Email** | Gmail API OAuth (see below). Sends to `NOTIFY_EMAIL_TO`. |

### Gmail API setup

1. Go to Google Cloud Console → create a project.
2. Enable **Gmail API** (and **Google Sheets API** if using the tracker sync).
3. Configure the OAuth consent screen (External, add yourself as a test user).
4. Create **OAuth client ID** → Desktop app → download JSON to `secrets/google_credentials.json`.
5. Run `kosply auth google` — a browser opens; approve; a token is saved to `secrets/google_token.json`.

Scopes used: `gmail.send`, `gmail.readonly` (and `spreadsheets` if enabled). Nothing else.

---

## 🔁 Acknowledgement matching

The inbox watcher polls Gmail every 30 minutes:

1. **Fetch** new emails from the last poll window.
2. **Pre-filter** by sender domain: known ATS domains (`greenhouse.io`, `lever.co`, `myworkday.com`, `smartrecruiters.com`, `ashbyhq.com`, `successfactors`, `darwinbox`, …) **or** a company domain in the registry.
3. **Classify** (rules + LLM): `acknowledgement`, `assessment_invite`, `interview_invite`, `rejection`, `offer`, `other`.
4. **Match** to an application using company name/domain, role title similarity and time window.
5. **Update** application status and notify you.

```
✅ Acknowledged: SDE-1 @ Example Corp (received 11:42, 2h after applying)
⚠️ No acknowledgement after 48h: ML Engineer @ Another Co — check the portal.
🎯 Assessment invite: Data Analyst @ Third Co — deadline 15 Dec
```

Unmatched recruiting emails are listed in the digest for manual linking: `kosply inbox link <email_id> <application_id>`.

---

## 💸 Staying on the free tier

Kosply is designed to run at **zero cost**. The only resource with real limits is the Gemini free tier, so the pipeline is built to use as few LLM calls as possible.

| Technique | Where | Effect |
|---|---|---|
| **Rules before LLM** | `analysis/fresher_filter.py` runs title/keyword/experience rules first | Most jobs are rejected without any LLM call |
| **Only new jobs** | Discovery stores a content hash per job | A JD is never parsed twice |
| **Two model sizes** | Flash-Lite for parsing/filtering, Flash for scoring/tailoring | Saves the stronger model's quota for the steps that need it |
| **Batching** | Up to 5 short JDs parsed in one request | Fewer requests per day |
| **Tailor only approved jobs** | Resume is generated *after* the fit score passes and you shortlist it | No quota spent on jobs you'd skip |
| **Client-side rate limiter** | `llm/client.py` enforces `LLM_MAX_REQUESTS_PER_MINUTE` / `_PER_DAY` | Never hits a hard 429 storm |
| **Backoff + resume** | On `429 RESOURCE_EXHAUSTED`, wait and retry; unfinished jobs carry over to the next run | Nothing is lost when the daily quota runs out |
| **Local fallback** | `LLM_PROVIDER=ollama` | Unlimited, offline, slower |

Rough budget: ~150 new jobs/day → ~30 survive rules → ~6–8 batched parse calls + ~30 scoring calls + ~10 tailoring calls ≈ **50 requests/day**, comfortably inside typical free-tier limits. Check your project's actual limits in AI Studio; they vary by model and change over time.

> ⚠️ **Privacy note:** on the free tier, Google may use your prompts and responses to improve its products. Kosply only sends job descriptions and the relevant parts of your master profile — never your phone number, email, or address (the client strips the `personal:` block before every call).

### Other free pieces

| Need | Free option |
|---|---|
| Notifications & approvals | Telegram Bot API |
| Email confirmations & ack matching | Gmail API (personal Google account) |
| Tracker | Google Sheets API, or just SQLite + `kosply status` |
| PDF rendering | Typst (open source) |
| Hosting | Your own laptop/PC with the built-in scheduler; or an always-free cloud VM if you want it running 24/7 |
| Code & CI | GitHub (public repo) + GitHub Actions for tests |

---

## 🗃 Data model

```
Company(id, name, area, campus, careers_url, ats, ats_token, priority)
Job(id, company_id, ats_job_id, title, url, location, raw_jd, content_hash,
    first_seen_at, last_seen_at, is_open)
JobAnalysis(job_id, parsed_jd_json, is_fresher, fit_score, fit_explanation, model, prompt_version)
TailoredResume(id, job_id, pdf_path, diff_json, guardrail_violations, created_at)
Application(id, job_id, resume_id, mode[auto|assisted], status, applied_at,
            confirmation_screenshot, form_answers_json)
InboxEmail(id, gmail_id, from_addr, subject, received_at, category, application_id)
Event(id, entity, entity_id, type, payload_json, created_at)   # audit log
```

**Application status lifecycle:**

```
discovered → shortlisted → approved → applied → acknowledged → assessment → interview → offer
                     ↘ skipped          ↘ failed     ↘ no_ack_alert              ↘ rejected
```

---

## 💻 CLI usage

```bash
kosply db init                      # create tables
kosply registry validate            # check companies.yaml
kosply discover [--company NAME] [--dry-run]
kosply analyze                      # parse + filter + score new jobs
kosply tailor --job-id 42           # build resume for one job
kosply digest [--print]             # send (or print) approval digest
kosply apply --approved             # process approved queue
kosply inbox poll                   # check for acknowledgements
kosply status                       # summary table in terminal
kosply sheets sync                  # push tracker to Google Sheets
kosply run                          # start the scheduler (all of the above)
```

---

## ⏰ Scheduling

**Option A — built-in scheduler**
```bash
kosply run
```
Uses the cron expressions in `settings.yaml` (IST).

**Option B — system cron (Linux/macOS)**
```cron
0 8,13,19 * * *  cd ~/kosply && .venv/bin/kosply discover && .venv/bin/kosply analyze
30 19 * * *      cd ~/kosply && .venv/bin/kosply digest
*/30 * * * *     cd ~/kosply && .venv/bin/kosply inbox poll
```

**Option C — Windows Task Scheduler** running `kosply run` at logon.

**Option D — a small VPS** (always on) with `systemd` running `kosply run`.

---

## 🧪 Testing

```bash
pytest                         # all tests
pytest tests/test_guardrail.py -v
ruff check . && ruff format .
mypy src
```

- Discovery adapters are tested against saved JSON fixtures (no live calls in CI).
- The guardrail has property-style tests: any skill/metric not in the profile must be rejected.
- The ack matcher is tested with anonymised sample emails in `tests/fixtures/emails/`.
- Applier tests run against a local mock form (`tests/fixtures/mock_ats/`) with Playwright.

---

## 🛡 Guardrails, ethics & terms of service

- **Honesty:** the tool will not fabricate experience. If you aren't a fit, it tells you why instead of disguising it.
- **Platform ToS:** LinkedIn, Naukri, Indeed and similar platforms prohibit automated access. This project does not scrape or automate them.
- **CAPTCHAs and logins:** always handed to you. Never bypassed.
- **Rate limits:** polite crawling; respects `robots.txt` for HTML pages.
- **Your data:** stays on your machine (`data/`, `secrets/`). Only JD text and the relevant parts of your profile are sent to the LLM API.
- **Volume:** daily cap exists to protect your reputation with companies. Raise it carefully.

---

## 🗺 Roadmap

### Phase 1 — Discovery & digest (Week 1–2)
- [ ] Project scaffolding (`pyproject.toml`, ruff, pytest, pre-commit)
- [ ] Config loading with pydantic
- [ ] SQLite models + `db init`
- [ ] `companies.yaml` with first 30 companies
- [ ] Greenhouse, Lever, Workday adapters
- [ ] Dedupe + storage
- [ ] Rule-based fresher filter
- [ ] Telegram digest (read-only)

### Phase 2 — Analysis & tailoring (Week 3)
- [ ] Gemini client with rate limiter, retries and Ollama fallback
- [ ] LLM JD parser with schema validation
- [ ] Fit scorer + explanation
- [ ] Master profile schema + example
- [ ] Selector, rewriter, guardrail
- [ ] Typst resume template + renderer
- [ ] Diff report per resume

### Phase 3 — Approval & applying (Week 4)
- [ ] Telegram Approve/Skip buttons
- [ ] Greenhouse & Lever auto-apply (dry-run first)
- [ ] Assisted mode for Workday & others
- [ ] Daily cap, cooldown, duplicate protection
- [ ] Email + Telegram confirmations

### Phase 4 — Verification & tracking (Week 5)
- [ ] Gmail OAuth + inbox poller
- [ ] Email classifier
- [ ] Ack matcher + 48h alerts
- [ ] Google Sheets sync
- [ ] `kosply status` dashboard

### Phase 5 — Nice to have
- [ ] Ashby, SmartRecruiters, Darwinbox adapters
- [ ] Parse LinkedIn/Naukri **alert emails** into leads (manual apply)
- [ ] Referral finder: suggest people to ask for referrals (you send messages yourself)
- [ ] Simple web dashboard (FastAPI + React)
- [ ] Interview-prep pack per application (company summary + likely topics)

---

## 🤝 Working on this repo with Claude Code

This repo is set up to be developed with [Claude Code](https://code.claude.com/docs/en/vs-code) in VS Code.

### Recommended `CLAUDE.md` (commit this at repo root)

```markdown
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

## LLM
- Use the Gemini free tier via `google-genai`; all calls go through `src/kosply/llm/client.py` (rate limiter, retries, provider switch).
- Minimise LLM calls: rules first, cache by content hash, batch where possible.
- Strip the `personal:` block from the profile before any LLM call.

## Hard rules
- The tailoring engine must never add skills, metrics, employers or projects not in master_profile.yaml.
- No scraping/automation of LinkedIn, Naukri, Indeed, Glassdoor.
- Never implement CAPTCHA solving or bypass.
- Applier must respect DRY_RUN, daily_cap and cooldown.
```

### Suggested first prompts

1. *"Read README.md and scaffold the project structure, pyproject.toml, ruff/pytest config and .gitignore. Don't implement features yet."*
2. *"Implement config loading and the SQLModel data models from the README, with tests."*
3. *"Implement the Greenhouse discovery adapter with fixture-based tests."*
4. *"Implement the rule-based fresher filter using settings.yaml, with tests."*

Work one roadmap item at a time, review every diff, run tests, then commit.

---

## 🙌 Contributing

1. Fork and create a feature branch: `git checkout -b feat/lever-adapter`
2. Write tests first where possible.
3. Run `ruff`, `mypy`, `pytest` before pushing.
4. Use [Conventional Commits](https://www.conventionalcommits.org/): `feat:`, `fix:`, `docs:`, `test:`, `refactor:`.
5. Open a PR with a short description and screenshots/logs if relevant.

---

## 📄 License & disclaimer

MIT License — see [LICENSE](LICENSE).

This project is for **personal job searching**. You are responsible for complying with the terms of service of every website you interact with, and for the accuracy of every application submitted in your name. The authors are not affiliated with any company or job platform mentioned.

---

<p align="center">Built in Bengaluru 🌆 — good luck with the hunt!</p>