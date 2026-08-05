from typing import Any

from job_bot.adapters.base import PlatformAdapter
from job_bot.adapters.common import fill_with_screenshot
from job_bot.browser.session import close_context, launch_context
from job_bot.models.profile import UserProfile


class WellfoundAdapter(PlatformAdapter):
    platform = "wellfound"
    BASE_URL = "https://wellfound.com"

    def search_jobs(self, profile: UserProfile, limit: int) -> list[dict[str, Any]]:
        role = profile.job_preferences.get("role", "").replace(" ", "-").lower()
        context = launch_context(self.platform, headless=True)
        page = context.pages[0] if context.pages else context.new_page()
        jobs: list[dict[str, Any]] = []
        try:
            remote = "remote" if profile.job_preferences.get("remote_ok") else ""
            path = f"/role/r/{role}" if not remote else f"/role/r/{role}?remote=true"
            page.goto(f"{self.BASE_URL}{path}", wait_until="domcontentloaded", timeout=60000)
            page.wait_for_timeout(3000)
            cards = page.locator("[data-test='StartupResult'], .job-listing, .styles_component").all()[:limit]
            for idx, card in enumerate(cards):
                link = card.locator("a").first
                href = link.get_attribute("href") if link.count() else ""
                title = link.inner_text(timeout=2000) if link.count() else f"Job {idx}"
                jobs.append({
                    "platform": self.platform,
                    "external_id": href.rstrip("/").split("/")[-1] if href else f"wellfound-{idx}",
                    "title": title.strip(),
                    "company": "",
                    "location": "Remote" if remote else "India",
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
