"""Unit tests for agent_core.services.prompts.

Covers the module-level helper that governs how the agent addresses
prompts in self-hosted LangSmith:

- ``_is_trusted_langsmith_endpoint`` — gates the
  ``dangerously_pull_public_prompt`` SDK kwarg so the guard against
  deserialising untrusted code is bypassed only for known self-hosted
  hostnames; cloud / unknown / empty endpoints fail closed.

The gating logic is security-relevant — a regression here silently
re-introduces an RCE vector if ``LANGSMITH_ENDPOINT`` is ever
misconfigured to point at the public hub.
"""

# ---------------------------------------------------------------------------
# Minimal environment for imports (logging_config requires these — same
# convention as test_observability.py).
# ---------------------------------------------------------------------------
import os

os.environ.setdefault("SERVICE_NAME", "test-agent")
os.environ.setdefault("ENVIRONMENT", "test")
os.environ.setdefault("AWS_REGION", "us-west-2")

import pytest  # noqa: E402

from agent_core.services import prompts  # noqa: E402


# ---------------------------------------------------------------------------
# _is_trusted_langsmith_endpoint
# ---------------------------------------------------------------------------


class TestIsTrustedLangsmithEndpoint:
    """Tests for ``prompts._is_trusted_langsmith_endpoint``.

    Security boundary: this function gates ``dangerously_pull_public_prompt``
    at the ``pull_prompt`` call sites. A False return here is the safe
    default — the SDK's deserialisation guard stays active. False positives
    (returning True for an untrusted endpoint) silently re-enable an RCE
    vector, so the allowlist must be tight.
    """

    @pytest.mark.parametrize(
        "endpoint",
        [
            # Canonical cluster-local Service DNS — what the platform chart configures
            "http://langsmith-backend.langchain.svc.cluster.local:1984",
            "http://langsmith-backend.langchain.svc.cluster.local:1984/api/v1",
            "http://langsmith-backend.langchain.svc.cluster.local:1984/api/v1/",
            # Different ports / protocols still resolve to the same hostname
            "https://langsmith-backend.langchain.svc.cluster.local",
            # Internal ingress subdomains for the same self-hosted deployment
            "https://langsmith.dev.atko.ai",
            "https://langsmith.uat.atko.ai/api/v1",
            "https://langsmith.atko.ai",
            # Mixed-case hostnames are normalised before matching
            "HTTPS://LANGSMITH-BACKEND.LANGCHAIN.SVC.CLUSTER.LOCAL:1984",
        ],
    )
    def test_trusted_endpoints_return_true(self, endpoint):
        assert prompts._is_trusted_langsmith_endpoint(endpoint) is True

    @pytest.mark.parametrize(
        "endpoint",
        [
            # Empty / unset — most common misconfiguration mode
            "",
            # Cloud LangSmith (the original threat surface for the SDK guard)
            "https://smith.langchain.com",
            "https://api.smith.langchain.com",
            "https://api.smith.langchain.com/api/v1",
            # Lookalike domains — must not pattern-match
            "https://langsmith-backend.attacker.example.com",
            "https://langsmith.evil.com",
            "https://langsmith.atko.ai.attacker.com",
            # Wrong subdomain / wrong service in our own DNS namespace
            "http://other-service.langchain.svc.cluster.local:1984",
            "http://langsmith-frontend.langchain.svc.cluster.local",
            # Unknown internal hostnames — fail closed, even if "looks internal"
            "http://langsmith.internal",
            "http://10.0.0.1:1984",
            # Garbage that doesn't parse as a URL → False (not an exception)
            "not-a-url",
            "://malformed",
        ],
    )
    def test_untrusted_endpoints_return_false(self, endpoint):
        assert prompts._is_trusted_langsmith_endpoint(endpoint) is False

    def test_unparseable_input_does_not_raise(self):
        """Garbage input must fail closed silently — never raise into the
        import chain or call site."""
        for bad in (None, 123, [], {}):  # type: ignore[arg-type]
            # The function signature is ``str`` but defensive code shouldn't
            # crash on type drift either.
            try:
                result = prompts._is_trusted_langsmith_endpoint(bad)  # type: ignore[arg-type]
            except Exception:  # noqa: BLE001 — explicitly asserting no exception
                pytest.fail(f"_is_trusted_langsmith_endpoint raised on {bad!r}")
            assert result is False
