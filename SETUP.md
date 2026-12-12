# Setting up Kosply on your machine

Follow these steps in order, from a fresh clone to your first approved application. The steps assume macOS or Linux. On Windows, use WSL.

Expect about 30–45 minutes in total. Most of that is creating the API keys and writing your profile.

---

## 1. Install the prerequisites

| Tool | Why | Install |
|---|---|---|
| Python 3.11 or newer | Runs Kosply | `brew install python@3.12` or [python.org](https://www.python.org/downloads/) |
| uv | Fast installs and virtual environments | `curl -LsSf https://astral.sh/uv/install.sh \| sh` |
| git | Cloning the repo | `brew install git` |
| Typst | Renders resumes to PDF | `brew install typst` (Linux: `cargo install typst-cli` or the [releases page](https://github.com/typst/typst/releases)) |

Check them:

```bash
python3 --version   # 3.11 or newer
uv --version
typst --version
```

## 2. Clone and install

```bash
git clone https://github.com/kaustubhdev10/kosply.git
cd kosply
uv venv
source .venv/bin/activate          # do this in every new terminal
uv pip install -e ".[dev]"
playwright install chromium        # browser used for applying and some careers sites
```

Check that it works:

```bash
kosply --help
pytest -q                          # every test should pass
```

## 3. Create your private files

These files are gitignored, so they never leave your machine:

```bash
cp .env.example .env
cp config/master_profile.example.yaml config/master_profile.yaml
cp config/answer_bank.example.yaml config/answer_bank.yaml
```

## 4. Write your master profile

Open `config/master_profile.yaml` and replace the example with **your real details**:

- `personal`: name, email, phone, city and links.
- `education`: your degree, college, years and CGPA.
- `skills`: grouped lists such as languages, ML, web and tools.
- `experience` and `projects`: each has bullets, and each bullet has:
  - `id`: any unique short name, such as `p1`;
  - `text`: the bullet as it should appear on your resume;
  - `skills`: the skills this bullet shows;
  - `metrics`: any numbers in the bullet, copied exactly.
- `achievements` and `certifications`.

**This file is the only source of truth.** When Kosply tailors a resume, it can choose and reword bullets but cannot add anything that isn't here. Add every true project and skill, and the selector will pick the relevant ones for each job.

## 5. Fill in the answer bank

Edit `config/answer_bank.yaml` with your notice period, graduation year, relocation preference, expected CTC and similar answers. Kosply uses these to answer screening questions. Anything it can't answer is handed to you, never guessed.

## 6. Get the API keys and put them in `.env`

### Gemini (required for analysis and tailoring; free)
1. Go to https://aistudio.google.com/apikey and create a key.
2. In `.env`, set `GEMINI_API_KEY=...`.
3. Optional: `LLM_MODEL` (default `gemini-2.5-flash`) and `LLM_RPM` (requests per minute; keep it under your free-tier limit).

### Telegram (required for approvals)
1. In Telegram, message **@BotFather**, send `/newbot`, and copy the token.
2. Send your new bot any message.
3. Open `https://api.telegram.org/bot<TOKEN>/getUpdates` in a browser and copy `"chat":{"id": ...}`.
4. In `.env`, set `TELEGRAM_BOT_TOKEN=...` and `TELEGRAM_CHAT_ID=...`.

### Google: Gmail and Sheets (optional; needed for inbox tracking and email alerts)
1. Create a project at https://console.cloud.google.com.
2. Under **APIs & Services → Library**, enable the **Gmail API**, and the **Google Sheets API** if you want the tracker.
3. Under **OAuth consent screen**, choose External and add your own Gmail address as a test user.
4. Under **Credentials → Create credentials → OAuth client ID**, choose **Desktop app** and download the JSON.
5. Save the file as `secrets/google_credentials.json` (create the `secrets/` folder).
6. Run `kosply auth google` and approve access in the browser that opens.
7. In `.env`, set `NOTIFY_EMAIL_TO=you@example.com`.
8. For Sheets: create an empty Google Sheet and set `SHEETS_TRACKER_ID=` to the long ID in its URL.

### WhatsApp (optional)
Set `WHATSAPP_TOKEN`, `WHATSAPP_PHONE_NUMBER_ID` and `WHATSAPP_TO` from a Meta WhatsApp Cloud API app. Messages only reach you within 24 hours of you messaging the business number.

**Leave `KOSPLY_DRY_RUN=true`** until you have checked a few runs (see step 10).

## 7. Choose your targets

- **`config/settings.yaml`:**
  - target domains and title keywords;
  - `max_experience_years` (use `2` to widen the search);
  - `min_fit_score`;
  - `daily_cap` and the per-company cooldown;
  - schedules.
- **`config/companies.yaml`:** the companies to watch. Each `ats` value selects an adapter:
  - `greenhouse`, `lever`, `ashby`, `smartrecruiters`, `workday`, `oracle`, `phenom` and `eightfold` read public job APIs or pages;
  - `generic_html` uses CSS selectors.

  Entries with `ats: TODO` are skipped, and each has a note explaining what's missing. The README's *Company Registry* section explains how to find a company's ATS.

```bash
kosply db init
kosply registry validate           # shows how many companies are ready
```

## 8. Your first run

```bash
kosply discover --company "Meesho"   # one company first, to see it work
kosply discover                      # then all companies (the first run is slow, see Troubleshooting)
kosply analyze                       # rules first, then Gemini parses and scores; good fits are shortlisted
kosply tailor --shortlisted          # writes data/resumes/<date>_<company>_<role>.pdf plus a .diff.json
kosply digest --print                # check the result in the terminal
```

Open a PDF and its `.diff.json` file. The diff shows every bullet that was reworded, and any that the truth guardrail reverted.

## 9. Approve and apply

```bash
kosply digest                        # sends the digest and Approve/Skip cards to Telegram
# tap Approve or Skip in Telegram, then:
kosply approvals poll                # records your taps (cards expire after 48 hours)
kosply apply --approved              # applies to the approved jobs
```

- **Without Telegram:** run `kosply approvals set <application-id> approve`.
- **Auto mode** (only for the ATS types listed in `auto_apply_ats`) fills the form, uploads your resume and, when dry run is off, submits. It saves screenshots to `data/screenshots/`.
- **Assisted mode** (everything else) opens a visible browser with what it could fill in. You finish, submit yourself, and confirm in the terminal.
- **A CAPTCHA, a login page or an unanswered question always hands the job to you.** Kosply never solves CAPTCHAs, creates accounts or types passwords.

## 10. Going live

1. Run `kosply apply --approved` a few times with `KOSPLY_DRY_RUN=true`, and check the screenshots.
2. When you trust the results, set `KOSPLY_DRY_RUN=false` in `.env`.
3. Optionally, set `auto_apply_ats: ["greenhouse", "lever"]` in `settings.yaml`.
4. The `daily_cap` and the same-company cooldown are always enforced.

## 11. Track your applications

```bash
kosply inbox poll                    # matches acknowledgement, assessment, interview and rejection emails
kosply status                        # summary in the terminal
kosply dashboard && open data/dashboard.html
kosply sheets sync                   # optional Google Sheet mirror
kosply leads                         # jobs from LinkedIn/Naukri alert emails, for you to check by hand
kosply prep --application-id 7       # interview preparation pack (Markdown)
```

## 12. Run it automatically (optional)

```bash
kosply run
```

The scheduler discovers jobs three times a day, sends the evening digest, checks your Telegram taps every minute, and polls your inbox. **It never applies on its own**: you always run `kosply apply --approved` yourself. Keep it running in `tmux` or `screen`, or use the cron lines in the README.

---

## Troubleshooting

| Symptom | Cause and fix |
|---|---|
| `config/master_profile.yaml missing` | Do step 3. |
| `GEMINI_API_KEY is not set` | Add it to `.env` (step 6). `analyze --rules-only` works without it. |
| `typst is not installed` | Install Typst (step 1). |
| Workday companies fail with `429 Too Many Requests` | Workday's Cloudflare rate-limits your IP after many requests. Wait a few hours. Kosply already treats all Workday tenants as one host for its rate limit. Don't try to get around the block. |
| `robots.txt disallows ...` | The site asks bots not to fetch that page, and Kosply respects that. Leave the company pending. |
| The first `discover` run takes a long time | It fetches every job description at one request per second. Later runs only fetch new jobs. |
| Very few jobs survive `analyze` | Widen `max_experience_years` or the title keywords in `config/settings.yaml`. |
| `Google not connected` | Run `kosply auth google` (step 6). |
| The digest says `TELEGRAM_BOT_TOKEN / TELEGRAM_CHAT_ID not set` | Fill them in (step 6), or use `--print`. |

## Updating

```bash
git pull
uv pip install -e ".[dev]"
kosply db init                       # safe to re-run; creates any new tables
```

Never commit `.env`, `secrets/`, `data/`, `config/master_profile.yaml` or `config/answer_bank.yaml`. They are already in `.gitignore`.
