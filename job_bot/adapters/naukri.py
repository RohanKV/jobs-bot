"""Naukri.com adapter — search, pagination, scrape, and apply."""

import logging
import re
from typing import Any, Optional
from urllib.parse import quote

from job_bot.adapters import naukri_selectors as sel
from job_bot.adapters.base import PlatformAdapter
from job_bot.browser.session import (
    SCREENSHOTS_DIR,
    browser_session,
    human_delay,
    is_logged_in,
    is_naukri_url,
    wait_for_manual_apply,
)
from job_bot.discovery.dedupe import extract_naukri_job_id, job_fingerprint
from job_bot.filler.ctc_formatter import format_ctc_for_platform
from job_bot.filler.fill_suggestions import (
    build_fill_suggestions,
    format_fill_suggestions_text,
)
from job_bot.filler.text_generator import build_form_answers
from job_bot.models.profile import UserProfile

logger = logging.getLogger(__name__)


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


def _naukri_experience_param(years: int) -> int:
    """Map years of experience to Naukri filter value."""
    if years <= 0:
        return 0
    if years <= 5:
        return years
    if years <= 10:
        return 6
    if years <= 15:
        return 7
    return 8


def _build_search_urls(profile: UserProfile) -> list[dict[str, str]]:
    role = profile.job_preferences.get("role", "")
    keywords = [role] + list(profile.job_preferences.get("role_aliases", []))
    keywords = list(dict.fromkeys(k for k in keywords if k))[:3]

    locations: list[str] = []
    if profile.job_preferences.get("remote_ok"):
        locations.append("remote")
    for city in profile.job_preferences.get("cities", []):
        if city.lower() not in ("remote",):
            locations.append(city)
    if not locations:
        locations = ["india"]

    exp = profile.job_preferences.get("experience_years", 0) or 0
    exp_param = _naukri_experience_param(int(exp))

    searches: list[dict[str, str]] = []
    for keyword in keywords:
        for location in locations[:4]:
            kw_slug = _slug(keyword)
            loc_slug = _slug(location)
            url = (
                f"https://www.naukri.com/{kw_slug}-jobs-in-{loc_slug}"
                f"?k={quote(keyword)}&l={quote(location)}&experience={exp_param}"
            )
            searches.append({
                "keyword": keyword,
                "location": location,
                "url": url,
            })
    return searches


