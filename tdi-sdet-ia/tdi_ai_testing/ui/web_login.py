"""Browser login for web apps behind Okta: Okta One chat and Okta One Studio.

    from tdi_ai_testing.ui.web_login import okta_one_chat, okta_one_studio, okta_web_login
    from tdi_ai_testing.ui.okta_login import LoginCredentials

    app = okta_one_chat("uat")                 # or okta_one_studio("uat"), or your own OktaWebApp(...)
    await okta_web_login(page, app, LoginCredentials(email, password))
    # page is now logged in; the session cookie is in page.context

Flow: open the app's sign-in page → click its "Continue with Okta" button → run the
Okta steps with OktaLoginPage in generic mode → done when ``logged_in_check(app)`` is
true: back on the app host, off its login paths, session cookie set, ready element
visible.

Env overrides for the base URLs (names only): ``OKTA_ONE_WEB_BASE_URL``,
``STUDIO_WEB_BASE_URL``. Deliberately not ``BASE_URL``: secrets often carry that key.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from urllib.parse import parse_qs, urlparse

from playwright.async_api import Page

from tdi_ai_testing.ui.okta_login import LoginCredentials, OktaLoginPage

_OKTA_ONE_HOSTS = {"dev": "https://one.dev.atko.ai", "uat": "https://one.uat.atko.ai", "prod": "https://one.atko.ai"}
_STUDIO_HOSTS = {"dev": "https://studio.one.dev.atko.ai", "uat": "https://studio.one.uat.atko.ai",
                 "prod": "https://studio.one.atko.ai"}


@dataclass(frozen=True)
class OktaWebApp:
    """What a web app's Okta login looks like."""
    name: str
    base_url: str
    entry_path: str = "/login"
    start_button: str | None = "Continue with Okta"
    session_cookie: str = "okta1_session"
    login_paths: tuple[str, ...] = ("/login", "/signin", "/api/auth/")
    ready_selector: str | None = None
    extra: dict = field(default_factory=dict, compare=False)

    @property
    def host(self) -> str:
        return urlparse(self.base_url).netloc

    def url(self, path: str = "/") -> str:
        return self.base_url.rstrip("/") + path


def _env_base(env: str, table: dict[str, str], override_var: str) -> str:
    if os.environ.get(override_var):
        return os.environ[override_var].rstrip("/")
    try:
        return table[env.lower()]
    except KeyError:
        raise ValueError(f"unknown environment {env!r}; expected one of {sorted(table)} or set {override_var}") from None


def okta_one_chat(env: str = "dev") -> OktaWebApp:
    """The Okta One chat app (Dex). Session cookie ``okta1_session``; ready when the prompt box shows."""
    return OktaWebApp(
        name="okta-one-chat",
        base_url=_env_base(env, _OKTA_ONE_HOSTS, "OKTA_ONE_WEB_BASE_URL"),
        entry_path="/login",
        session_cookie="okta1_session",
        login_paths=("/login", "/api/auth/"),
        ready_selector="textarea[placeholder*='Ask']",
    )


def okta_one_studio(env: str = "dev") -> OktaWebApp:
    """Okta One Studio (NextAuth v5). Session cookie ``__Secure-authjs.session-token``."""
    return OktaWebApp(
        name="okta-one-studio",
        base_url=_env_base(env, _STUDIO_HOSTS, "STUDIO_WEB_BASE_URL"),
        entry_path="/signin",
        session_cookie="__Secure-authjs.session-token",
        login_paths=("/signin", "/api/auth/", "/api/okta-one/"),
        ready_selector=None,
    )


def has_session_cookie(names: list[str], cookie_name: str) -> bool:
    """True if the session cookie is present, including NextAuth's split ``name.0`` / ``name.1`` form."""
    return any(n == cookie_name or n.startswith(cookie_name + ".") for n in names)


def logged_in_check(app: OktaWebApp):
    """An async ``check(page) -> bool`` that is true once ``page`` is logged in to ``app``."""
    async def check(page: Page) -> bool:
        url = urlparse(page.url)
        if url.netloc != app.host or url.path.startswith(app.login_paths) or "error" in parse_qs(url.query):
            return False
        names = [c["name"] for c in await page.context.cookies(app.base_url)]
        if not has_session_cookie(names, app.session_cookie):
            return False
        if app.ready_selector:
            return await page.locator(app.ready_selector).first.is_visible()
        return True
    return check


async def okta_web_login(page: Page, app: OktaWebApp, credentials: LoginCredentials, *, timeout_s: int = 90) -> None:
    """Log ``page`` in to ``app`` through Okta. No-op if it's already logged in. Raises on failure."""
    check = logged_in_check(app)
    await page.goto(app.url(app.entry_path), wait_until="domcontentloaded", timeout=30_000)
    if await check(page):
        return
    if app.start_button:
        from playwright.async_api import TimeoutError as PWTimeout

        button = page.get_by_role("button", name=app.start_button)
        for _ in range(150):
            if await check(page):
                return
            if await button.is_visible():
                break
            await page.wait_for_timeout(100)
        else:
            raise PWTimeout("Neither the logged-in page nor the Okta sign-in button became ready within 15s")
        await button.click()
    login = OktaLoginPage(page, is_logged_in=check, landing_timeout_s=timeout_s)
    await login.complete_login_on_current_page(credentials)
