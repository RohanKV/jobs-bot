# Job Bot — Usage Guide

A CLI + dashboard tool that discovers jobs on Indian job portals, fills applications with your profile data, and waits for your approval before marking them submitted.

**Currently supported:** Naukri (search, discover, apply). Other portals are scaffolded but not fully wired.

---

## What it does

```
discover jobs → match against your profile → apply (fill forms) → you approve/reject → mark submitted
```

- Reads your **resume PDF** and **profile.yaml**
- Stores jobs and applications in **MongoDB**
- Uses **Playwright + Chrome** for login and apply (Naukri blocks headless browsers)
- Shows a **Flask dashboard** for reviewing filled applications
- For **external company sites**, keeps the browser open with a copy-paste suggestion panel

---

## Prerequisites

| Requirement | Notes |
|-------------|--------|
| Python 3.9+ | Use a virtualenv |
| MongoDB | Running locally at `mongodb://localhost:27017` (default) |
| Google Chrome | Used for Naukri login/apply (Playwright falls back to Chromium if Chrome is missing) |

---

## Installation

From the project root:

```bash
python -m venv venvtickets
source venvtickets/bin/activate   # Windows: venvtickets\Scripts\activate
pip install -r requirements.txt
python -m job_bot.cli setup       # installs Playwright Chromium (one-time)
```

Start MongoDB if it is not already running:

```bash
# macOS (Homebrew example)
brew services start mongodb-community
```

---

## Profiles

Each person has their own profile folder:

```
profile.yaml              # default profile (rohan)
resume.pdf
profiles/
  himanshu/
    profile.yaml
    resume.pdf
```

Use `--profile <id>` on every command. Examples: `rohan`, `himanshu`.

### Create or edit a profile

Profiles are **not committed to git**. Copy the template:

```bash
cp -r profiles/_example profiles/himanshu
# Edit profiles/himanshu/profile.yaml
# Add profiles/himanshu/resume.pdf
```

Or for the default root profile, create `profile.yaml` and `resume.pdf` in the project root (also gitignored).

1. Fill in **personal**, **compensation** (current/expected CTC), and **job_preferences**
2. Enable platforms under `platforms:` (only `naukri: enabled: true` works end-to-end today)

Important settings in `profile.yaml`:

```yaml
compensation:
  current_ctc:
    lpa: 13.8
  expected_ctc:
    lpa: 18
  notice_period_days: 30

bot_settings:
  headless_discover: false          # keep false for Naukri
  discover_limit_per_platform: 50
  manual_apply_timeout_seconds: 900 # 15 min wait on external apply sites
```

### Optional: Naukri login credentials

Passwords go in `.env`, **not** in `profile.yaml`:

```bash
cp .env.example .env
# Edit .env:
# NAUKRI_HIMANSHU_EMAIL=you@example.com
# NAUKRI_HIMANSHU_PASSWORD=your_password
```

Pattern: `NAUKRI_<PROFILE_ID_UPPER>_EMAIL` / `NAUKRI_<PROFILE_ID_UPPER>_PASSWORD`

---

## First-time setup (per profile)

Run these once for each profile (example: `himanshu`):

```bash
# 1. Parse resume and save profile to MongoDB
python -m job_bot.cli init --profile himanshu

# 2. Verify resume parsing (optional)
python -m job_bot.cli parse-resume --profile himanshu

# 3. Log in to Naukri (browser opens — complete login manually)
python -m job_bot.cli login --platform naukri --profile himanshu

# 4. Discover matching jobs
python -m job_bot.cli discover --platform naukri --profile himanshu
```

Login tips:

- A Chrome window opens. Enter credentials (or use `.env` auto-fill).
- **Do not close the browser** until you press **Enter** in the terminal.
- Session is saved under `sessions/naukri_<profile>/`
- To log in as a different account: `--force --reset-session`

---

## Daily workflow

### Option A — Dashboard (recommended)

```bash
python -m job_bot.cli dashboard --profile himanshu
```

Open: **http://localhost:5050/?profile=himanshu**

1. **Apply to top 5 jobs** — bulk fill, or click **Apply** on individual matched jobs
2. Chrome opens and fills Naukri forms (or redirects to company site)
3. Review applications under **Pending approval**
4. Click **Review details** → **Approve** or **Reject**

The dashboard may appear frozen while Chrome is open — that is normal. Finish in the browser, then click **Done applying** in the floating panel.

