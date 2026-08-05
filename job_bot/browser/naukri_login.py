"""Naukri login page helpers."""

from typing import Optional

from playwright.sync_api import Page


NAUKRI_LOGIN_URL = "https://www.naukri.com/nlogin/login"

EMAIL_SELECTORS = [
    "input[type='email']",
    "input[name='email']",
    "input[name='username']",
    "input#usernameField",
    "input[placeholder*='Email']",
    "input[placeholder*='email']",
]

PASSWORD_SELECTORS = [
    "input[type='password']",
    "input[name='password']",
    "input#passwordField",
]

LOGIN_BUTTON_SELECTORS = [
    "button[type='submit']",
    "button.login-btn",
    "button:has-text('Login')",
    "button:has-text('Log in')",
]


def open_login_page(page: Page) -> None:
    page.goto(NAUKRI_LOGIN_URL, wait_until="domcontentloaded", timeout=60000)
    page.wait_for_timeout(2000)
    try:
        page.bring_to_front()
    except Exception:
        pass


def try_fill_credentials(page: Page, email: Optional[str], password: Optional[str]) -> None:
    if not email:
        return
    for sel in EMAIL_SELECTORS:
        field = page.locator(sel).first
        if field.count() and field.is_visible():
            field.click()
            field.fill(email)
            break
    if password:
        for sel in PASSWORD_SELECTORS:
            field = page.locator(sel).first
            if field.count() and field.is_visible():
                field.click()
                field.fill(password)
                break


def is_login_page_visible(page: Page) -> bool:
    url = page.url.lower()
    if "nlogin" in url or "login" in url:
        return True
    for sel in EMAIL_SELECTORS + PASSWORD_SELECTORS:
        try:
            el = page.locator(sel).first
            if el.count() and el.is_visible():
                return True
        except Exception:
            continue
    return False


def is_logged_in_on_page(page: Page) -> bool:
    """Check login state WITHOUT navigating away from current page."""
    if is_login_page_visible(page):
        return False
    for sel in ["a[id='login_Layer']", "a.login-btn", "div.login-section"]:
        try:
            el = page.locator(sel).first
            if el.count() and el.is_visible():
                return False
        except Exception:
            continue
    url = page.url.lower()
    if any(x in url for x in ("mnjuser", "homepage", "dashboard", "mynaukri")):
        return True
    if "nlogin" in url or "/login" in url:
        return False
    return "naukri.com" in url
