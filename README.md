# Job Bot

Automated job discovery and application assistant for Indian job portals. Discovers matching roles, fills application forms with your profile data, and queues them for human approval before submit.

**Status:** Naukri is fully supported (discover + apply). Other portals are planned.

## Quick start

```bash
python -m venv venvtickets
source venvtickets/bin/activate
pip install -r requirements.txt
python -m job_bot.cli setup

# Copy a profile template (profiles are not committed — see below)
cp -r profiles/_example profiles/you
# Edit profiles/you/profile.yaml and add profiles/you/resume.pdf

cp .env.example .env   # optional Naukri login auto-fill

python -m job_bot.cli init --profile you
python -m job_bot.cli login --platform naukri --profile you
python -m job_bot.cli discover --platform naukri --profile you
python -m job_bot.cli dashboard --profile you
```

Open **http://localhost:5050/?profile=you**

## Documentation

Full instructions: **[USAGE.md](USAGE.md)**

## Profiles (local only)

Personal profiles and resumes are **gitignored** — they stay on your machine.

| Path | Purpose |
|------|---------|
| `profiles/_example/` | Committed template — copy to create a new profile |
| `profiles/<name>/profile.yaml` | Your preferences, CTC, platforms (local) |
| `profiles/<name>/resume.pdf` | Your resume (local) |
| `profile.yaml` + `resume.pdf` | Default `rohan` profile at repo root (local) |

```bash
cp -r profiles/_example profiles/<your_profile_name>
# edit profiles/<your_profile_name>/profile.yaml, add resume.pdf
python -m job_bot.cli init --profile <your_profile_name>
```

## Requirements

- Python 3.9+
- MongoDB (`mongodb://localhost:27017`)
- Google Chrome (recommended for Naukri)

## Project layout

```
job_bot/           # application code
profiles/_example/ # profile template (committed)
tests/
USAGE.md           # detailed usage guide
.env.example       # credential template
```

## Security

- Never commit `.env`, `profile.yaml`, `resume.pdf`, or `profiles/*` (except `_example`)
- Naukri passwords belong in `.env` only — not in `profile.yaml`
- Browser sessions live in `sessions/` (gitignored)