### Option B — CLI only

```bash
# List matched jobs
python -m job_bot.cli jobs --status matched --profile himanshu --limit 20

# Fill applications (opens Chrome)
python -m job_bot.cli apply --limit 5 --profile himanshu

# Review in dashboard
python -m job_bot.cli dashboard --profile himanshu
```

---

## Apply types

### Naukri Quick Apply (stays on Naukri)

- Bot clicks Apply and auto-fills CTC, notice period, cover letter where possible
- Screenshot saved to `logs/screenshots/`
- Application queued as **pending approval** in the dashboard

### Apply on company website (external redirect)

- Bot opens the company career page (e.g. Greenhouse, PyjamaHR, company site)
- Browser **stays open** until you click **Done applying** in the **Job Bot panel** (floating panel on the right)
- Panel includes copy-paste suggestions: name, email, CTC, experience, education, cover letter, resume path, etc.
- Terminal also prints the same suggestions for reference
- After **Done**, screenshot is taken and the application is queued for approval

---

## Dashboard pages

| Section | Meaning |
|---------|---------|
| **Matched jobs** | Discovered roles that fit your profile — click **Apply** here |
| **Pending approval** | Filled applications waiting for your **Approve** / **Reject** |
| **Recent activity** | History of submitted, rejected, and failed applications |
| **Review details** | Screenshot, filled fields, copy-paste suggestions, approve/reject buttons |

---

## CLI reference

```bash
python -m job_bot.cli <command> [--profile PROFILE_ID]
```

| Command | Description |
|---------|-------------|
| `setup` | Install Playwright browser (one-time) |
| `init --profile X` | Parse resume + save profile to MongoDB |
| `parse-resume --profile X` | Print parsed skills, experience, contact |
| `profiles` | List available profiles |
| `profiles --init-all` | Initialize all profiles in MongoDB |
| `login --platform naukri --profile X` | Manual Naukri login |
| `login --platform naukri --profile X --force --reset-session` | Fresh login |
| `discover --platform naukri --profile X` | Search Naukri and store matched jobs |
| `jobs --status matched --profile X` | List jobs from MongoDB |
| `apply --limit 5 --profile X` | Fill up to N matched jobs |
| `dashboard --profile X` | Start approval UI on port 5050 |

---

## Troubleshooting

### Naukri discover returns 0 jobs

- Ensure `headless_discover: false` in `profile.yaml`
- Re-login: `python -m job_bot.cli login --platform naukri --profile himanshu --force`
- Naukri shows "Access Denied" in headless mode — headed Chrome is required

### Can't type credentials during login

- Do not close the browser early; wait for the terminal prompt
- Use `--force --reset-session` if session is stale

### Browser closes immediately on external apply

- Click **Done applying** only when finished — the bot waits for that button, not terminal Enter
- Restart the dashboard after code updates

### Dashboard shows no jobs

- Run `discover` first
- Open the URL with `?profile=himanshu` (profile query param matters)
- Check: `python -m job_bot.cli jobs --status matched --profile himanshu`

### CTC warnings before discover/apply

Fill `compensation.current_ctc` and `compensation.expected_ctc` in `profile.yaml`.

### Session / login issues

```bash
python -m job_bot.cli login --platform naukri --profile himanshu --verify
```

Sessions live in `sessions/naukri_<profile>/` — delete that folder to reset cookies.

---

## Data locations

| Path | Purpose |
|------|---------|
| `sessions/naukri_<profile>/` | Browser cookies (per profile) |
| `logs/screenshots/` | Application screenshots |
| MongoDB `job_bot` DB | `profiles`, `jobs`, `applications`, `search_runs` |

---

## Quick reference (Himanshu example)

```bash
source venvtickets/bin/activate

python -m job_bot.cli init --profile himanshu
python -m job_bot.cli login --platform naukri --profile himanshu
python -m job_bot.cli discover --platform naukri --profile himanshu
python -m job_bot.cli dashboard --profile himanshu
# → http://localhost:5050/?profile=himanshu
# → Apply jobs → fill in Chrome → Done → Approve in dashboard
```

---

## Limitations (current)

- Only **Naukri** is fully implemented for discover + apply
- **External ATS sites** require manual form filling (suggestions provided; no auto-fill per ATS)
- **Approve** in the dashboard updates status in MongoDB; actual Naukri submit on approve is not fully automated yet
- One Naukri session per profile — use separate profiles for different accounts
