import logging
import os
import shutil
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Generator, Optional

from playwright.sync_api import BrowserContext, Page, sync_playwright

logger = logging.getLogger(__name__)


def load_dotenv() -> None:
    env_path = Path.cwd() / ".env"
    if not env_path.exists():
        return
    for line in env_path.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


load_dotenv()

SESSIONS_DIR = Path("sessions")
SCREENSHOTS_DIR = Path("logs/screenshots")

ALL_PLATFORMS = ["naukri", "instahyre", "iimjobs", "wellfound", "angellist", "foundit"]

PLATFORM_LABELS = {
    "naukri": "Naukri.com",
    "instahyre": "Instahyre",
    "iimjobs": "IIMJobs",
    "wellfound": "Wellfound",
    "angellist": "AngelList (Wellfound)",
    "foundit": "Foundit (Monster India)",
}

PLATFORM_LOGIN_URLS = {
    "naukri": "https://www.naukri.com/nlogin/login",
    "instahyre": "https://www.instahyre.com/login/",
    "iimjobs": "https://www.iimjobs.com/",
    "wellfound": "https://wellfound.com/login",
    "angellist": "https://wellfound.com/login",
    "foundit": "https://www.foundit.in/rio/login",
}

PLATFORM_HOME_URLS = {
    "naukri": "https://www.naukri.com/mnjuser/homepage",
    "instahyre": "https://www.instahyre.com/candidate/opportunities/",
    "iimjobs": "https://www.iimjobs.com/",
    "wellfound": "https://wellfound.com/jobs",
    "angellist": "https://wellfound.com/jobs",
    "foundit": "https://www.foundit.in/seeker/dashboard",
}


def get_user_data_dir(platform: str, profile_id: Optional[str] = None) -> Path:
    suffix = f"_{profile_id}" if profile_id else ""
    path = SESSIONS_DIR / f"{platform}{suffix}"
    path.mkdir(parents=True, exist_ok=True)
    return path


def session_exists(platform: str, profile_id: Optional[str] = None) -> bool:
    user_data = get_user_data_dir(platform, profile_id)
    return any(user_data.iterdir())


def reset_session(platform: str, profile_id: Optional[str] = None) -> None:
    path = get_user_data_dir(platform, profile_id)
    if path.exists():
        shutil.rmtree(path)
    path.mkdir(parents=True, exist_ok=True)
    print(f"Reset session: {path.resolve()}")


def _launch_kwargs(headless: bool, slow_mo_ms: int) -> dict:
    return {
        "headless": headless,
        "viewport": {"width": 1280, "height": 900},
        "slow_mo": slow_mo_ms,
        "args": [
            "--disable-blink-features=AutomationControlled",
            "--no-first-run",
            "--no-default-browser-check",
        ],
        "ignore_default_args": ["--enable-automation"],
    }


class SessionManager:
    """Manages Playwright persistent browser sessions per job portal."""

    def __init__(self, platform: str, headless: bool = False, slow_mo_ms: int = 0, profile_id: Optional[str] = None):
        self.platform = platform
        self.profile_id = profile_id
        self.headless = headless
        self.slow_mo_ms = slow_mo_ms or 100
        self._playwright = None
        self._context: Optional[BrowserContext] = None

    def open(self) -> BrowserContext:
        if self._context:
            return self._context
        self._playwright = sync_playwright().start()
        user_data = get_user_data_dir(self.platform, self.profile_id)
        kwargs = _launch_kwargs(self.headless, self.slow_mo_ms)
        kwargs["user_data_dir"] = str(user_data)

        last_error = None
        for channel in ("chrome", None):
            try:
                if channel:
                    self._context = self._playwright.chromium.launch_persistent_context(
                        channel=channel, **kwargs
                    )
                    print(f"Using Google Chrome for {self.platform} login.")
                else:
                    self._context = self._playwright.chromium.launch_persistent_context(**kwargs)
                    print(f"Using Playwright Chromium for {self.platform} login.")
                break
            except Exception as exc:
                last_error = exc
                if channel is None:
                    self._playwright.stop()
                    self._playwright = None
                    if "Executable doesn't exist" in str(exc):
                        raise RuntimeError(
                            "Playwright Chromium is not installed. Run:\n"
                            "  python -m job_bot.cli setup\n"
                            "Then retry login."
                        ) from exc
                    raise
        if not self._context and last_error:
            raise last_error
        return self._context

    def get_page(self) -> Page:
        context = self.open()
        if context.pages:
            page = context.pages[0]
        else:
            page = context.new_page()
        try:
            page.bring_to_front()
        except Exception:
            pass
        return page

    def close(self) -> None:
        if self._context:
            self._context.close()
            self._context = None
        if self._playwright:
            self._playwright.stop()
            self._playwright = None

    def __enter__(self) -> "SessionManager":
        self.open()
        return self

    def __exit__(self, *args) -> None:
        self.close()


