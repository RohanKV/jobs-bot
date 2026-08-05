from typing import Any

from job_bot.adapters.base import PlatformAdapter
from job_bot.adapters.common import fill_with_screenshot
from job_bot.browser.session import close_context, launch_context
from job_bot.models.profile import UserProfile


class InstahyreAdapter(PlatformAdapter):
    platform = "instahyre"
    BASE_URL = "https://www.instahyre.com"

    def search_jobs(self, profile: UserProfile, limit: int) -> list[dict[str, Any]]:
        role = profile.job_preferences.get("role", "")
        context = launch_context(self.platform, headless=True)
        page = context.pages[0] if context.pages else context.new_page()
        jobs: list[dict[str, Any]] = []
        try:
            page.goto(f"{self.BASE_URL}/search-jobs/", wait_until="domcontentloaded", timeout=60000)
            page.wait_for_timeout(3000)
            cards = page.locator("[data-job-id], .job-card, .job-listing").all()[:limit]
            for idx, card in enumerate(cards):
                title = card.inner_text(timeout=2000)[:80] if card else f"Job {idx}"
                link = card.locator("a").first
                href = link.get_attribute("href") if link.count() else ""
                jobs.append({
                    "platform": self.platform,
                    "external_id": href.rstrip("/").split("/")[-1] if href else f"instahyre-{idx}",
                    "title": title.strip(),
                    "company": "",
                    "location": profile.personal.get("city", "India"),
                    "url": href if href.startswith("http") else f"{self.BASE_URL}{href}",
                    "description_snippet": "",
                })
        finally:
            close_context(context)
        return jobs

    def fill_application(self, profile: UserProfile, job: dict[str, Any]) -> dict[str, Any]:
        return fill_with_screenshot(self.platform, job, profile)

    def submit_application(self, job: dict[str, Any]) -> bool:
        return False
