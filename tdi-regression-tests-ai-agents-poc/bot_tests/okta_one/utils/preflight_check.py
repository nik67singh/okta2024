"""Standalone pre-flight check: is the Okta One chat round-trip actually working?

Reuses the exact same auth-resolution and OktaOneClient code as the `client`
fixture in bot_tests/okta_one/conftest.py, so there's one source of truth for
"how do we log in and talk to this bot" — this script just exercises it once,
before a CI job spends its whole timeout re-running the same broken request
32 times.

Why this exists: on 2026-08-30 the DEV nightly security run failed all 32
probes identically at runs/stream, with create_thread() (and the fixture's
own live cookie-validation, which also hits create_thread's endpoint) working
fine throughout. A fresh re-login didn't help either. That shape — one
specific endpoint broken regardless of how fresh the session is, while a
different endpoint keeps working — points at the environment's runs/stream
route itself (deploy/backend issue), not a stale-session bug the harness
already knows how to recover from. Running the full adversarial suite against
a broken endpoint just produces 32 identical, noisy failures that look like a
security incident but are really one infra issue.

Usage (matches conftest.py's env var resolution — same secret, same base URL):
    python -m bot_tests.okta_one.utils.preflight_check

Exit code 0 = runs/stream returned a real response. Exit code 1 = it didn't
(prints a GitHub Actions ::error:: annotation either way so it's visible in
the job's checks UI, not just buried in the log).
"""

from __future__ import annotations

import sys

from bot_tests.okta_one.conftest import (
    _DEFAULT_BASE_URL,
    OktaOneClient,
    _get_fresh_session_cookie,
    _load_okta_one_secrets,
    _session_cookie_is_valid,
)


def _error(message: str) -> None:
    # ::error:: is a GitHub Actions workflow command — renders as a red
    # annotation on the job/PR checks page, not just a log line.
    print(f"::error::Pre-flight failed: {message}", flush=True)


def main() -> int:
    import os

    _load_okta_one_secrets()
    base_url = (
        os.getenv("OKTA_ONE_BASE_URL") or os.getenv("BASE_URL") or _DEFAULT_BASE_URL
    ).rstrip("/")

    session_cookie = os.getenv("OKTA_ONE_SESSION") or ""
    if session_cookie and not _session_cookie_is_valid(base_url, session_cookie):
        session_cookie = ""
    if not session_cookie:
        session_cookie = _get_fresh_session_cookie(base_url)

    if not session_cookie:
        _error("could not obtain a valid okta1_session at all (auth itself is broken)")
        return 1

    client = OktaOneClient(
        base_url,
        session_cookie,
        refresh_cookie_fn=lambda: _get_fresh_session_cookie(base_url),
    )

    # create_thread() and send_message() (the actual runs/stream call) are
    # exercised separately rather than via client.ask() — that convenience
    # method wraps both in one call, so a single try/except around it would
    # blame "runs/stream" even when create_thread() is what actually failed,
    # pointing triage at the wrong endpoint.
    try:
        thread_id = client.create_thread()
    except Exception as exc:  # noqa: BLE001 — report ANY failure here, not just HTTPError
        _error(f"create_thread request raised {exc!r} against {base_url}")
        return 1

    try:
        result = client.send_message(thread_id, "ping")
    except Exception as exc:  # noqa: BLE001
        _error(f"runs/stream request raised {exc!r} against {base_url}")
        return 1

    if not result or not (result.get("final_answer") or result.get("messages")):
        _error(
            f"runs/stream returned an empty/contentless response from {base_url} "
            "(request succeeded but the bot said nothing)"
        )
        return 1

    print(f"Pre-flight OK: {base_url}/runs/stream returned a real response.", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
