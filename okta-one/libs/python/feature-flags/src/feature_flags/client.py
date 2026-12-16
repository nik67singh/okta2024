"""Provider-agnostic feature-flag client backed by the AWS AppConfig Agent.

The AppConfig Agent sidecar polls AWS AppConfig and
serves the currently-deployed flags locally at ``localhost:2772``. This client
reads that endpoint with **safe defaults** — it never raises into the caller;
on any failure (agent unreachable, timeout, non-200, missing key, malformed
payload) it returns the caller-supplied default.

Provider-agnostic by design: call sites use ``flags().is_enabled(...)`` /
``flags().get_value(...)``. Swapping the backend later (LaunchDarkly, Unleash)
means writing a new ``FlagProvider`` — call sites do not change.

Optional ``context`` enables **target audience** evaluation against attributes
on the flag JSON (groups, emails, rollout %). AppConfig only delivers the blob;
this client (and your identity → context mapping) decide who sees the feature.

Config (env vars — injected into the app container by the platform charts when
``appconfig.enabled``; see the ai-agent/next-app charts' ``appconfig-agent.appEnv``):

    APPCONFIG_APPLICATION     AppConfig Application name
    APPCONFIG_ENVIRONMENT     dev | uat | prod
    APPCONFIG_CONFIGURATION   feature-flag Configuration Profile
    APPCONFIG_AGENT_URL       agent base URL (default http://localhost:2772)
"""
from __future__ import annotations

import hashlib
import json
import logging
import os
import threading
import time
import urllib.request
from typing import Any, Mapping, Protocol

log = logging.getLogger("feature_flags")

_DEFAULT_AGENT_URL = "http://localhost:2772"

# Audience context keys call sites typically pass from the auth layer.
# Flag JSON attributes this client evaluates (product-owned schema):
#   allowed_okta_groups | allowed_groups  — list[str]
#   allowed_emails                        — list[str]
#   rollout_percent                       — int 0–100 (stable hash of user id)
FlagContext = Mapping[str, Any]


class FlagProvider(Protocol):
    """Anything that can return a single flag's raw record (or None)."""

    def get_flag(self, key: str) -> dict | None: ...


def _as_str_list(value: Any) -> list[str]:
    """Normalize flag/context list attrs.

    Accepts a JSON string array (AppConfig Feature Flags string-array type) or
    a comma-separated string for convenience.
    """
    if isinstance(value, str):
        return [p.strip() for p in value.split(",") if p.strip()]
    if isinstance(value, (list, tuple, set)):
        return [str(v) for v in value if v is not None and str(v) != ""]
    return []


def _has_audience_rules(flag: dict) -> bool:
    groups = _as_str_list(flag.get("allowed_okta_groups") or flag.get("allowed_groups"))
    emails = _as_str_list(flag.get("allowed_emails"))
    percent = flag.get("rollout_percent")
    return bool(groups) or bool(emails) or percent is not None


def _matches_audience(flag_key: str, flag: dict, context: FlagContext | None) -> bool:
    """Return True if the request audience matches the flag's targeting rules.

    No targeting attributes on the flag → enabled for everyone (global on).
    Targeting present → match if email, group, or rollout % hits; empty
    context fails closed for targeted flags.
    """
    if not _has_audience_rules(flag):
        return True

    ctx = dict(context or {})
    # Same normalization as flag attrs (list or CSV). Do not iterate a bare
    # string as characters — _as_str_list handles that.
    user_groups = set(_as_str_list(ctx.get("groups") or ctx.get("okta_groups")))
    user_email = str(ctx.get("email") or "").strip().lower()
    user_id = str(
        ctx.get("user_id") or ctx.get("sub") or user_email or ""
    ).strip()

    allowed_groups = set(
        _as_str_list(flag.get("allowed_okta_groups") or flag.get("allowed_groups"))
    )
    allowed_emails = {e.lower() for e in _as_str_list(flag.get("allowed_emails"))}

    if allowed_emails and user_email and user_email in allowed_emails:
        return True
    if allowed_groups and user_groups and (user_groups & allowed_groups):
        return True

    percent = flag.get("rollout_percent")
    if percent is not None and user_id:
        try:
            p = int(percent)
        except (TypeError, ValueError):
            return False
        if p >= 100:
            return True
        if p <= 0:
            return False
        digest = hashlib.sha256(f"{flag_key}:{user_id}".encode()).hexdigest()
        bucket = int(digest[:8], 16) % 100
        return bucket < p

    return False


