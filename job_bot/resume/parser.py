import json
import re
from datetime import datetime
from pathlib import Path
from typing import Optional

import pdfplumber

from job_bot.models.profile import ParsedResume

SECTION_HEADINGS = [
    "SUMMARY",
    "PROFESSIONAL SUMMARY",
    "TECHNICAL SKILLS",
    "SKILLS",
    "WORK EXPERIENCE",
    "PROFESSIONAL EXPERIENCE",
    "EXPERIENCE",
    "EDUCATION",
    "COMMUNITY & OUTREACH",
    "COMMUNITY",
    "PROJECTS",
    "PERSONAL PROJECTS",
    "CERTIFICATIONS",
]

MONTH_MAP = {
    "january": 1, "february": 2, "march": 3, "april": 4,
    "may": 5, "june": 6, "july": 7, "august": 8,
    "september": 9, "october": 10, "november": 11, "december": 12,
    "jan": 1, "feb": 2, "mar": 3, "apr": 4, "jun": 6,
    "jul": 7, "aug": 8, "sep": 9, "oct": 10, "nov": 11, "dec": 12,
}


def extract_text(pdf_path: Path) -> str:
    lines: list[str] = []
    with pdfplumber.open(pdf_path) as pdf:
        for page in pdf.pages:
            text = page.extract_text() or ""
            lines.extend(text.splitlines())
    return "\n".join(lines)


def _split_sections(text: str) -> dict[str, str]:
    pattern = r"(?i)\b(" + "|".join(re.escape(h) for h in SECTION_HEADINGS) + r")\b"
    parts = re.split(pattern, text)
    sections: dict[str, str] = {}
    if parts and parts[0].strip():
        sections["_header"] = parts[0].strip()
    i = 1
    while i < len(parts) - 1:
        heading = parts[i].strip().upper()
        body = parts[i + 1].strip()
        normalized = heading.replace(" & OUTREACH", "")
        if normalized in ("SKILLS", "TECHNICAL SKILLS"):
            normalized = "TECHNICAL SKILLS"
        if normalized == "PROFESSIONAL SUMMARY":
            normalized = "SUMMARY"
        if normalized == "PROFESSIONAL EXPERIENCE":
            normalized = "WORK EXPERIENCE"
        sections[normalized] = body
        i += 2
    return sections


def _parse_header(header: str) -> dict[str, Optional[str]]:
    full_header = " ".join(header.splitlines())
    result: dict[str, Optional[str]] = {
        "name": None, "email": None, "phone": None,
        "linkedin": None, "location": None,
    }

    name_match = re.match(r"^([A-Za-z\s\.]+?)(?:\s+Email:|\s*$)", header.splitlines()[0] if header else "")
    if name_match:
        result["name"] = name_match.group(1).strip()

    email_match = re.search(r"[\w.+-]+@[\w.-]+\.\w+", full_header)
    if email_match:
        result["email"] = email_match.group(0)

    phone_match = re.search(r"(?:Mobile:\s*)?(\+?\d[\d\s\-()]{8,}\d)", full_header)
    if phone_match:
        result["phone"] = phone_match.group(1).strip()

    linkedin_match = re.search(r"(?:https?://)?(?:www\.)?linkedin\.com/in/[\w\-]+", full_header, re.I)
    if linkedin_match:
        url = linkedin_match.group(0)
        result["linkedin"] = url if url.startswith("http") else f"https://{url}"

    loc_match = re.search(r"Location:\s*([^L\n]+?(?:India|Remote)[^\n]*)", full_header, re.I)
    if not loc_match:
        loc_match = re.search(r"([A-Za-z\s]+,\s*India)", full_header)
    if loc_match:
        result["location"] = loc_match.group(1).strip().rstrip(",")
    return result


def _parse_skills_section(body: str) -> tuple[list[str], dict[str, list[str]]]:
    by_category: dict[str, list[str]] = {}
    flat: list[str] = []
    for line in body.splitlines():
        line = line.strip()
        if not line:
            continue
        if ":" in line:
            category, items_str = line.split(":", 1)
            items = _tokenize_skill_list(items_str)
            by_category[category.strip()] = items
            flat.extend(items)
        else:
            items = _tokenize_skill_list(line)
            flat.extend(items)
    return _dedupe_skills(flat), {k: _dedupe_skills(v) for k, v in by_category.items()}


def _tokenize_skill_list(text: str) -> list[str]:
    text = re.sub(r"\([^)]*\)", lambda m: m.group(0).replace(",", "§"), text)
    text = text.replace("Pub/Sub", "Pub§Sub")
    parts = re.split(r",|\||/|•", text)
    skills: list[str] = []
    for part in parts:
        part = part.replace("§", "/").strip(" •-\t")
        part = re.sub(r"\s+", " ", part)
        if part and len(part) > 1:
            skills.append(part)
    return skills


def _dedupe_skills(skills: list[str]) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []
    for skill in skills:
        key = skill.lower()
        if key not in seen:
            seen.add(key)
            result.append(skill)
    return result


def _fallback_skills_from_text(text: str, dictionary_path: Path) -> list[str]:
    if dictionary_path.exists():
        known = json.loads(dictionary_path.read_text())
    else:
        known = []
    found: list[str] = []
    lower_text = text.lower()
    for skill in known:
        if skill.lower() in lower_text:
            found.append(skill)
    return _dedupe_skills(found)


