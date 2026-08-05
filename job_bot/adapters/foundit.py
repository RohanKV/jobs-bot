from typing import Any

from job_bot.adapters.base import PlatformAdapter
from job_bot.adapters.common import fill_with_screenshot
from job_bot.browser.session import close_context, launch_context
from job_bot.models.profile import UserProfile


class FounditAdapter(PlatformAdapter):
    platform = "foundit"
    BASE_URL = "https://www.foundit.in"

    def search_jobs(self, profile: UserProfile, limit: int) -> list[dict[str, Any]]:
        role = profile.job_preferences.get("role", "")
        city = profile.job_preferences.get("cities", ["Mumbai"])[0]
        context = launch_context(self.platform, headless=True)
        page = context.pages[0] if context.pages else context.new_page()
        jobs: list[dict[str, Any]] = []
        try:
            query = role.replace(" ", "-").lower()
            loc = city.replace(" ", "-").lower()
            page.goto(
                f"{self.BASE_URL}/search/{query}-jobs-in-{loc}",
                wait_until="domcontentloaded",
                timeout=60000,
            )
            page.wait_for_timeout(3000)
            cards = page.locator(".jobTuple, article, .srp-jobtuple-box").all()[:limit]
            for idx, card in enumerate(cards):
                link = card.locator("a").first
                href = link.get_attribute("href") if link.count() else ""
                title = link.inner_text(timeout=2000) if link.count() else f"Job {idx}"
                jobs.append({
                    "platform": self.platform,
                    "external_id": href.rstrip("/").split("/")[-1] if href else f"foundit-{idx}",
                    "title": title.strip(),
                    "company": "",
                    "location": city,
                    "url": href if href and href.startswith("http") else f"{self.BASE_URL}{href}",
                    "description_snippet": "",
                })
        finally:
            close_context(context)
        return jobs

    def fill_application(self, profile: UserProfile, job: dict[str, Any]) -> dict[str, Any]:
        return fill_with_screenshot(self.platform, job, profile)

    def submit_application(self, job: dict[str, Any]) -> bool:
        return False