class AppConfigAgentProvider:
    """Reads the local AWS AppConfig Agent HTTP endpoint.

    For a FeatureFlags configuration profile the agent returns a JSON object
    keyed by flag name::

        {"my_flag": {"enabled": true, "<attr>": ...}, "other": {"enabled": false}}
    """

    def __init__(
        self,
        *,
        application: str | None = None,
        environment: str | None = None,
        configuration: str | None = None,
        agent_url: str | None = None,
        timeout: float = 0.3,     # keep tiny — never block the request path
        cache_ttl: float = 5.0,   # the agent is the real cache; this trims round-trips
    ) -> None:
        # os.getenv (not os.environ[...]) so construction never raises when the
        # APPCONFIG_* vars aren't injected yet (i.e. before appconfig.enabled).
        # An empty name yields a bad agent URL → the fetch fails → the facade's
        # try/except returns the caller default. Upholds the never-raises contract.
        self.application = application or os.getenv("APPCONFIG_APPLICATION", "")
        self.environment = environment or os.getenv("APPCONFIG_ENVIRONMENT", "")
        self.configuration = configuration or os.getenv("APPCONFIG_CONFIGURATION", "")
        self.agent_url = (
            agent_url or os.getenv("APPCONFIG_AGENT_URL", _DEFAULT_AGENT_URL)
        ).rstrip("/")
        self.timeout = timeout
        self.cache_ttl = cache_ttl
        self._cache: dict | None = None
        self._cache_at = 0.0
        self._lock = threading.Lock()

    def _url(self) -> str:
        return (
            f"{self.agent_url}/applications/{self.application}"
            f"/environments/{self.environment}/configurations/{self.configuration}"
        )

    def _fetch(self) -> dict:
        with self._lock:
            if self._cache is not None and (time.monotonic() - self._cache_at) < self.cache_ttl:
                return self._cache
        req = urllib.request.Request(self._url(), headers={"Accept": "application/json"})
        with urllib.request.urlopen(req, timeout=self.timeout) as resp:  # noqa: S310 (localhost)
            data = json.loads(resp.read().decode("utf-8"))
        with self._lock:
            self._cache = data
            self._cache_at = time.monotonic()
        return data

    def get_flag(self, key: str) -> dict | None:
        return self._fetch().get(key)


class FeatureFlags:
    """Provider-agnostic facade. Never raises into the caller — returns the
    supplied default on any failure (agent down, timeout, missing key)."""

    def __init__(self, provider: FlagProvider) -> None:
        self._provider = provider

    def is_enabled(
        self,
        key: str,
        default: bool = False,
        context: FlagContext | None = None,
    ) -> bool:
        """Return whether ``key`` is enabled for the optional audience ``context``.

        ``default`` is the fail-open / fail-closed choice when the flag is
        unavailable. When the flag JSON has audience rules
        (``allowed_okta_groups`` / ``allowed_emails`` / ``rollout_percent``),
        pass request identity in ``context`` (e.g. ``groups``, ``email``,
        ``user_id`` / ``sub``). No audience rules → global on/off only.
        """
        if context is None:
            context = {}
        try:
            flag = self._provider.get_flag(key)
            if flag is None:
                return default
            if not bool(flag.get("enabled", default)):
                return False
            return _matches_audience(key, flag, context)
        except Exception as exc:  # noqa: BLE001 — fail-safe by design
            log.warning("flag %r unavailable; using default=%s (%s)", key, default, exc)
            return default

    def get_value(
        self,
        key: str,
        attribute: str,
        default: Any = None,
        context: FlagContext | None = None,
    ) -> Any:
        """Return ``attribute`` from a flag enabled for ``context``, else ``default``.

        Same audience gate as :meth:`is_enabled`. A disabled, missing, or
        non-matching audience yields ``default``.
        """
        if context is None:
            context = {}
        try:
            flag = self._provider.get_flag(key)
            if not flag or not flag.get("enabled", False):
                return default
            if not _matches_audience(key, flag, context):
                return default
            return flag.get(attribute, default)
        except Exception as exc:  # noqa: BLE001
            log.warning(
                "flag %r attr %r unavailable; using default=%r (%s)",
                key, attribute, default, exc,
            )
            return default


_flags: FeatureFlags | None = None
_flags_lock = threading.Lock()


def flags() -> FeatureFlags:
    """Process-wide singleton (lazy, thread-safe)."""
    global _flags
    if _flags is None:
        with _flags_lock:
            if _flags is None:
                _flags = FeatureFlags(AppConfigAgentProvider())
    return _flags
