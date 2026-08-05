from typing import Any

from job_bot.adapters.base import PlatformAdapter
from job_bot.adapters.common import fill_with_screenshot
from job_bot.adapters.wellfound import WellfoundAdapter
from job_bot.models.profile import UserProfile


class AngelListAdapter(PlatformAdapter):
    """AngelList Talent redirects to Wellfound — reuse search with separate session."""

    platform = "angellist"
    BASE_URL = "https://angel.co"

    def search_jobs(self, profile: UserProfile, limit: int) -> list[dict[str, Any]]:
        wf = WellfoundAdapter()
        jobs = wf.search_jobs(profile, limit)
        for job in jobs:
            job["platform"] = self.platform
            job["external_id"] = f"angellist-{job['external_id']}"
        return jobs

    def fill_application(self, profile: UserProfile, job: dict[str, Any]) -> dict[str, Any]:
        return fill_with_screenshot(self.platform, job, profile)

    def submit_application(self, job: dict[str, Any]) -> bool:
        return False
