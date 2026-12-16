"""Reuse one logged-in session across tests (and optionally across runs).

Logging the shared test user in for every test is slow and can evict other sessions
of the same user. A ``SessionCookieManager`` logs in once (with any login function you
give it), keeps the cookies, and checks they still work before handing them out.

    from tdi_ai_testing.ui.session_cookies import SessionCookieManager, inject_cookies

    manager = SessionCookieManager(app, login_fn)       # login_fn: async () -> list[cookie dict]
    cookies = await manager.get_cookies()
    await inject_cookies(context, cookies)

Disk cache: off by default. Set ``TDI_SESSION_CACHE_DIR`` (an existing private folder)
to reuse cookies across pytest runs; files are written owner-only (0600) and named
after the app. The cache holds a live session: never commit it.
"""

from __future__ import annotations

import json
import os
import time
from pathlib import Path
from typing import Awaitable, Callable, Optional

from playwright.async_api import BrowserContext

from tdi_ai_testing.ui.web_login import OktaWebApp, has_session_cookie

LoginFn = Callable[[], Awaitable[list]]
ValidFn = Callable[[list], Awaitable[bool]]


async def inject_cookies(context: BrowserContext, cookies: list) -> None:
    """Add cookies (Playwright cookie dicts) to a browser context."""
    await context.add_cookies(cookies)


def cookie_dict(name: str, value: str, base_url: str) -> dict:
    """A Playwright cookie dict for a session cookie value obtained without a browser."""
    from urllib.parse import urlparse
    host = urlparse(base_url).hostname or ""
    return {"name": name, "value": value, "domain": host, "path": "/",
            "httpOnly": True, "secure": base_url.startswith("https"), "sameSite": "Lax"}


class SessionCookieManager:
    """Login once, hand out cookies, re-login only when they stop working."""

    def __init__(self, app: OktaWebApp, login_fn: LoginFn, *, is_valid: Optional[ValidFn] = None,
                 cache_dir: Optional[str] = None):
        self.app = app
        self._login_fn = login_fn
        self._is_valid = is_valid
        self._cookies: Optional[list] = None
        cache_dir = cache_dir if cache_dir is not None else os.environ.get("TDI_SESSION_CACHE_DIR", "")
        from hashlib import sha256

        app_key = sha256(app.base_url.rstrip("/").encode("utf-8")).hexdigest()[:16]
        self._cache_file = Path(cache_dir) / f"tdi_session_{app.name}_{app_key}.json" if cache_dir else None

    def _structurally_ok(self, cookies: Optional[list]) -> bool:
        if not cookies:
            return False
        names = [c.get("name", "") for c in cookies]
        if not has_session_cookie(names, self.app.session_cookie):
            return False
        now = time.time()
        for c in cookies:
            if c.get("name", "").startswith(self.app.session_cookie):
                expires = c.get("expires", -1)
                if expires not in (-1, None) and expires < now:
                    return False
        return True

    async def _usable(self, cookies: Optional[list]) -> bool:
        if not self._structurally_ok(cookies):
            return False
        if self._is_valid is None:
            return True
        try:
            return await self._is_valid(cookies)
        except Exception as exc:  # treat as expired: log in again, but say why
            print(f"  [session] validity check failed ({type(exc).__name__}); logging in again", flush=True)
            return False

    def _read_cache(self) -> Optional[list]:
        if not self._cache_file or not self._cache_file.is_file():
            return None
        try:
            return json.loads(self._cache_file.read_text())
        except (OSError, ValueError):
            return None

    def _write_cache(self, cookies: list) -> None:
        if not self._cache_file:
            return
        try:
            fd = os.open(self._cache_file, os.O_WRONLY | os.O_CREAT, 0o600)
            with os.fdopen(fd, "w") as handle:
                os.fchmod(handle.fileno(), 0o600)
                handle.truncate(0)
                json.dump(cookies, handle)
        except OSError as exc:  # caching is an optimisation; a failed write must not fail the test
            print(f"  [session] could not write session cache {self._cache_file}: {type(exc).__name__}", flush=True)

    def clear(self) -> None:
        self._cookies = None
        if self._cache_file and self._cache_file.exists():
            self._cache_file.unlink()

    async def get_cookies(self, force_refresh: bool = False) -> list:
        """Cookies for a logged-in session: memory → disk cache → fresh login."""
        if not force_refresh:
            if await self._usable(self._cookies):
                return self._cookies
            cached = self._read_cache()
            if await self._usable(cached):
                self._cookies = cached
                return cached
        cookies = await self._login_fn()
        if not self._structurally_ok(cookies):
            raise RuntimeError(f"login for {self.app.name} returned no {self.app.session_cookie!r} cookie")
        self._cookies = cookies
        self._write_cache(cookies)
        return cookies
