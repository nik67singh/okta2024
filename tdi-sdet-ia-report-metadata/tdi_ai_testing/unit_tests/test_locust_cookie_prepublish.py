"""
Unit tests for auth.ensure_cookie_published — the pre-spawn SESSION_COOKIE guarantee.

Regression cover for this failure, observed on a deployed run: the environment was
switched from uat to dev in the UI, workers spawned ~1s later, and every user died in
on_start with

    RuntimeError: SESSION_COOKIE not found in secret 'Okta_One_Studio_DEV_Credentials'
                  — the master should publish it before test users start

The run recorded zero requests ("No requests found — skipping report save"). The cookie
appeared 39s later, when the master's polling loop next ticked. That delay is what makes
this look intermittent rather than deterministic: the window is bounded by
AUTH_MASTER_CHECK_INTERVAL (60s by default), so whether a run fails depends only on where
in that cycle it starts.

locustfile calls this from test_start, which fires on the master before any user spawns.
These tests are fully mocked — no network, no AWS.
"""
import time
from unittest.mock import patch

import pytest

import tdi_ai_testing.locust.auth as auth


@pytest.fixture(autouse=True)
def cookie_auth(monkeypatch, tmp_path):
    """Put the module in the state that reproduced the bug: cookie auth, dev secret."""
    monkeypatch.setattr(auth, "_AUTH_CACHE_FILE", str(tmp_path / "auth_cache.json"))
    monkeypatch.setattr(auth, "auth_config", {
        "method": "cookie",
        "secret_name": "Some_DEV_Credentials",
        "cookie_name": "session",
        "login_flow": "authjs",
    })
    yield


class TestPublishesForActiveSecret:
    def test_publishes_before_spawn(self):
        with patch.object(auth, "ensure_fresh_session_cookie") as publish:
            assert auth.ensure_cookie_published() is True
        publish.assert_called_once()

    def test_forwards_check_url_so_a_stale_cookie_is_replaced(self):
        """Without check_url, a cached-but-rejected cookie (401/403) would be treated as
        fresh and the run would start against a dead session."""
        with patch.object(auth, "ensure_fresh_session_cookie") as publish:
            auth.ensure_cookie_published(check_url="https://app.invalid/api/v1/chat")
        assert publish.call_args.kwargs["check_url"] == "https://app.invalid/api/v1/chat"

    def test_check_url_is_optional(self):
        with patch.object(auth, "ensure_fresh_session_cookie") as publish:
            auth.ensure_cookie_published()
        assert publish.call_args.kwargs["check_url"] is None


class TestSkippedWhenNotApplicable:
    @pytest.mark.parametrize("method", ["none", "", None])
    def test_no_op_for_non_cookie_auth(self, method):
        """Agents without cookie auth have no secret to publish to — attempting a login
        would fail on every run of every no-auth agent."""
        auth.auth_config["method"] = method
        with patch.object(auth, "ensure_fresh_session_cookie") as publish:
            assert auth.ensure_cookie_published() is True
        publish.assert_not_called()


class TestNeverBlocksTheRun:
    @pytest.mark.parametrize("error", [
        RuntimeError("SESSION_COOKIE not found in secret 'X'"),
        ValueError("auth.secret_name must be set for cookie authentication"),
        Exception("transient Secrets Manager error"),
    ])
    def test_publish_failure_is_reported_not_raised(self, error):
        """A failure here must degrade to the per-user auth path — visible as failed
        requests — rather than stopping the run from starting at all. Otherwise one
        transient AWS error turns into "the start button does nothing"."""
        with patch.object(auth, "ensure_fresh_session_cookie", side_effect=error):
            assert auth.ensure_cookie_published() is False  # must not raise

    def test_failure_is_logged_with_the_secret_name(self, caplog):
        """The secret name is the one detail needed to tell a misconfigured profile from
        a genuine AWS problem, so it must reach the log."""
        with patch.object(auth, "ensure_fresh_session_cookie", side_effect=RuntimeError("x")):
            with caplog.at_level("ERROR"):
                auth.ensure_cookie_published()
        assert "Some_DEV_Credentials" in caplog.text


class TestCheapOnTheHappyPath:
    def test_no_login_when_the_cached_cookie_is_still_fresh(self):
        """This runs on every test start, so it must not re-login each time. The master
        freshness window is what makes repeated calls free."""
        auth._master_cache = {"expires_at": time.time() + 3600}
        try:
            with patch.object(auth, "login") as login:
                with patch.object(auth, "_ensure_secrets_loaded"):
                    assert auth.ensure_cookie_published() is True
            login.assert_not_called()
        finally:
            auth._master_cache = {}
