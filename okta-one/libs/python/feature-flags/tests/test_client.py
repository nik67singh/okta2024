"""Tests for the shared feature-flags client.

Focus is the two behaviors that make the library safe to adopt early:
1. It **never raises** into the caller — construction with no env vars, an
   unreachable/failing agent, or a malformed payload all fall back to the
   caller-supplied default.
2. Defaulting semantics — disabled/missing flags yield the default; enabled
   flags yield their value; the provider's TTL cache trims round-trips.

No network: the facade tests use a fake provider, and the provider/cache tests
monkeypatch ``urllib.request.urlopen``.
"""

from __future__ import annotations

import json
from typing import Any

import pytest

from feature_flags import AppConfigAgentProvider, FeatureFlags, flags
from feature_flags.client import FlagProvider


class _FakeProvider:
    """A FlagProvider whose get_flag returns a canned record or raises."""

    def __init__(self, record: dict | None = None, *, raises: Exception | None = None) -> None:
        self._record = record
        self._raises = raises
        self.calls = 0

    def get_flag(self, key: str) -> dict | None:
        self.calls += 1
        if self._raises is not None:
            raise self._raises
        return self._record


class TestNeverRaises:
    """The library must never propagate an exception to the caller."""

    def test_construction_without_env_does_not_raise(self, monkeypatch: pytest.MonkeyPatch) -> None:
        # The whole point of the safe-adoption contract: importing + calling
        # flags() before appconfig.enabled injects APPCONFIG_* must not blow up.
        for var in ("APPCONFIG_APPLICATION", "APPCONFIG_ENVIRONMENT", "APPCONFIG_CONFIGURATION"):
            monkeypatch.delenv(var, raising=False)
        provider = AppConfigAgentProvider()  # no KeyError
        assert provider.application == ""
        assert provider.environment == ""
        assert provider.configuration == ""

    def test_unconfigured_is_enabled_returns_default(self, monkeypatch: pytest.MonkeyPatch) -> None:
        for var in ("APPCONFIG_APPLICATION", "APPCONFIG_ENVIRONMENT", "APPCONFIG_CONFIGURATION"):
            monkeypatch.delenv(var, raising=False)

        def _boom(*_args: Any, **_kwargs: Any) -> None:
            raise OSError("agent unreachable")

        monkeypatch.setattr("urllib.request.urlopen", _boom)
        ff = FeatureFlags(AppConfigAgentProvider())
        assert ff.is_enabled("anything", default=False) is False
        assert ff.is_enabled("anything", default=True) is True

    def test_provider_exception_falls_back_to_default(self) -> None:
        ff = FeatureFlags(_FakeProvider(raises=RuntimeError("boom")))
        assert ff.is_enabled("x", default=True) is True
        assert ff.get_value("x", "attr", default="fallback") == "fallback"


class TestIsEnabled:
    def test_enabled_flag(self) -> None:
        ff = FeatureFlags(_FakeProvider({"enabled": True}))
        assert ff.is_enabled("x") is True

    def test_disabled_flag(self) -> None:
        ff = FeatureFlags(_FakeProvider({"enabled": False}))
        assert ff.is_enabled("x", default=True) is False

    def test_missing_flag_returns_default(self) -> None:
        ff = FeatureFlags(_FakeProvider(None))
        assert ff.is_enabled("x", default=False) is False
        assert ff.is_enabled("x", default=True) is True

    def test_flag_without_enabled_key_uses_default(self) -> None:
        # Record present but no "enabled" attribute → falls back to default.
        ff = FeatureFlags(_FakeProvider({"some_attr": 1}))
        assert ff.is_enabled("x", default=True) is True
        assert ff.is_enabled("x", default=False) is False


class TestGetValue:
    def test_returns_attribute_from_enabled_flag(self) -> None:
        ff = FeatureFlags(_FakeProvider({"enabled": True, "timeout_seconds": 30}))
        assert ff.get_value("x", "timeout_seconds", default=5) == 30

    def test_disabled_flag_yields_default(self) -> None:
        ff = FeatureFlags(_FakeProvider({"enabled": False, "timeout_seconds": 30}))
        assert ff.get_value("x", "timeout_seconds", default=5) == 5

    def test_missing_attribute_yields_default(self) -> None:
        ff = FeatureFlags(_FakeProvider({"enabled": True}))
        assert ff.get_value("x", "timeout_seconds", default=5) == 5

    def test_missing_flag_yields_default(self) -> None:
        ff = FeatureFlags(_FakeProvider(None))
        assert ff.get_value("x", "attr", default="d") == "d"


