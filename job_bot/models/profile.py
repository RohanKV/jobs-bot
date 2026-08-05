from dataclasses import dataclass, field
from typing import Any, Optional


@dataclass
class CTC:
    lpa: Optional[float] = None
    annual_inr: Optional[int] = None

    def sync(self) -> "CTC":
        if self.lpa is not None and self.annual_inr is None:
            self.annual_inr = int(self.lpa * 100_000)
        elif self.annual_inr is not None and self.lpa is None:
            self.lpa = round(self.annual_inr / 100_000, 2)
        return self


@dataclass
class ParsedResume:
    raw_text: str = ""
    name: Optional[str] = None
    email: Optional[str] = None
    phone: Optional[str] = None
    linkedin: Optional[str] = None
    location: Optional[str] = None
    summary: Optional[str] = None
    skills: list[str] = field(default_factory=list)
    skills_by_category: dict[str, list[str]] = field(default_factory=dict)
    experience: list[dict[str, Any]] = field(default_factory=list)
    education: list[dict[str, Any]] = field(default_factory=list)
    community: Optional[str] = None
    experience_years: Optional[int] = None
    latest_title: Optional[str] = None
    latest_company: Optional[str] = None


@dataclass
class UserProfile:
    profile_id: str
    personal: dict[str, Any]
    job_preferences: dict[str, Any]
    compensation: dict[str, Any]
    resume_path: str
    other_details: dict[str, Any]
    platforms: dict[str, dict[str, bool]]
    bot_settings: dict[str, Any]
    parsed_resume: Optional[ParsedResume] = None

    @property
    def all_skills(self) -> list[str]:
        skills: list[str] = []
        if self.parsed_resume:
            skills.extend(self.parsed_resume.skills)
        override = self.other_details.get("skills_override") or []
        skills.extend(override)
        seen: set[str] = set()
        result: list[str] = []
        for s in skills:
            key = s.lower()
            if key not in seen:
                seen.add(key)
                result.append(s)
        return result

    def current_ctc(self) -> CTC:
        data = self.compensation.get("current_ctc") or {}
        return CTC(
            lpa=data.get("lpa"),
            annual_inr=data.get("annual_inr"),
        ).sync()

    def expected_ctc(self) -> CTC:
        data = self.compensation.get("expected_ctc") or {}
        return CTC(
            lpa=data.get("lpa"),
            annual_inr=data.get("annual_inr"),
        ).sync()
