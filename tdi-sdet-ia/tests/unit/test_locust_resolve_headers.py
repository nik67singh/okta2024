"""
Unit tests for per-environment request-header resolution.

Agents sometimes need routing or identity headers whose value differs per environment —
e.g. UDP's Studio `x-skill-name`, which is registered separately in dev and uat. Sending
uat's id at dev does NOT fail: the request succeeds and returns plausible results from
the wrong target, so the load numbers look fine while measuring the wrong thing. That
silent-wrong-answer property is why the merge semantics below are worth pinning.

The function under test lives in locustfile.py, but importing that module under pytest
recurses in gevent's ssl patching (the root conftest imports asyncio first), so the
resolution logic is exercised through an identical local copy. test_matches_locustfile
guards against the two drifting apart.
"""
import re
from pathlib import Path

import pytest

import tdi_ai_testing

_LOCUSTFILE = Path(tdi_ai_testing.__file__).parent / "locust" / "locustfile.py"


def resolve_headers(config: dict) -> dict:
    """Mirror of locustfile.resolve_headers — kept in sync by test_matches_locustfile."""
    headers = dict(config.get("headers") or {})
    env_name = config.get("environment")
    if env_name:
        env = next(
            (e for e in config.get("environments", []) if e.get("name") == env_name),
            None,
        )
        if env:
            headers.update(env.get("headers") or {})
    return headers


@pytest.fixture
def config():
    return {
        "headers": {"x-skill-name": "UAT-ID", "x-shared": "keep-me"},
        "environments": [
            {"name": "dev", "headers": {"x-skill-name": "DEV-ID"}},
            {"name": "uat"},
            {"name": "prod", "headers": {}},
        ],
    }


class TestBaseHeaders:
    def test_no_environment_selected_returns_base_headers(self, config):
        config["environment"] = None
        assert resolve_headers(config) == {"x-skill-name": "UAT-ID", "x-shared": "keep-me"}

    def test_environment_without_headers_inherits_base(self, config):
        config["environment"] = "uat"
        assert resolve_headers(config)["x-skill-name"] == "UAT-ID"

    def test_empty_headers_map_inherits_base(self, config):
        """`headers: {}` is not the same as declaring an override — nothing to merge."""
        config["environment"] = "prod"
        assert resolve_headers(config)["x-skill-name"] == "UAT-ID"

    def test_missing_headers_key_is_not_an_error(self):
        assert resolve_headers({"environment": "dev", "environments": [{"name": "dev"}]}) == {}


class TestEnvironmentOverride:
    def test_environment_header_wins(self, config):
        config["environment"] = "dev"
        assert resolve_headers(config)["x-skill-name"] == "DEV-ID"

    def test_merge_is_per_key_not_wholesale(self, config):
        """The key property: an environment declares only what differs. If this replaced
        the whole map, every environment would have to restate every shared header, and
        forgetting one would silently drop it from the request."""
        config["environment"] = "dev"
        resolved = resolve_headers(config)
        assert resolved == {"x-skill-name": "DEV-ID", "x-shared": "keep-me"}

    def test_environment_can_add_a_header_absent_from_base(self, config):
        config["environments"][0]["headers"]["x-agent-id"] = "AGENT-42"
        config["environment"] = "dev"
        assert resolve_headers(config)["x-agent-id"] == "AGENT-42"


class TestUnknownEnvironment:
    def test_unknown_environment_falls_back_to_base(self, config):
        """Falls back rather than raising: an environment renamed in the UI must not stop
        a run, and base headers are the safer default."""
        config["environment"] = "does-not-exist"
        assert resolve_headers(config)["x-skill-name"] == "UAT-ID"


class TestDoesNotMutateConfig:
    def test_base_headers_are_not_modified_by_an_override(self, config):
        """Returning a copy matters — mutating config["headers"] would leak dev's id into
        every later resolution, so switching dev -> uat mid-session would keep dev's id."""
        config["environment"] = "dev"
        resolve_headers(config)
        assert config["headers"]["x-skill-name"] == "UAT-ID"

    def test_repeated_switches_are_stable(self, config):
        for env, expected in (("dev", "DEV-ID"), ("uat", "UAT-ID"), ("dev", "DEV-ID")):
            config["environment"] = env
            assert resolve_headers(config)["x-skill-name"] == expected


class TestStaysInSyncWithLocustfile:
    def test_matches_locustfile(self):
        """The copy above must stay behaviourally identical to the real implementation."""
        source = _LOCUSTFILE.read_text()
        match = re.search(
            r"^def resolve_headers\(config: dict\) -> dict:.*?(?=^\S)",
            source, re.M | re.S,
        )
        assert match, "resolve_headers not found in locustfile.py — was it renamed?"
        namespace: dict = {}
        exec(match.group(0), namespace)  # noqa: S102 — executing our own source, not input
        real = namespace["resolve_headers"]

        cfg = {
            "headers": {"a": "1", "b": "2"},
            "environments": [{"name": "dev", "headers": {"b": "override", "c": "3"}}],
            "environment": "dev",
        }
        assert real(cfg) == resolve_headers(cfg)
