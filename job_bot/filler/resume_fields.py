"""Format experience and education from parsed resume for forms and suggestions."""

import re
from typing import Any, Optional

from job_bot.models.profile import UserProfile


def clean_education_lines(education: list[dict]) -> list[str]:
    lines: list[str] = []
    for entry in education:
        text = (entry.get("text") or entry.get("degree") or "").strip()
        if not text or text in ("•", "◦", "-"):
            continue
        lines.append(text.lstrip("•").strip())
    return lines


def parse_education_details(education: list[dict]) -> dict[str, str]:
    lines = clean_education_lines(education)
    if not lines:
        return {}

    degree_line = ""
    college_line = ""
    for line in lines:
        lower = line.lower()
        if any(k in lower for k in ("bachelor", "master", "b.e", "b.tech", "m.tech", "b.sc", "m.sc", "diploma", "engineering in")):
            degree_line = line
        elif not college_line and any(k in lower for k in ("college", "university", "institute", "school")):
            college_line = line

    if not degree_line:
        degree_line = lines[-1]
    if not college_line and len(lines) >= 2:
        college_line = lines[0]

    degree = degree_line
    college = college_line
    dates = ""
    cgpa = ""

    if degree_line:
        cgpa_match = re.search(r"CGPA\s*:?\s*[\d./]+", degree_line, re.I)
        if cgpa_match:
            cgpa = cgpa_match.group(0).strip()
            degree = degree_line[: cgpa_match.start()].strip(" ;,")

        date_match = re.search(
            r"((?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec|January|February|March|April|June|July|August|September|October|November|December)\s+\d{4}\s*[–\-]\s*(?:Present|(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec|January|February|March|April|June|July|August|September|October|November|December)\s+\d{4}|\d{4}))",
            degree_line,
            re.I,
        )
        if date_match:
            dates = date_match.group(1).strip()
            degree = degree.replace(dates, "").strip(" ;,")
            if cgpa:
                degree = degree.replace(cgpa, "").strip(" ;,")

    return {
        "full": "\n".join(lines),
        "degree": degree,
        "college": college,
        "dates": dates,
        "cgpa": cgpa,
    }


def education_full_text(profile: UserProfile) -> str:
    parsed = profile.parsed_resume
    if not parsed or not parsed.education:
        return ""
    return parse_education_details(parsed.education).get("full", "")


def format_experience_job(job: dict[str, Any]) -> str:
    title = job.get("title") or ""
    company = job.get("company") or ""
    dates = job.get("dates") or ""
    location = job.get("location") or ""
    header_parts = [p for p in [title, company] if p]
    header = " — ".join(header_parts)
    if dates:
        header = f"{header} ({dates})" if header else dates
    if location:
        header = f"{header} | {location}" if header else location

    lines = [header] if header else []
    for bullet in job.get("bullets") or []:
        bullet = bullet.strip()
        if bullet:
            lines.append(f"• {bullet}")
    if job.get("tech_stack"):
        lines.append(f"Tech: {job['tech_stack']}")
    return "\n".join(lines)


def experience_full_text(profile: UserProfile) -> str:
    parsed = profile.parsed_resume
    if not parsed or not parsed.experience:
        return ""
    blocks = [format_experience_job(job) for job in parsed.experience]
    return "\n\n".join(b for b in blocks if b)