class TestProviderFetchAndCache:
    """AppConfigAgentProvider parsing + TTL cache, with urlopen monkeypatched."""

    @staticmethod
    def _fake_urlopen_factory(payload: dict, counter: list[int]) -> Any:
        class _Resp:
            def __enter__(self) -> _Resp:
                return self

            def __exit__(self, *_exc: Any) -> None:
                return None

            def read(self) -> bytes:
                return json.dumps(payload).encode("utf-8")

        def _urlopen(*_args: Any, **_kwargs: Any) -> _Resp:
            counter[0] += 1
            return _Resp()

        return _urlopen

    def test_get_flag_parses_payload(self, monkeypatch: pytest.MonkeyPatch) -> None:
        calls = [0]
        payload = {"my_flag": {"enabled": True, "n": 7}, "off": {"enabled": False}}
        monkeypatch.setattr(
            "urllib.request.urlopen", self._fake_urlopen_factory(payload, calls)
        )
        p = AppConfigAgentProvider(application="app", environment="dev", configuration="cfg")
        assert p.get_flag("my_flag") == {"enabled": True, "n": 7}
        assert p.get_flag("missing") is None

    def test_cache_within_ttl_hits_agent_once(self, monkeypatch: pytest.MonkeyPatch) -> None:
        calls = [0]
        monkeypatch.setattr(
            "urllib.request.urlopen",
            self._fake_urlopen_factory({"f": {"enabled": True}}, calls),
        )
        # Freeze time so the TTL window never elapses across the two reads.
        monkeypatch.setattr("feature_flags.client.time.monotonic", lambda: 100.0)
        p = AppConfigAgentProvider(
            application="app", environment="dev", configuration="cfg", cache_ttl=5.0
        )
        p.get_flag("f")
        p.get_flag("f")
        assert calls[0] == 1  # second read served from cache

    def test_cache_refetches_after_ttl(self, monkeypatch: pytest.MonkeyPatch) -> None:
        calls = [0]
        monkeypatch.setattr(
            "urllib.request.urlopen",
            self._fake_urlopen_factory({"f": {"enabled": True}}, calls),
        )
        clock = [100.0]
        monkeypatch.setattr("feature_flags.client.time.monotonic", lambda: clock[0])
        p = AppConfigAgentProvider(
            application="app", environment="dev", configuration="cfg", cache_ttl=5.0
        )
        p.get_flag("f")
        clock[0] = 200.0  # advance well past the TTL
        p.get_flag("f")
        assert calls[0] == 2

    def test_url_construction(self) -> None:
        p = AppConfigAgentProvider(
            application="okta-one",
            environment="dev",
            configuration="okta-one-flags",
            agent_url="http://localhost:2772/",  # trailing slash trimmed
        )
        assert p._url() == (
            "http://localhost:2772/applications/okta-one"
            "/environments/dev/configurations/okta-one-flags"
        )


