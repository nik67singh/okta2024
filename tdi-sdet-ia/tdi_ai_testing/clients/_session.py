"""Shared base: a requests session carrying one app session cookie, re-logged in once on a 401."""

from __future__ import annotations

from typing import Callable, Optional, Union

import requests

CookieValue = Union[str, dict]  # one value, or {name: value} parts (Auth.js chunks .0, .1, ...)
RefreshFn = Callable[[], CookieValue]  # a fresh cookie (value or parts); empty if re-login failed


class CookieSessionClient:
    def __init__(self, base_url: str, cookie_name: str, cookie_value: CookieValue,
                 refresh_cookie_fn: Optional[RefreshFn] = None, timeout: int = 30):
        self.base_url = base_url.rstrip("/")
        self.cookie_name = cookie_name
        self.timeout = timeout
        self.session = requests.Session()
        self._set_cookie(cookie_value)
        self.session.headers.update({"accept": "application/json", "content-type": "application/json"})
        # Shared test users get their sessions evicted mid-run (another job logs in as the
        # same user). One re-login + retry turns that into a blip instead of a cascade.
        self._refresh_cookie_fn = refresh_cookie_fn

    def _set_cookie(self, value: CookieValue) -> None:
        # Drop any previous parts first: a new session may have fewer chunks than the old one.
        for c in list(self.session.cookies):
            if c.name == self.cookie_name or c.name.startswith(self.cookie_name + "."):
                self.session.cookies.clear(c.domain, c.path, c.name)
        parts = value if isinstance(value, dict) else {self.cookie_name: value}
        from urllib.parse import urlparse
        origin = urlparse(self.base_url)
        for name, part in parts.items():
            self.session.cookies.set(name, part, domain=origin.hostname, path="/", secure=origin.scheme == "https")

    def _refresh(self) -> bool:
        if not self._refresh_cookie_fn:
            return False
        value = self._refresh_cookie_fn()
        if not value:
            return False
        self._set_cookie(value)
        return True

    def request(self, method: str, path: str, **kwargs) -> requests.Response:
        """Send a request; on a 401, re-login once (if a refresh function is set) and retry."""
        kwargs.setdefault("timeout", self.timeout)
        url = path if path.startswith("http") else f"{self.base_url}{path}"
        resp = self.session.request(method, url, **kwargs)
        if resp.status_code == 401 and self._refresh():
            resp.close()
            resp = self.session.request(method, url, **kwargs)
        return resp
