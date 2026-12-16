"""Okta One Studio API client, through the Studio web app (session cookie, no bearer token).

The web app forwards requests to studio-api with the user's Okta ID token, so tests only
need the NextAuth session cookie (``__Secure-authjs.session-token``):

    client = StudioClient(app.base_url, session_cookie_value)
    client.api("GET", "/api/skills")             # studio-api path; sent as /api/studio/skills on the web app
    client.rag_search("vpn policy", skill_name="...")

``STUDIO_SKILL_NAME`` (env, name only) is the default ``x-skill-name`` for RAG calls.
"""

from __future__ import annotations

import os
from typing import Optional

import requests

from tdi_ai_testing.auth.okta_oidc_cookie import AUTHJS_COOKIE
from tdi_ai_testing.clients._session import CookieSessionClient, CookieValue, RefreshFn

STUDIO_PROXY_PREFIX = "/api/studio"
RAG_SEARCH_PATH = "/api/fastapi/rag/search"
# The web app's proxy forwards /api/studio/<rest> to studio-api /api/<rest> (it adds the /api itself).
_AUTHENTICATED = (200, 403)  # 403 = logged in but not allowed: still a working session


class StudioClient(CookieSessionClient):
    def __init__(self, base_url: str, session_cookie: CookieValue, refresh_cookie_fn: Optional[RefreshFn] = None,
                 timeout: int = 60, cookie_name: str = AUTHJS_COOKIE):
        super().__init__(base_url, cookie_name, session_cookie, refresh_cookie_fn, timeout)

    def api(self, method: str, path: str, **kwargs) -> requests.Response:
        """Call studio-api through the web app proxy. ``path`` is the studio-api path, e.g. ``/api/skills``."""
        kwargs.setdefault("allow_redirects", False)
        rest = path.lstrip("/")
        rest = rest[len("api/"):] if rest.startswith("api/") else rest
        return self.request(method, f"{STUDIO_PROXY_PREFIX}/{rest}", **kwargs)

    def is_authenticated(self) -> bool:
        """True if the session is accepted (HTTP 200, or 403 = authenticated but not authorized).

        Anything else (redirect to /signin, 401, 404, 5xx) is not proof of a working session.
        """
        resp = self.api("GET", "/api/rbac/access")  # needs a logged-in user; the health routes are public
        return resp.status_code in _AUTHENTICATED

    def rag_search(self, query: str, k: int = 5, collection_ids=None, skill_name: Optional[str] = None,
                   timeout: Optional[int] = None) -> dict:
        """POST a RAG search and return the JSON response. Raises for HTTP errors."""
        skill = skill_name or os.environ.get("STUDIO_SKILL_NAME", "")
        headers = {"x-skill-name": skill} if skill else {}
        resp = self.request("POST", RAG_SEARCH_PATH, json={"query": query, "k": k, "collection_ids": collection_ids},
                            headers=headers, timeout=timeout or self.timeout)
        resp.raise_for_status()
        return resp.json()
