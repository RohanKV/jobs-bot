"""Copy-paste suggestions for manual application forms on external career sites."""

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional

from job_bot.filler.ctc_formatter import format_ctc
from job_bot.filler.resume_fields import (
    education_full_text,
    experience_full_text,
    parse_education_details,
)
from job_bot.filler.text_generator import build_form_answers
from job_bot.models.profile import UserProfile


@dataclass
class FillSuggestion:
    label: str
    value: str
    look_for: str = ""
    multiline: bool = False


@dataclass
class FillSuggestionSet:
    job_title: str
    company: str
    items: list[FillSuggestion] = field(default_factory=list)

    def to_dicts(self) -> list[dict[str, Any]]:
        return [
            {
                "label": item.label,
                "value": item.value,
                "look_for": item.look_for,
                "multiline": item.multiline,
            }
            for item in self.items
            if item.value
        ]


def _notice_period_text(days: Optional[int]) -> str:
    if days is None:
        return ""
    if days <= 0:
        return "Immediate / Serving notice"
    if days == 30:
        return "30 days (1 month)"
    if days == 60:
        return "60 days (2 months)"
    if days == 90:
        return "90 days (3 months)"
    return f"{days} days"


def _experience_job_suggestions(profile: UserProfile) -> list[FillSuggestion]:
    parsed = profile.parsed_resume
    if not parsed or not parsed.experience:
        return []

    items: list[FillSuggestion] = []
    for idx, job in enumerate(parsed.experience[:4], start=1):
        company = job.get("company") or f"Role {idx}"
        title = job.get("title") or ""
        dates = job.get("dates") or ""
        description = "\n".join(f"• {b}" for b in (job.get("bullets") or []) if b.strip())

        prefix = f"Job {idx} — {company}"
        if title:
            items.append(FillSuggestion(
                f"{prefix}: Title",
                title,
                "Job title, Designation, Role, Position",
            ))
        if dates:
            items.append(FillSuggestion(
                f"{prefix}: Dates",
                dates,
                "Duration, Employment dates, From – To, Start date, End date",
            ))
        if job.get("location"):
            items.append(FillSuggestion(
                f"{prefix}: Location",
                job["location"],
                "Work location, City, Office location",
            ))
        if description:
            items.append(FillSuggestion(
                f"{prefix}: Description",
                description,
                "Roles and responsibilities, Job description, Achievements",
                multiline=True,
            ))
    return items


