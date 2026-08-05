from typing import Any

from job_bot.models.profile import UserProfile


def generate_cover_letter(profile: UserProfile, job_title: str, company: str) -> str:
    parsed = profile.parsed_resume
    name = profile.personal.get("name", "")
    exp_years = profile.job_preferences.get("experience_years") or (parsed.experience_years if parsed else "")
    latest_title = parsed.latest_title if parsed else profile.job_preferences.get("role", "")
    latest_company = parsed.latest_company if parsed else ""
    skills = profile.all_skills[:8]
    skills_text = ", ".join(skills)
    summary_sentence = ""
    if parsed and parsed.summary:
        summary_sentence = parsed.summary.split(".")[0].strip() + "."

    return (
        f"Dear Hiring Team,\n\n"
        f"I am applying for the {job_title} role at {company}. "
        f"I bring {exp_years} years of experience, most recently as {latest_title}"
        f"{f' at {latest_company}' if latest_company else ''}.\n\n"
        f"My background includes {skills_text}."
        f"{f' {summary_sentence}' if summary_sentence else ''}\n\n"
        f"Thank you for your consideration.\n{name}"
    )


def generate_why_role_answer(profile: UserProfile, company: str) -> str:
    parsed = profile.parsed_resume
    role = profile.job_preferences.get("role", "this role")
    skills = ", ".join(profile.all_skills[:5])
    latest = ""
    if parsed and parsed.latest_title:
        latest = f" In my recent role as {parsed.latest_title}, I have applied these skills in production systems."
    return (
        f"I am interested in {role} at {company} because it aligns with my experience in {skills}."
        f"{latest} I am looking for a team where I can contribute to scalable backend systems and continue growing as an engineer."
    )


def generate_experience_answer(profile: UserProfile) -> str:
    from job_bot.filler.resume_fields import experience_full_text

    full = experience_full_text(profile)
    if full:
        return full
    parsed = profile.parsed_resume
    if not parsed or not parsed.experience:
        years = profile.job_preferences.get("experience_years", "")
        return f"I have {years} years of professional software engineering experience."
    latest = parsed.experience[0]
    bullets = latest.get("bullets") or []
    bullet_text = " ".join(bullets[:2])
    return (
        f"I am currently working as {latest.get('title', '')} at {latest.get('company', '')}. "
        f"{bullet_text}"
    ).strip()


def generate_education_answer(profile: UserProfile) -> str:
    from job_bot.filler.resume_fields import education_full_text

    return education_full_text(profile)


def build_form_answers(profile: UserProfile, job: dict[str, Any]) -> dict[str, str]:
    company = job.get("company", "the company")
    title = job.get("title", profile.job_preferences.get("role", ""))
    return {
        "cover_letter": generate_cover_letter(profile, title, company),
        "why_this_role": generate_why_role_answer(profile, company),
        "experience_description": generate_experience_answer(profile),
        "education": generate_education_answer(profile),
    }
