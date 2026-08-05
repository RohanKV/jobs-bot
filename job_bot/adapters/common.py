"""Shared helpers for portal adapters."""

from typing import Any

from job_bot.browser.session import SCREENSHOTS_DIR, browser_session
from job_bot.filler.ctc_formatter import format_ctc_for_platform
from job_bot.models.profile import UserProfile


def base_filled_fields(profile: UserProfile, platform: str) -> dict[str, Any]:
    return {
        "name": profile.personal.get("name"),
        "email": profile.personal.get("email"),
        "phone": profile.personal.get("phone"),
        "linkedin": profile.personal.get("linkedin"),
        "expected_ctc": format_ctc_for_platform(platform, profile.expected_ctc()),
        "current_ctc": format_ctc_for_platform(platform, profile.current_ctc()),
        "notice_period_days": profile.compensation.get("notice_period_days"),
        "experience_years": profile.job_preferences.get("experience_years"),
        "skills": ", ".join(profile.all_skills[:15]),
    }


def fill_with_screenshot(platform: str, job: dict[str, Any], profile: UserProfile) -> dict[str, Any]:
    SCREENSHOTS_DIR.mkdir(parents=True, exist_ok=True)
    screenshot_path = str(SCREENSHOTS_DIR / f"{platform}-{job['external_id']}.png")
    with browser_session(platform, headless=False, profile_id=profile.profile_id) as session:
        page = session.get_page()
        page.goto(job["url"], wait_until="domcontentloaded", timeout=60000)
        page.wait_for_timeout(3000)
        apply_btn = page.locator(
            "button:has-text('Apply'), a:has-text('Apply'), button:has-text('Quick Apply')"
        ).first
        if apply_btn.count():
            apply_btn.click()
            page.wait_for_timeout(2000)
        page.screenshot(path=screenshot_path, full_page=True)
        return {
            "filled_fields": base_filled_fields(profile, platform),
            "screenshot_path": screenshot_path,
        }