@contextmanager
def browser_session(
    platform: str,
    headless: bool = False,
    slow_mo_ms: int = 0,
    profile_id: Optional[str] = None,
) -> Generator[SessionManager, None, None]:
    manager = SessionManager(platform, headless=headless, slow_mo_ms=slow_mo_ms, profile_id=profile_id)
    try:
        yield manager
    finally:
        manager.close()


def launch_context(platform: str, headless: bool = False) -> BrowserContext:
    manager = SessionManager(platform, headless=headless)
    return manager.open()


def close_context(context: BrowserContext) -> None:
    playwright = getattr(context, "_playwright", None)
    context.close()
    if playwright:
        playwright.stop()


def is_logged_in(page: Page, platform: str, navigate: bool = True) -> bool:
    if platform == "naukri":
        from job_bot.browser.naukri_login import is_logged_in_on_page
        if not navigate:
            return is_logged_in_on_page(page)
        home = PLATFORM_HOME_URLS.get(platform, "")
        try:
            page.goto(home, wait_until="domcontentloaded", timeout=45000)
            page.wait_for_timeout(2000)
        except Exception as exc:
            logger.warning("Could not open home for %s: %s", platform, exc)
            return False
        return is_logged_in_on_page(page)

    checks = {
        "instahyre": ["a[href*='login']"],
        "iimjobs": ["a.login", ".login-btn"],
        "wellfound": ["a[href*='login']", "button:has-text('Log in')"],
        "angellist": ["a[href*='login']", "button:has-text('Log in')"],
        "foundit": ["a[href*='login']", ".login-btn"],
    }
    if navigate:
        home = PLATFORM_HOME_URLS.get(platform, PLATFORM_LOGIN_URLS.get(platform, ""))
        if home:
            try:
                page.goto(home, wait_until="domcontentloaded", timeout=45000)
                page.wait_for_timeout(2000)
            except Exception as exc:
                logger.warning("Could not open home for %s: %s", platform, exc)
                return False

    login_selectors = checks.get(platform, [])
    for selector in login_selectors:
        try:
            if page.locator(selector).count() > 0 and page.locator(selector).first.is_visible():
                return False
        except Exception:
            continue
    url = page.url.lower()
    if "login" in url or "nlogin" in url:
        return False
    return True


def _resolve_credentials(profile_id: Optional[str], email: Optional[str] = None) -> tuple[Optional[str], Optional[str]]:
    env_email = os.environ.get(f"NAUKRI_{(profile_id or 'DEFAULT').upper()}_EMAIL")
    env_password = os.environ.get(f"NAUKRI_{(profile_id or 'DEFAULT').upper()}_PASSWORD")
    if not env_email and profile_id:
        env_email = os.environ.get("NAUKRI_EMAIL")
        env_password = os.environ.get("NAUKRI_PASSWORD")
    return email or env_email, env_password


def wait_for_manual_login(
    page: Page,
    platform: str,
    timeout_seconds: int = 600,
    email: Optional[str] = None,
    password: Optional[str] = None,
) -> bool:
    if platform == "naukri":
        from job_bot.browser.naukri_login import open_login_page, try_fill_credentials
        open_login_page(page)
        try_fill_credentials(page, email, password)
    else:
        login_url = PLATFORM_LOGIN_URLS.get(platform, "")
        if login_url:
            page.goto(login_url, wait_until="domcontentloaded", timeout=45000)
            page.wait_for_timeout(2000)

    print("\n" + "=" * 50)
    print("  BROWSER IS OPEN — log in manually in the window")
    print("=" * 50)
    if email and password:
        print("Email/password pre-filled from .env — complete OTP/CAPTCHA if shown.")
    elif email:
        print(f"Email pre-filled: {email}")
        print("Enter your password in the browser.")
    else:
        print("Enter email and password in the browser.")
    print("\nThe browser will NOT navigate away while you type.")
    print("Press ENTER here when login is complete (or wait for auto-detect).\n")

    deadline = time.time() + timeout_seconds
    logged_in = False

    while time.time() < deadline:
        if is_logged_in(page, platform, navigate=False):
            logged_in = True
            break
        page.wait_for_timeout(1500)

    if not logged_in:
        print("Auto-detect timed out. If you logged in, press ENTER to save session...")
        try:
            input()
            logged_in = is_logged_in(page, platform, navigate=True)
        except EOFError:
            pass
    else:
        print(f">>> Login detected for {platform}.")
        print("Press ENTER to close browser and save session...")
        try:
            input()
        except EOFError:
            page.wait_for_timeout(3000)

    if logged_in:
        print(">>> Session saved.")
    else:
        print(">>> Login not confirmed.")
    return logged_in


