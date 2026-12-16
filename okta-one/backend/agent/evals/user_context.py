"""Shared eval user context — the ``/auth/me`` → agent-context mapping.

Every eval target needs the same thing: the context dict the production API
builds for the agent, so an eval run sees the same ``user_id`` / ``ref_id`` /
``user_meta`` a real request would. This module owns that one mapping.

Extracted from ``evals/run_local.py`` so the HR-case runner
(``evals/mcp/servicenow/hr_case/run_hr_case.py``) can reuse it without importing
``run_local`` — which carries import-time ``dotenv`` and ``sys.path`` side
effects. Both runners import from here.

The mapping mirrors ``api/.../routers/langgraph.py::_build_context()``. When it
changes there, change it here.
"""
from __future__ import annotations

import json
import os
import urllib.error
import urllib.request

DEFAULT_EVAL_API_URL = "https://api.one.dev.atko.ai"

# API path prefix for the FastAPI/proxy endpoints. The standalone backend
# (api.one.<env>.atko.ai) serves them under /api/v1;
# the Next.js frontend proxy (one.<env>.atko.ai) exposes the same routes under
# /api (no v1). Override with EVAL_API_PREFIX=/api when targeting one.dev.atko.ai.
API_PREFIX = (
    os.environ.get("EVAL_API_PREFIX", "/api").strip().strip('"').strip("'").rstrip("/")
)

# Context used when no session cookie is available. Intentionally empty: the
# agent falls back to its own defaults, and TEST_USER_ID / TEST_REF_ID cover the
# HR-case path (see hr_case/src/langsmith_target.py).
FALLBACK_EVAL_CONTEXT: dict = {}


def user_meta_from_env() -> dict:
    """Build a ``user_meta`` dict from ``USER_META_*`` environment variables.

    The offline fallback for ``fetch_user_context``'s ``user_meta``: same
    convention ``evals/chat.py`` uses, so one ``.env`` serves both.

        USER_META_EMAIL=user@okta.com
        USER_META_DEPARTMENT=Engineering

    becomes ``{"email": "user@okta.com", "department": "Engineering"}``. Empty
    values are dropped, so an unset variable never masks the real context.
    """
    prefix = "USER_META_"
    return {
        key[len(prefix):].lower(): value
        for key, value in os.environ.items()
        if key.startswith(prefix) and value
    }


def fetch_user_context(api_url: str, session_cookie: str | None) -> dict:
    """Fetch real user context from the deployed API's ``/auth/me`` endpoint.

    Returns the same context dict the production API sends to the agent, or
    ``FALLBACK_EVAL_CONTEXT`` if the cookie is missing or the request fails.
    Never raises — a context fetch failure degrades the run rather than aborting
    it, because most datasets do not depend on a real user.
    """
    if not session_cookie:
        print("[eval] No session cookie — using fallback context (user_id=eval-user)")
        return dict(FALLBACK_EVAL_CONTEXT)

    # Strip quotes an `.env` value may carry. A quoted EVAL_API_URL produced
    # `"https://…"/api/v1/auth/me` → "unknown url type", which silently fell back
    # to a context with no ref_id, so every connector read as not-connected.
    api_url = (api_url or "").strip().strip('"').strip("'")
    session_cookie = session_cookie.strip().strip('"').strip("'")

    url = f"{api_url.rstrip('/')}{API_PREFIX}/auth/me"
    req = urllib.request.Request(url, headers={"Cookie": f"okta1_session={session_cookie}"})
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            data = json.loads(resp.read().decode())
    except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError,
            json.JSONDecodeError) as exc:
        print(f"[eval] Failed to fetch user context from {url}: {exc}")
        print("[eval] Falling back to minimal context (user_id=eval-user)")
        print("[eval] WARNING: the fallback context carries NO ref_id, so every "
              "ServiceNow connector will report 'not connected' and no MCP tool "
              "will execute. Refresh the okta1_session cookie before trusting "
              "this run's scores.")
        return dict(FALLBACK_EVAL_CONTEXT)

    if not data.get("token_ref_id"):
        print("[eval] WARNING: /auth/me returned no token_ref_id — ServiceNow "
              "connectors will report 'not connected' and no MCP tool will execute.")

    user = data.get("user", {}) or {}
    return {
        "user_id": user.get("sub", ""),
        "ref_id": data.get("token_ref_id", ""),
        "user_meta": {
            "email": user.get("email", ""),
            "country": user.get("country", ""),
            "state": user.get("state", ""),
            "department": user.get("department", ""),
            "direct_report": user.get("direct_report", False),
            "location": user.get("location", ""),
            "manager": user.get("manager", ""),
            "worker_type": user.get("worker_type", ""),
            "employee_number": user.get("employee_number", ""),
        },
    }
