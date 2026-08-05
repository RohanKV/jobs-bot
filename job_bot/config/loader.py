import os
from pathlib import Path
from typing import Optional

import yaml

from job_bot.models.profile import UserProfile
from job_bot.resume.parser import parse_resume

DEFAULT_PROFILE_ID = "rohan"


def resolve_profile_dir(base_dir: Path, profile_id: str) -> Path:
    if profile_id in ("rohan", "default"):
        return base_dir
    candidate = base_dir / "profiles" / profile_id
    if candidate.exists():
        return candidate
    raise FileNotFoundError(
        f"Profile '{profile_id}' not found. Expected profiles/{profile_id}/profile.yaml"
    )


def resolve_profile_path(base_dir: Path, profile_id: str) -> Path:
    profile_dir = resolve_profile_dir(base_dir, profile_id)
    if profile_id in ("rohan", "default"):
        path = profile_dir / "profile.yaml"
    else:
        path = profile_dir / "profile.yaml"
    if not path.exists() and profile_id in ("rohan", "default"):
        path = profile_dir / "profile.yaml"
    return path


def load_profile(
    profile_id: Optional[str] = None,
    profile_path: Optional[Path] = None,
    base_dir: Optional[Path] = None,
) -> UserProfile:
    base = base_dir or Path.cwd()
    pid = profile_id or DEFAULT_PROFILE_ID

    if profile_path:
        path = profile_path
        profile_dir = path.parent
    else:
        profile_dir = resolve_profile_dir(base, pid)
        path = profile_dir / "profile.yaml"
        if pid in ("rohan", "default") and not path.exists():
            path = base / "profile.yaml"
            profile_dir = base

    if not path.exists():
        raise FileNotFoundError(f"Profile not found: {path}")

    with open(path) as f:
        data = yaml.safe_load(f) or {}

    pid = data.get("profile_id") or pid
    resume_filename = (data.get("resume") or {}).get("filename", "resume.pdf")
    resume_path = profile_dir / resume_filename
    if not resume_path.exists():
        raise FileNotFoundError(f"Resume not found: {resume_path}")

    parsed = parse_resume(resume_path)

    personal = data.get("personal") or {}
    for key, attr in [("name", "name"), ("email", "email"), ("phone", "phone"), ("linkedin", "linkedin")]:
        if not personal.get(key) and getattr(parsed, attr):
            val = getattr(parsed, attr)
            if key == "name" and val and "email" in val.lower():
                val = val.split("Email:")[0].strip()
            personal[key] = val

    job_prefs = data.get("job_preferences") or {}
    if not job_prefs.get("experience_years") and parsed.experience_years:
        job_prefs["experience_years"] = parsed.experience_years

    return UserProfile(
        profile_id=pid,
        personal=personal,
        job_preferences=job_prefs,
        compensation=data.get("compensation") or {},
        resume_path=str(resume_path),
        other_details=data.get("other_details") or {},
        platforms=data.get("platforms") or {},
        bot_settings=data.get("bot_settings") or {},
        parsed_resume=parsed,
    )


def mongo_settings(profile: UserProfile) -> tuple[str, str]:
    settings = profile.bot_settings
    uri = settings.get("mongo_uri") or os.environ.get("MONGO_URI", "mongodb://localhost:27017")
    db_name = settings.get("mongo_db") or os.environ.get("MONGO_DB", "job_bot")
    return uri, db_name