class TestAudienceContext:
    """Target audience: admin → beta → all via flag JSON + request context."""

    def test_no_audience_rules_is_global(self) -> None:
        ff = FeatureFlags(_FakeProvider({"enabled": True}))
        assert ff.is_enabled("x", context={}) is True
        assert ff.is_enabled("x") is True

    def test_group_allowlist(self) -> None:
        flag = {"enabled": True, "allowed_okta_groups": ["admins", "beta-users"]}
        ff = FeatureFlags(_FakeProvider(flag))
        assert ff.is_enabled("x", context={"groups": ["admins"]}) is True
        assert ff.is_enabled("x", context={"groups": ["beta-users"]}) is True
        assert ff.is_enabled("x", context={"groups": ["everyone"]}) is False
        # Targeted flag + empty context → fail closed
        assert ff.is_enabled("x", context={}) is False

    def test_email_allowlist(self) -> None:
        flag = {"enabled": True, "allowed_emails": ["alice@okta.com"]}
        ff = FeatureFlags(_FakeProvider(flag))
        assert ff.is_enabled("x", context={"email": "alice@okta.com"}) is True
        assert ff.is_enabled("x", context={"email": "ALICE@okta.com"}) is True
        assert ff.is_enabled("x", context={"email": "bob@okta.com"}) is False

    def test_rollout_percent_stable_for_user(self) -> None:
        flag = {"enabled": True, "rollout_percent": 100}
        ff = FeatureFlags(_FakeProvider(flag))
        assert ff.is_enabled("x", context={"user_id": "u1"}) is True

        flag0 = {"enabled": True, "rollout_percent": 0}
        ff0 = FeatureFlags(_FakeProvider(flag0))
        assert ff0.is_enabled("x", context={"user_id": "u1"}) is False

    def test_get_value_respects_audience(self) -> None:
        flag = {
            "enabled": True,
            "allowed_okta_groups": ["admins"],
            "timeout_seconds": 30,
        }
        ff = FeatureFlags(_FakeProvider(flag))
        assert ff.get_value("x", "timeout_seconds", default=5, context={"groups": ["admins"]}) == 30
        assert ff.get_value("x", "timeout_seconds", default=5, context={"groups": ["other"]}) == 5

    def test_okta_groups_context_alias(self) -> None:
        flag = {"enabled": True, "allowed_okta_groups": ["admins"]}
        ff = FeatureFlags(_FakeProvider(flag))
        assert ff.is_enabled("x", context={"okta_groups": ["admins"]}) is True

    def test_allowed_groups_flag_alias(self) -> None:
        flag = {"enabled": True, "allowed_groups": ["beta-users"]}
        ff = FeatureFlags(_FakeProvider(flag))
        assert ff.is_enabled("x", context={"groups": ["beta-users"]}) is True

    def test_csv_string_groups(self) -> None:
        flag = {"enabled": True, "allowed_okta_groups": "admins,beta-users"}
        ff = FeatureFlags(_FakeProvider(flag))
        assert ff.is_enabled("x", context={"groups": ["beta-users"]}) is True

    def test_disabled_ignores_matching_audience(self) -> None:
        flag = {"enabled": False, "allowed_okta_groups": ["admins"]}
        ff = FeatureFlags(_FakeProvider(flag))
        assert ff.is_enabled("x", default=True, context={"groups": ["admins"]}) is False

    def test_email_or_group_match(self) -> None:
        flag = {
            "enabled": True,
            "allowed_okta_groups": ["admins"],
            "allowed_emails": ["alice@okta.com"],
        }
        ff = FeatureFlags(_FakeProvider(flag))
        assert ff.is_enabled("x", context={"email": "alice@okta.com", "groups": []}) is True
        assert ff.is_enabled("x", context={"email": "bob@okta.com", "groups": ["admins"]}) is True
        assert ff.is_enabled("x", context={"email": "bob@okta.com", "groups": ["other"]}) is False

    def test_string_groups_context_treated_as_csv_not_chars(self) -> None:
        flag = {"enabled": True, "allowed_okta_groups": ["admins"]}
        ff = FeatureFlags(_FakeProvider(flag))
        # Single group as string (or CSV) — not character-iterated
        assert ff.is_enabled("x", context={"groups": "admins"}) is True
        assert ff.is_enabled("x", context={"groups": "admins,beta-users"}) is True
        assert ff.is_enabled("x", context={"groups": "a,d,m,i,n,s"}) is False

    def test_rollout_percent_stable_same_user(self) -> None:
        flag = {"enabled": True, "rollout_percent": 50}
        ff = FeatureFlags(_FakeProvider(flag))
        a = ff.is_enabled("new_search", context={"user_id": "u1"})
        b = ff.is_enabled("new_search", context={"user_id": "u1"})
        assert a is b  # stable

    def test_empty_audience_lists_mean_global(self) -> None:
        # Empty allowlists are ignored → no targeting rules → global on
        flag = {"enabled": True, "allowed_okta_groups": [], "allowed_emails": []}
        ff = FeatureFlags(_FakeProvider(flag))
        assert ff.is_enabled("x", context={}) is True


def test_singleton_is_stable(monkeypatch: pytest.MonkeyPatch) -> None:
    for var in ("APPCONFIG_APPLICATION", "APPCONFIG_ENVIRONMENT", "APPCONFIG_CONFIGURATION"):
        monkeypatch.delenv(var, raising=False)
    assert flags() is flags()
    assert isinstance(flags(), FeatureFlags)


def test_protocol_is_runtime_usable() -> None:
    # A plain object with get_flag satisfies the FlagProvider protocol.
    provider: FlagProvider = _FakeProvider({"enabled": True})
    assert FeatureFlags(provider).is_enabled("x") is True
