from abc import ABC, abstractmethod
from typing import Any

from job_bot.models.profile import UserProfile


class PlatformAdapter(ABC):
    platform: str

    @abstractmethod
    def search_jobs(self, profile: UserProfile, limit: int) -> list[dict[str, Any]]:
        ...

    @abstractmethod
    def fill_application(self, profile: UserProfile, job: dict[str, Any]) -> dict[str, Any]:
        """Return filled_fields, screenshot_path, and browser session info."""
        ...

    @abstractmethod
    def submit_application(self, job: dict[str, Any]) -> bool:
        ...