class NaukriAdapter(PlatformAdapter):
    platform = "naukri"
    BASE_URL = "https://www.naukri.com"

    def __init__(self, fetch_descriptions: bool = False):
        self.fetch_descriptions = fetch_descriptions

    def search_jobs(self, profile: UserProfile, limit: int) -> list[dict[str, Any]]:
        searches = _build_search_urls(profile)
        seen: set[str] = set()
        jobs: list[dict[str, Any]] = []
        # Naukri blocks headless browsers ("Access Denied") — must use visible Chrome
        headless = profile.bot_settings.get("headless_discover", False)

        with browser_session(self.platform, headless=headless, profile_id=profile.profile_id) as session:
            page = session.get_page()
            if not is_logged_in(page, self.platform):
                raise RuntimeError(
                    f"Naukri session not logged in for profile '{profile.profile_id}'. "
                    f"Run: python -m job_bot.cli login --platform naukri --profile {profile.profile_id}"
                )

            for search in searches:
                if len(jobs) >= limit:
                    break
                remaining = limit - len(jobs)
                batch = self._scrape_search_page(page, search, remaining)
                for job in batch:
                    fp = job_fingerprint(job)
                    key = f"{fp['platform']}:{fp['external_id']}"
                    if not fp["external_id"] or key in seen:
                        continue
                    seen.add(key)
                    jobs.append(job)

        if not jobs:
            logger.warning(
                "Naukri returned 0 jobs. Check logs/screenshots/naukri-search-debug.png if saved."
            )
        logger.info("Naukri discovered %d unique jobs", len(jobs))
        return jobs[:limit]

    def _scrape_search_page(
        self,
        page,
        search: dict[str, str],
        limit: int,
    ) -> list[dict[str, Any]]:
        jobs: list[dict[str, Any]] = []
        url = search["url"]
        page_num = 1
        max_pages = max(1, (limit // 15) + 1)

        while len(jobs) < limit and page_num <= max_pages:
            page_url = url if page_num == 1 else f"{url}&pageNo={page_num}"
            logger.info("Naukri search: %s (page %d)", search["keyword"], page_num)

            try:
                page.goto(page_url, wait_until="domcontentloaded", timeout=60000)
                page.wait_for_timeout(4000)
            except Exception as exc:
                logger.warning("Failed to load %s: %s", page_url, exc)
                break

            if "access denied" in (page.title() or "").lower():
                SCREENSHOTS_DIR.mkdir(parents=True, exist_ok=True)
                page.screenshot(path=str(SCREENSHOTS_DIR / "naukri-search-debug.png"), full_page=True)
                logger.error("Naukri returned 'Access Denied' — use headless_discover: false in profile")
                break

            articles = page.locator(sel.JOB_LIST_CONTAINER).all()
            if not articles:
                # Fallback: scrape job-listings links directly
                jobs.extend(self._scrape_job_links(page, search, limit - len(jobs)))
                break

            for article in articles:
                if len(jobs) >= limit:
                    break
                job = self._parse_job_card(article, search)
                if job and job.get("external_id"):
                    jobs.append(job)

            if len(jobs) >= limit:
                break

            next_btn = page.locator(sel.NEXT_PAGE).last
            if next_btn.count() == 0 or not next_btn.is_visible():
                break
            try:
                next_btn.click()
                page.wait_for_timeout(2500)
            except Exception:
                break
            page_num += 1
            human_delay(500, 1200)

        return jobs

    def _parse_job_card(self, article, search: dict[str, str]) -> Optional[dict[str, Any]]:
        try:
            title_el = article.locator(sel.JOB_TITLE).first
            if title_el.count() == 0:
                return None

            title = title_el.inner_text(timeout=3000).strip()
            href = title_el.get_attribute("href") or ""
            if href and not href.startswith("http"):
                href = f"{self.BASE_URL}{href}"

            external_id = extract_naukri_job_id(href)
            if not external_id:
                return None

            company = self._safe_text(article, sel.JOB_COMPANY)
            location = self._safe_text(article, sel.JOB_LOCATION) or search["location"]
            experience = self._safe_text(article, sel.JOB_EXPERIENCE)
            salary = self._safe_text(article, sel.JOB_SALARY)
            description = self._safe_text(article, sel.JOB_DESCRIPTION)

            skills_tags: list[str] = []
            for tag_el in article.locator(sel.JOB_SKILLS).all()[:8]:
                try:
                    tag = tag_el.inner_text(timeout=1000).strip()
                    if tag:
                        skills_tags.append(tag)
                except Exception:
                    continue

            return {
                "platform": self.platform,
                "external_id": external_id,
                "title": title,
                "company": company,
                "location": location,
                "url": href,
                "url_normalized": href.split("?")[0].lower(),
                "experience_required": experience,
                "salary_range": salary,
                "description_snippet": description,
                "skills_tags": skills_tags,
                "search_keyword": search["keyword"],
                "search_location": search["location"],
            }
        except Exception as exc:
            logger.debug("Failed to parse job card: %s", exc)
            return None

    def _scrape_job_links(self, page, search: dict[str, str], limit: int) -> list[dict[str, Any]]:
        jobs: list[dict[str, Any]] = []
        seen_hrefs: set[str] = set()
        for link in page.locator("a[href*='job-listings']").all():
            if len(jobs) >= limit:
                break
            try:
                href = link.get_attribute("href") or ""
                if not href or href in seen_hrefs:
                    continue
                if not href.startswith("http"):
                    href = f"{self.BASE_URL}{href}"
                external_id = extract_naukri_job_id(href)
                if not external_id:
                    continue
                seen_hrefs.add(href)
                title = link.inner_text(timeout=2000).strip()
                if not title or len(title) < 3:
                    continue
                jobs.append({
                    "platform": self.platform,
                    "external_id": external_id,
                    "title": title,
                    "company": "",
                    "location": search["location"],
                    "url": href,
                    "url_normalized": href.split("?")[0].lower(),
                    "experience_required": "",
                    "salary_range": "",
                    "description_snippet": "",
                    "skills_tags": [],
                    "search_keyword": search["keyword"],
                    "search_location": search["location"],
                })
            except Exception:
                continue
        return jobs

    def _safe_text(self, parent, selector: str) -> str:
        el = parent.locator(selector).first
        if el.count() == 0:
            return ""
        try:
            return el.inner_text(timeout=2000).strip()
        except Exception:
            return ""

    def fill_application(self, profile: UserProfile, job: dict[str, Any]) -> dict[str, Any]:
        SCREENSHOTS_DIR.mkdir(parents=True, exist_ok=True)
        screenshot_path = str(SCREENSHOTS_DIR / f"naukri-{job['external_id']}.png")
        manual_timeout = int(profile.bot_settings.get("manual_apply_timeout_seconds", 900))

        with browser_session(self.platform, headless=False, profile_id=profile.profile_id) as session:
            page = session.get_page()
            if not is_logged_in(page, self.platform):
                raise RuntimeError("Naukri session expired. Run login again.")

            page.goto(job["url"], wait_until="domcontentloaded", timeout=60000)
            page.wait_for_timeout(2000)

            apply_page, external_intent = self._open_apply_flow(page)
            apply_mode = "naukri_auto"
            suggestion_set = build_fill_suggestions(profile, job)
            needs_manual = apply_page and (external_intent or not is_naukri_url(apply_page.url))

            if needs_manual:
                apply_mode = "external_manual"
                wait_for_manual_apply(
                    apply_page,
                    job_title=job.get("title", ""),
                    company=job.get("company", ""),
                    timeout_seconds=manual_timeout,
                    suggestions_text=format_fill_suggestions_text(suggestion_set),
                    suggestion_set=suggestion_set,
                )
            else:
                active = apply_page or page
                self._try_fill_naukri_form(active, profile)
                page.wait_for_timeout(1500)

            shot_page = apply_page if apply_page and not is_naukri_url(apply_page.url) else (apply_page or page)
            shot_page.screenshot(path=screenshot_path, full_page=True)

            answers = build_form_answers(profile, job)
            filled = {
                "apply_mode": apply_mode,
                "apply_url": shot_page.url,
                "fill_suggestions": suggestion_set.to_dicts(),
                "name": profile.personal.get("name"),
                "email": profile.personal.get("email"),
                "phone": profile.personal.get("phone"),
                "linkedin": profile.personal.get("linkedin"),
                "expected_ctc": format_ctc_for_platform(self.platform, profile.expected_ctc(), "Expected CTC"),
                "current_ctc": format_ctc_for_platform(self.platform, profile.current_ctc(), "Current CTC"),
                "notice_period_days": profile.compensation.get("notice_period_days"),
                "experience_years": profile.job_preferences.get("experience_years"),
                "skills": ", ".join(profile.all_skills[:15]),
                **answers,
            }
            return {"filled_fields": filled, "screenshot_path": screenshot_path}

    def _open_apply_flow(self, page):
        """Click Apply and return (page, external_intent)."""
        external_intent = False
        apply_btn = page.locator(sel.EXTERNAL_APPLY_BUTTON).first
        if apply_btn.count() and apply_btn.is_visible():
            external_intent = True
        else:
            apply_btn = page.locator(sel.APPLY_BUTTON).first
        if apply_btn.count() == 0 or not apply_btn.is_visible():
            return None, False

        context = page.context
        pages_before = len(context.pages)
        try:
            with page.expect_popup(timeout=8000) as popup_info:
                apply_btn.click()
            popup = popup_info.value
            popup.wait_for_load_state("domcontentloaded", timeout=60000)
            popup.bring_to_front()
            return popup, external_intent or not is_naukri_url(popup.url)
        except Exception:
            apply_btn.click()
            page.wait_for_timeout(3000)

        if len(context.pages) > pages_before:
            new_page = context.pages[-1]
            new_page.bring_to_front()
            return new_page, external_intent or not is_naukri_url(new_page.url)

        return page, external_intent or not is_naukri_url(page.url)

    def _try_fill_naukri_form(self, page, profile: UserProfile) -> None:
        field_map = {
            "input[name*='expected'], input[id*='expected'], input[placeholder*='Expected']": format_ctc_for_platform(
                self.platform, profile.expected_ctc(), "Expected CTC"
            ),
            "input[name*='current'], input[id*='current'], input[placeholder*='Current']": format_ctc_for_platform(
                self.platform, profile.current_ctc(), "Current CTC"
            ),
            "textarea[name*='cover'], textarea[id*='cover']": build_form_answers(profile, {"company": "", "title": ""}).get("cover_letter", ""),
        }
        for selector, value in field_map.items():
            if not value:
                continue
            try:
                el = page.locator(selector).first
                if el.count() and el.is_visible() and el.is_editable():
                    el.fill(str(value))
            except Exception:
                continue

    def submit_application(self, job: dict[str, Any]) -> bool:
        with browser_session(self.platform, headless=False, profile_id=getattr(self, "_profile_id", None)) as session:
            page = session.get_page()
            page.goto(job["url"], wait_until="domcontentloaded", timeout=60000)
            submit = page.locator(
                "button:has-text('Submit'), button:has-text('Apply'), button:has-text('Save')"
            ).first
            if submit.count() and submit.is_visible():
                submit.click()
                page.wait_for_timeout(3000)
                return True
        return False
