import re
from typing import Any, Optional

from job_bot.models.profile import UserProfile


def _normalize(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "").lower()).strip()


def _title_score(title: str, profile: UserProfile) -> float:
    title_l = _normalize(title)
    role = _normalize(profile.job_preferences.get("role", ""))
    aliases = [_normalize(a) for a in profile.job_preferences.get("role_aliases", [])]
    keywords = [k for k in [role] + aliases if k]

    best = 0.0
    for keyword in keywords:
        if keyword in title_l:
            best = max(best, 0.85)
        else:
            parts = keyword.split()
            part_hits = sum(1 for p in parts if len(p) > 2 and p in title_l)
            if part_hits:
                best = max(best, 0.4 + part_hits * 0.12)

    if best == 0.0:
        skill_hits = sum(1 for s in profile.all_skills[:12] if _normalize(s) in title_l)
        best = min(0.45, skill_hits * 0.08)
    return min(1.0, best)


def _location_score(location: str, profile: UserProfile) -> float:
    loc = _normalize(location)
    prefs = profile.job_preferences
    remote_keywords = ("remote", "work from home", "wfh", "anywhere", "pan india", "work-from-home")
    if any(k in loc for k in remote_keywords):
        return 1.0 if prefs.get("remote_ok", True) else 0.0

    cities = [_normalize(c) for c in prefs.get("cities", [])]
    for city in cities:
        if city and city in loc:
            return 1.0
        city_short = city.split()[0] if city else ""
        if city_short and len(city_short) > 3 and city_short in loc:
            return 0.9

    location_types = [_normalize(t) for t in prefs.get("location_types", [])]
    if "india" in loc and "india" in location_types:
        return 0.75
    if "india" in location_types and not loc:
        return 0.5
    return 0.15


def _parse_experience_range(text: str) -> Optional[tuple[int, int]]:
    text = _normalize(text)
    range_match = re.search(r"(\d+)\s*[-–to]+\s*(\d+)\s*years?", text)
    if range_match:
        return int(range_match.group(1)), int(range_match.group(2))
    plus_match = re.search(r"(\d+)\+?\s*years?", text)
    if plus_match:
        val = int(plus_match.group(1))
        return val, val + 5
    return None


def _experience_score(job: dict[str, Any], profile: UserProfile) -> float:
    user_exp = profile.job_preferences.get("experience_years")
    if user_exp is None:
        return 0.7

    exp_text = " ".join([
        job.get("experience_required", ""),
        job.get("description_snippet", ""),
        job.get("title", ""),
    ])
    parsed = _parse_experience_range(exp_text)
    if not parsed:
        return 0.65

    min_exp, max_exp = parsed
    if min_exp <= user_exp <= max_exp + 2:
        return 1.0
    if user_exp >= min_exp - 1 and user_exp <= max_exp + 3:
        return 0.7
    if user_exp < min_exp - 2 or user_exp > max_exp + 5:
        return 0.1
    return 0.4


def _skills_score(description: str, profile: UserProfile) -> float:
    desc_l = _normalize(description)
    if not desc_l:
        return 0.5
    skills = profile.all_skills
    hits = sum(1 for s in skills if _normalize(s) in desc_l)
    return min(1.0, hits * 0.06 + (0.2 if hits >= 3 else 0))


def match_job(job: dict[str, Any], profile: UserProfile) -> tuple[float, bool]:
    title = job.get("title", "")
    location = job.get("location", "")
    description = " ".join([
        job.get("description_snippet", ""),
        " ".join(job.get("skills_tags", []) or []),
    ])

    title_s = _title_score(title, profile)
    loc_s = _location_score(location, profile)
    exp_s = _experience_score(job, profile)
    skill_s = _skills_score(description, profile)

    score = round(
        title_s * 0.40 + loc_s * 0.25 + exp_s * 0.20 + skill_s * 0.15,
        2,
    )
    matched = score >= 0.50 and loc_s >= 0.15 and title_s >= 0.25
    return score, matched


def match_reasons(job: dict[str, Any], profile: UserProfile) -> dict[str, Any]:
    score, matched = match_job(job, profile)
    return {
        "match_score": score,
        "matched": matched,
        "title_score": round(_title_score(job.get("title", ""), profile), 2),
        "location_score": round(_location_score(job.get("location", ""), profile), 2),
        "experience_score": round(_experience_score(job, profile), 2),
        "skills_score": round(_skills_score(
            " ".join([
                job.get("description_snippet", ""),
                " ".join(job.get("skills_tags", []) or []),
            ]),
            profile,
        ), 2),
    }