def _parse_month_year(token: str) -> Optional[tuple[int, int]]:
    token = token.strip().lower()
    for name, num in MONTH_MAP.items():
        if name in token:
            year_match = re.search(r"(20\d{2}|19\d{2})", token)
            if year_match:
                return num, int(year_match.group(1))
    return None


def _years_between(start: tuple[int, int], end: tuple[int, int]) -> float:
    return (end[1] - start[1]) + (end[0] - start[0]) / 12.0


def _parse_experience_section(body: str) -> list[dict]:
    entries: list[dict] = []
    blocks = re.split(r"\n(?=[A-Z][a-zA-Z].*(?:Mumbai|Navi Mumbai|Bangalore|Pune|Hyderabad|India|Maharashtra))", body)
    if len(blocks) <= 1:
        blocks = re.split(r"\n(?=[A-Z][a-zA-Z]+\s+(?:Mumbai|Navi))", body)

    for block in blocks:
        block = block.strip()
        if not block:
            continue
        lines = [ln.strip() for ln in block.splitlines() if ln.strip() and ln.strip() not in ("•", "◦")]

        company_line = lines[0] if lines else ""
        company = company_line.split(" Mumbai")[0].split(" Navi")[0].strip()
        location = ""
        if "Mumbai" in company_line:
            location = "Mumbai, Maharashtra" if "Maharashtra" in company_line else "Mumbai"
        elif "Navi Mumbai" in company_line:
            location = "Navi Mumbai, Maharashtra"

        title, dates = "", ""
        for line in lines[1:]:
            date_match = re.search(
                r"(January|February|March|April|May|June|July|August|September|October|November|December|"
                r"Jan|Feb|Mar|Apr|Jun|Jul|Aug|Sep|Oct|Nov|Dec)\s+\d{4}\s*[–\-]\s*"
                r"(Present|(January|February|March|April|May|June|July|August|September|October|November|December|"
                r"Jan|Feb|Mar|Apr|Jun|Jul|Aug|Sep|Oct|Nov|Dec)\s+\d{4})",
                line, re.I,
            )
            if date_match:
                title = line[: date_match.start()].strip()
                dates = date_match.group(0)
                break

        bullets = [ln.lstrip("◦").strip() for ln in block.splitlines() if ln.strip().startswith("◦")]

        if company or title:
            entries.append({
                "title": title or "Developer",
                "company": company,
                "location": location,
                "dates": dates,
                "bullets": bullets[:4],
                "tech_stack": "",
            })
    return entries


def _parse_education(body: str) -> list[dict]:
    entries: list[dict] = []
    for line in body.splitlines():
        line = line.strip()
        if not line:
            continue
        entries.append({"text": line})
    return entries


def _infer_experience_years(experience: list[dict], summary: Optional[str]) -> Optional[int]:
    if summary:
        match = re.search(r"(\d+)\+?\s*years?", summary, re.I)
        if match:
            return int(match.group(1))
    earliest: Optional[tuple[int, int]] = None
    latest: Optional[tuple[int, int]] = None
    for job in experience:
        dates = job.get("dates", "")
        parts = re.split(r"[–\-]", dates)
        if len(parts) >= 2:
            start = _parse_month_year(parts[0])
            end = _parse_month_year(parts[1]) if "present" not in parts[1].lower() else (datetime.now().month, datetime.now().year)
            if start:
                earliest = start if earliest is None or start < earliest else earliest
            if end:
                latest = end if latest is None or end > latest else latest
    if earliest and latest:
        return max(1, int(round(_years_between(earliest, latest))))
    return None


def parse_resume(pdf_path: Path) -> ParsedResume:
    dictionary_path = Path(__file__).parent / "skills_dictionary.json"
    text = extract_text(pdf_path)
    sections = _split_sections(text)
    header_info = _parse_header(sections.get("_header", ""))

    skills: list[str] = []
    skills_by_category: dict[str, list[str]] = {}
    if "TECHNICAL SKILLS" in sections:
        skills, skills_by_category = _parse_skills_section(sections["TECHNICAL SKILLS"])
    if not skills:
        skills = _fallback_skills_from_text(text, dictionary_path)

    experience = _parse_experience_section(sections.get("WORK EXPERIENCE", sections.get("EXPERIENCE", "")))
    education = _parse_education(sections.get("EDUCATION", ""))
    summary = sections.get("SUMMARY", "").replace("\n", " ").strip() or None
    community = sections.get("COMMUNITY", sections.get("COMMUNITY & OUTREACH", "")).strip() or None

    latest_title = experience[0]["title"] if experience else None
    latest_company = experience[0]["company"] if experience else None
    exp_years = _infer_experience_years(experience, summary)

    return ParsedResume(
        raw_text=text,
        name=header_info["name"],
        email=header_info["email"],
        phone=header_info["phone"],
        linkedin=header_info["linkedin"],
        location=header_info["location"],
        summary=summary,
        skills=skills,
        skills_by_category=skills_by_category,
        experience=experience,
        education=education,
        community=community,
        experience_years=exp_years,
        latest_title=latest_title,
        latest_company=latest_company,
    )
