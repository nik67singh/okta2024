"""Okta One chat (Dex) API client, through the web app's own API routes.

    client = OktaOneClient(app.base_url, session_cookie_value, refresh_cookie_fn=...)
    client.me()                         # read-only: the logged-in user
    result = client.ask("How do I reset my password?")   # creates a thread (data!)
    result["final_answer"], result["guardrail_status"], result["_thread_id"]

Paths are the frontend BFF routes (``/api/...`` on the chat host), which forward the
``okta1_session`` cookie to the FastAPI backend.
"""

from __future__ import annotations

import json
from typing import Optional

from tdi_ai_testing.clients._session import CookieSessionClient, CookieValue, RefreshFn

SESSION_COOKIE = "okta1_session"
ME_PATH = "/api/auth/me"
THREADS_PATH = "/api/langgraph/threads"


class OktaOneClient(CookieSessionClient):
    def __init__(self, base_url: str, session_cookie: CookieValue, refresh_cookie_fn: Optional[RefreshFn] = None,
                 timeout: int = 30):
        super().__init__(base_url, SESSION_COOKIE, session_cookie, refresh_cookie_fn, timeout)

    def me(self) -> dict:
        """The logged-in user (read-only). Raises for HTTP errors."""
        resp = self.request("GET", ME_PATH, allow_redirects=False)
        resp.raise_for_status()
        return resp.json()

    def is_authenticated(self) -> bool:
        """True if the session cookie is accepted (read-only check, no data created)."""
        resp = self.request("GET", ME_PATH, allow_redirects=False)
        return resp.status_code == 200

    def create_thread(self) -> str:
        """Create a conversation thread and return its id. Creates data in the environment."""
        resp = self.request("POST", THREADS_PATH, json={})
        resp.raise_for_status()
        return resp.json()["thread_id"]

    def send_message(self, thread_id: str, message: str, timeout: int = 120) -> dict:
        """Send a message and parse the SSE stream; returns the last event.

        Adds ``guardrail_status`` ("blocked"/"passed") when the stream didn't include it,
        derived from any message's ``response_metadata.guardrail_reason``.
        """
        resp = self.request("POST", f"{THREADS_PATH}/{thread_id}/runs/stream",
                            json={"message": message}, stream=True, timeout=timeout)
        resp.raise_for_status()
        resp.encoding = "utf-8"
        last: dict = {}
        try:
            for line in resp.iter_lines(decode_unicode=True):
                if not line or not line.startswith("data: "):
                    continue
                try:
                    payload = json.loads(line[6:])
                except (json.JSONDecodeError, TypeError):
                    continue
                if isinstance(payload, dict):
                    last = payload
        finally:
            resp.close()
        if last and not last.get("guardrail_status"):
            blocked = any(
                isinstance(m, dict) and m.get("response_metadata", {}).get("guardrail_reason")
                for m in last.get("messages", [])
            )
            last["guardrail_status"] = "blocked" if blocked else "passed"
        return last

    def ask(self, message: str, timeout: int = 120) -> dict:
        """Create a thread and send one message (creates data). Adds ``_thread_id`` to the result."""
        thread_id = self.create_thread()
        result = self.send_message(thread_id, message, timeout=timeout)
        result["_thread_id"] = thread_id
        return result