def login_platform(
    platform: str,
    timeout_seconds: int = 600,
    skip_if_logged_in: bool = True,
    profile_id: Optional[str] = None,
    verify: bool = False,
    reset: bool = False,
    email: Optional[str] = None,
    password: Optional[str] = None,
) -> bool:
    label = PLATFORM_LABELS.get(platform, platform)
    who = f" ({profile_id})" if profile_id else ""
    print(f"\n{'=' * 50}")
    print(f"  {label}{who}")
    print(f"{'=' * 50}")

    if reset:
        reset_session(platform, profile_id)

    session_dir = get_user_data_dir(platform, profile_id)
    print(f"Session folder: {session_dir.resolve()}")

    cred_email, cred_password = _resolve_credentials(profile_id, email)

    with browser_session(platform, headless=False, slow_mo_ms=150, profile_id=profile_id) as session:
        page = session.get_page()

        if skip_if_logged_in and not verify:
            logged_in = is_logged_in(page, platform, navigate=True)
            if logged_in:
                print(f">>> Already logged in to {platform}.")
                print(f">>> URL: {page.url}")
                print("\nTo log in as a different user:")
                print(f"  python -m job_bot.cli login --platform {platform} --profile {profile_id or 'rohan'} --force --reset-session")
                return True

        if verify:
            is_logged_in(page, platform, navigate=True)
            print(f">>> Verify account in browser. URL: {page.url}")
            print("Press ENTER when done...")
            try:
                input()
            except EOFError:
                page.wait_for_timeout(15000)
            return is_logged_in(page, platform, navigate=True)

        return wait_for_manual_login(
            page, platform, timeout_seconds,
            email=cred_email, password=cred_password,
        )


def login_all_platforms(
    platforms: Optional[list[str]] = None,
    timeout_seconds: int = 600,
    skip_if_logged_in: bool = True,
) -> dict[str, bool]:
    targets = platforms or ALL_PLATFORMS
    results: dict[str, bool] = {}
    total = len(targets)

    print(f"\nOpening {total} portal(s) for one-time manual login.\n")

    for i, platform in enumerate(targets, start=1):
        print(f"[{i}/{total}] Starting login for {platform}...")
        try:
            results[platform] = login_platform(
                platform,
                timeout_seconds=timeout_seconds,
                skip_if_logged_in=skip_if_logged_in,
            )
        except Exception as exc:
            logger.error("Login failed for %s: %s", platform, exc)
            results[platform] = False
        print(f"[{i}/{total}] {platform}: {'OK' if results[platform] else 'FAILED'}")

    print(f"\nSessions saved under: {SESSIONS_DIR.resolve()}")
    return results


def ensure_logged_in(
    platform: str,
    interactive: bool = True,
    timeout_seconds: int = 600,
    profile_id: Optional[str] = None,
) -> bool:
    with browser_session(platform, headless=False, profile_id=profile_id) as session:
        page = session.get_page()
        if is_logged_in(page, platform, navigate=True):
            print(f"Already logged in to {platform}.")
            return True
        if not interactive:
            return False
        cred_email, cred_password = _resolve_credentials(profile_id)
        return wait_for_manual_login(page, platform, timeout_seconds, cred_email, cred_password)


def human_delay(min_ms: int = 800, max_ms: int = 2000) -> None:
    import random
    time.sleep(random.uniform(min_ms / 1000, max_ms / 1000))


def is_naukri_url(url: str) -> bool:
    return "naukri.com" in (url or "").lower()


def wait_for_manual_apply(
    page: Page,
    job_title: str = "",
    company: str = "",
    timeout_seconds: int = 900,
    suggestions_text: Optional[str] = None,
    suggestion_set: Optional["FillSuggestionSet"] = None,
) -> None:
    """Keep the browser open until the user clicks Done in the overlay panel."""
    from job_bot.browser.apply_overlay import (
        inject_apply_overlay,
        is_apply_done,
        overlay_present,
    )

    page.wait_for_timeout(1500)

    if suggestion_set:
        for attempt in range(3):
            try:
                inject_apply_overlay(page, suggestion_set)
                if overlay_present(page):
                    break
            except Exception as exc:
                print(f"Overlay inject attempt {attempt + 1} failed: {exc}")
            page.wait_for_timeout(1500)

    label = f"{job_title} at {company}".strip(" at ") or "this job"
    print("\n" + "=" * 50)
    print("  EXTERNAL APPLY — complete the form in the browser")
    print("=" * 50)
    print(f"Job: {label}")
    print(f"URL: {page.url}")

    if suggestions_text:
        print(suggestions_text)

    print("\nThe browser will STAY OPEN until you click Done.")
    print("Use the floating 'Job Bot' panel on the right — Copy fields, then")
    print("click 'Done applying — close when finished' when you are done.\n")

    deadline = time.time() + timeout_seconds
    last_reinject = time.time()

    while time.time() < deadline:
        if is_apply_done(page):
            print("Done clicked in browser panel.")
            return

        if suggestion_set and time.time() - last_reinject > 3:
            if not overlay_present(page):
                try:
                    inject_apply_overlay(page, suggestion_set)
                except Exception:
                    pass
            last_reinject = time.time()

        page.wait_for_timeout(500)

    print(f"Timed out after {timeout_seconds}s — saving screenshot.")