def build_fill_suggestions(profile: UserProfile, job: dict[str, Any]) -> FillSuggestionSet:
    title = job.get("title") or profile.job_preferences.get("role", "")
    company = job.get("company") or "the company"
    parsed = profile.parsed_resume
    personal = profile.personal
    prefs = profile.job_preferences
    other = profile.other_details
    answers = build_form_answers(profile, job)

    current = profile.current_ctc()
    expected = profile.expected_ctc()
    notice_days = profile.compensation.get("notice_period_days")

    items: list[FillSuggestion] = [
        FillSuggestion("Full name", personal.get("name", ""), "Name, Full name, Candidate name"),
        FillSuggestion("Email", personal.get("email", ""), "Email, Email address, Work email"),
        FillSuggestion("Phone", personal.get("phone", ""), "Phone, Mobile, Contact number"),
        FillSuggestion("LinkedIn", personal.get("linkedin", ""), "LinkedIn, LinkedIn URL, Profile URL"),
        FillSuggestion("GitHub", personal.get("github", ""), "GitHub, Portfolio, Website"),
        FillSuggestion("City", personal.get("city", ""), "City, Current location, Location"),
        FillSuggestion("Country", personal.get("country", "India"), "Country, Nationality"),
        FillSuggestion(
            "Current job title",
            (parsed.latest_title if parsed else "") or prefs.get("role", ""),
            "Current designation, Job title, Role",
        ),
        FillSuggestion(
            "Current company",
            parsed.latest_company if parsed else "",
            "Current employer, Company name",
        ),
        FillSuggestion(
            "Total experience (years)",
            str(prefs.get("experience_years") or (parsed.experience_years if parsed else "") or ""),
            "Experience, Years of experience, Total experience",
        ),
        FillSuggestion(
            "Current CTC (LPA)",
            format_ctc(current, "lpa"),
            "Current CTC, Current salary, Present CTC, CTC in lakhs",
        ),
        FillSuggestion(
            "Current CTC (annual INR)",
            format_ctc(current, "annual_inr"),
            "Current annual salary, Current compensation (₹)",
        ),
        FillSuggestion(
            "Expected CTC (LPA)",
            format_ctc(expected, "lpa"),
            "Expected CTC, Expected salary, Desired CTC, CTC in lakhs",
        ),
        FillSuggestion(
            "Expected CTC (annual INR)",
            format_ctc(expected, "annual_inr"),
            "Expected annual salary, Expected compensation (₹)",
        ),
        FillSuggestion(
            "Notice period",
            _notice_period_text(notice_days),
            "Notice period, Availability, Joining time",
        ),
        FillSuggestion(
            "Work authorization",
            other.get("work_authorization", ""),
            "Work authorization, Work permit, Eligible to work",
        ),
        FillSuggestion(
            "Skills",
            ", ".join(profile.all_skills[:20]),
            "Skills, Key skills, Technologies, Tech stack",
        ),
        FillSuggestion(
            "Cover letter",
            answers.get("cover_letter", ""),
            "Cover letter, Message to hiring manager, Additional information",
            multiline=True,
        ),
        FillSuggestion(
            "Why this role / company",
            answers.get("why_this_role", ""),
            "Why do you want to join, Motivation, Why us",
            multiline=True,
        ),
        FillSuggestion(
            "Experience summary",
            answers.get("experience_description", ""),
            "Tell us about yourself, Work experience, Summary",
            multiline=True,
        ),
        FillSuggestion(
            "Work experience (full history)",
            experience_full_text(profile),
            "Work history, Employment history, Previous experience, Resume experience",
            multiline=True,
        ),
        FillSuggestion(
            "Education (full)",
            education_full_text(profile),
            "Education, Educational background, Qualifications",
            multiline=True,
        ),
    ]

    edu = parse_education_details(parsed.education if parsed else [])
    if edu.get("degree"):
        items.append(FillSuggestion(
            "Degree / Qualification",
            edu["degree"],
            "Degree, Qualification, Field of study, Course",
        ))
    if edu.get("college"):
        items.append(FillSuggestion(
            "College / University",
            edu["college"],
            "University, College, Institute, School name",
        ))
    if edu.get("dates"):
        items.append(FillSuggestion(
            "Graduation dates",
            edu["dates"],
            "Graduation year, Year of passing, Start – End date",
        ))
    if edu.get("cgpa"):
        items.append(FillSuggestion(
            "CGPA / Percentage",
            edu["cgpa"],
            "CGPA, GPA, Percentage, Marks",
        ))

    items.extend(_experience_job_suggestions(profile))

    resume_path = profile.resume_path
    if resume_path:
        path = Path(resume_path)
        if not path.is_absolute():
            path = Path.cwd() / path
        if path.exists():
            items.append(FillSuggestion(
                "Resume file (upload this)",
                str(path.resolve()),
                "Resume, CV, Upload resume",
            ))

    return FillSuggestionSet(job_title=title, company=company, items=items)


def format_fill_suggestions_text(suggestions: FillSuggestionSet) -> str:
    lines = [
        "",
        "-" * 50,
        "  COPY-PASTE SUGGESTIONS (match labels on the form)",
        "-" * 50,
    ]
    if suggestions.job_title or suggestions.company:
        lines.append(f"Applying for: {suggestions.job_title} @ {suggestions.company}")
        lines.append("")

    for item in suggestions.items:
        if not item.value:
            continue
        lines.append(f"[{item.label}]")
        if item.look_for:
            lines.append(f"  Look for: {item.look_for}")
        if item.multiline:
            for line in item.value.splitlines():
                lines.append(f"  {line}")
        else:
            lines.append(f"  {item.value}")
        lines.append("")

    lines.append("Tip: upload the resume file path shown above if the form asks for CV.")
    lines.append("-" * 50)
    return "\n".join(lines)


def print_fill_suggestions(suggestions: FillSuggestionSet) -> None:
    print(format_fill_suggestions_text(suggestions))
