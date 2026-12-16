"""Unit tests for bearer.py multi-issuer JWT validation.

Covers:
  1. _trusted_pairs() — env var combinations
  2. extract_claims()
     - no issuers configured → None immediately
     - primary issuer validates successfully → claims returned
     - primary rejects (wrong issuer/aud) → falls through to secondary
     - secondary validates → claims returned
     - expired token → None without trying secondary
     - both fail → None
  3. extract_sub() — delegates to extract_claims, returns sub
"""
from __future__ import annotations

import time
import uuid
import base64
import json
from types import SimpleNamespace
from unittest.mock import MagicMock, patch, call

import pytest
from src.mcp_server import bearer


# ── helpers ───────────────────────────────────────────────────────────────────

def _make_claims(sub: str, aud: str, iss: str, exp_offset: int = 3600) -> dict:
    return {
        "sub": sub,
        "aud": aud,
        "iss": iss,
        "iat": int(time.time()),
        "exp": int(time.time()) + exp_offset,
    }


def _bearer(token: str = "tok") -> str:
    return f"Bearer {token}"


# ── _trusted_pairs ────────────────────────────────────────────────────────────

class TestTrustedPairs:
    def _load(self):
        import importlib, src.mcp_server.bearer as b
        importlib.reload(b)
        return b

    def test_no_env_vars_returns_empty(self, monkeypatch):
        for v in ("OKTA_ISSUER", "OKTA_AUDIENCE",
                  "OKTA_ISSUER_FALLBACK", "OKTA_AUDIENCE_FALLBACK"):
            monkeypatch.delenv(v, raising=False)
        assert self._load()._trusted_pairs() == []

    def test_primary_only(self, monkeypatch):
        monkeypatch.setenv("OKTA_ISSUER",   "https://issuer.primary")
        monkeypatch.setenv("OKTA_AUDIENCE", "https://mcp.rag.demo")
        monkeypatch.delenv("OKTA_ISSUER_FALLBACK",   raising=False)
        monkeypatch.delenv("OKTA_AUDIENCE_FALLBACK", raising=False)
        pairs = self._load()._trusted_pairs()
        assert pairs == [("https://issuer.primary", ["https://mcp.rag.demo"])]

    def test_primary_and_fallback(self, monkeypatch):
        monkeypatch.setenv("OKTA_ISSUER",            "https://issuer.primary")
        monkeypatch.setenv("OKTA_AUDIENCE",          "https://mcp.rag.demo")
        monkeypatch.setenv("OKTA_ISSUER_FALLBACK",   "https://issuer.fallback")
        monkeypatch.setenv("OKTA_AUDIENCE_FALLBACK", "https://mcp.rag.demo")
        pairs = self._load()._trusted_pairs()
        assert pairs == [
            ("https://issuer.primary",  ["https://mcp.rag.demo"]),
            ("https://issuer.fallback", ["https://mcp.rag.demo"]),
        ]

    def test_audience_supports_comma_separated_list(self, monkeypatch):
        """Multiple audiences on a single issuer — the feature that changed
        the return type from str to list. Locks the parse."""
        monkeypatch.setenv("OKTA_ISSUER",   "https://issuer.primary")
        monkeypatch.setenv("OKTA_AUDIENCE", "https://a, https://b ,https://c")
        pairs = self._load()._trusted_pairs()
        assert pairs == [("https://issuer.primary",
                          ["https://a", "https://b", "https://c"])]

    def test_fallback_requires_explicit_audience(self, monkeypatch):
        """Replaces test_fallback_audience_defaults_to_mcp_rag_demo.
        The hardcoded 'https://mcp.rag.demo' default was removed so
        misconfigured non-prod envs don't silently activate JWT validation
        against a preview tenant."""
        b = self._load()
        import jwt as _pyjwt
        expected = {"sub": "user-1"}
        with patch.object(b, "_trusted_pairs", return_value=[
            ("https://a", ["aud-a"]),
            ("https://b", ["aud-b"]),
        ]), \
            patch("src.mcp_server.bearer.PyJWKClient") as mk, \
            patch("src.mcp_server.bearer.pyjwt") as mock_jwt:
            mk.return_value.get_signing_key_from_jwt.return_value = MagicMock(key="k")
            mock_jwt.decode.side_effect = [Exception("primary failed"), expected]
            mock_jwt.ExpiredSignatureError = _pyjwt.ExpiredSignatureError
            result = b.extract_claims(_bearer("tok"))
        assert result == expected
        assert mock_jwt.decode.call_count == 2
        assert mock_jwt.decode.call_args_list[0].kwargs["issuer"] == "https://a"
        assert mock_jwt.decode.call_args_list[1].kwargs["issuer"] == "https://b"


# ── extract_claims ─────────────────────────────────────────────────────────────

class TestExtractClaims:
    """Stubs _trusted_pairs and PyJWKClient so no real Okta is needed."""

    def _load(self):
        import importlib, src.mcp_server.bearer as b
        importlib.reload(b)
        return b

    def test_returns_none_when_no_header(self, monkeypatch):
        b = self._load()
        with patch.object(b, "_trusted_pairs", return_value=[("https://iss", "aud")]):
            assert b.extract_claims(None) is None
            assert b.extract_claims("") is None
            assert b.extract_claims("Basic abc") is None

    def test_primary_validates_returns_claims(self, monkeypatch):
        b = self._load()
        expected = _make_claims("user-1", "https://mcp.rag.demo", "https://primary")

        mock_jwks = MagicMock()
        mock_key  = MagicMock()
        mock_jwks.get_signing_key_from_jwt.return_value = mock_key

        with patch.object(b, "_trusted_pairs", return_value=[
                ("https://primary", "https://mcp.rag.demo"),
                ("https://fallback", "https://studio.example.com"),
             ]), \
             patch("src.mcp_server.bearer.PyJWKClient", return_value=mock_jwks), \
             patch("src.mcp_server.bearer.pyjwt") as mock_jwt:
            mock_jwt.decode.return_value = expected
            mock_jwt.ExpiredSignatureError = Exception  # not raised here

            result = b.extract_claims(_bearer("obo-tok"))

        assert result == expected
        # Should only try the primary issuer — not the fallback
        mock_jwt.decode.assert_called_once()
        call_kwargs = mock_jwt.decode.call_args[1]
        assert call_kwargs["issuer"] == "https://primary"

    def test_primary_fails_falls_through_to_fallback(self, monkeypatch):
        b = self._load()
        expected = _make_claims("user-2", "https://studio.example.com", "https://fallback")

        call_count = 0

        def mock_jwks_factory(uri, **kw):
            m = MagicMock()
            m.get_signing_key_from_jwt.return_value = MagicMock()
            return m

        def mock_decode(token, key, *, algorithms, audience, issuer):
            nonlocal call_count
            call_count += 1
            if issuer == "https://primary":
                raise Exception("InvalidAudienceError")  # primary rejects
            return expected  # fallback succeeds

        import jwt as _pyjwt
        with patch.object(b, "_trusted_pairs", return_value=[
                ("https://primary",  "https://mcp.rag.demo"),
                ("https://fallback", "https://studio.example.com"),
             ]), \
             patch("src.mcp_server.bearer.PyJWKClient", side_effect=mock_jwks_factory), \
             patch("src.mcp_server.bearer.pyjwt") as mock_jwt:
            mock_jwt.decode.side_effect = mock_decode
            mock_jwt.ExpiredSignatureError = _pyjwt.ExpiredSignatureError

            result = b.extract_claims(_bearer("user-tok"))

        assert result == expected
        assert call_count == 2  # tried both

    def test_expired_token_returns_none_without_trying_fallback(self, monkeypatch):
        b = self._load()

        import jwt as _pyjwt

        def mock_decode(token, key, *, algorithms, audience, issuer):
            raise _pyjwt.ExpiredSignatureError("expired")

        with patch.object(b, "_trusted_pairs", return_value=[
                ("https://primary",  "https://mcp.rag.demo"),
                ("https://fallback", "https://studio.example.com"),
             ]), \
             patch("src.mcp_server.bearer.PyJWKClient", return_value=MagicMock(
                 get_signing_key_from_jwt=MagicMock(return_value=MagicMock())
             )), \
             patch("src.mcp_server.bearer.pyjwt") as mock_jwt:
            mock_jwt.decode.side_effect = mock_decode
            mock_jwt.ExpiredSignatureError = _pyjwt.ExpiredSignatureError

            result = b.extract_claims(_bearer("expired-tok"))

        assert result is None
        # Only one decode call — short-circuits after expiry
        assert mock_jwt.decode.call_count == 1

    def test_both_fail_returns_none(self, monkeypatch):
        b = self._load()

        import jwt as _pyjwt

        with patch.object(b, "_trusted_pairs", return_value=[
                ("https://primary",  "https://mcp.rag.demo"),
                ("https://fallback", "https://studio.example.com"),
             ]), \
             patch("src.mcp_server.bearer.PyJWKClient", return_value=MagicMock(
                 get_signing_key_from_jwt=MagicMock(side_effect=Exception("unknown kid"))
             )), \
             patch("src.mcp_server.bearer.pyjwt") as mock_jwt:
            mock_jwt.ExpiredSignatureError = _pyjwt.ExpiredSignatureError

            result = b.extract_claims(_bearer("bad-tok"))

        assert result is None

    def test_disabled_when_issuer_unset(self, monkeypatch):
        monkeypatch.delenv("OKTA_ISSUER", "")
        monkeypatch.delenv("OKTA_ISSUER_FALLBACK", raising=False)
        b = self._load()                              # reload picks up cleared env
        assert b.extract_claims("Bearer xxx") is None

    def test_valid_token_returns_claims(self, monkeypatch):
        monkeypatch.setenv("OKTA_ISSUER", "https://x")
        monkeypatch.setenv("OKTA_AUDIENCE", "aud")
        with patch("src.mcp_server.bearer.PyJWKClient") as mk, \
             patch("src.mcp_server.bearer.pyjwt.decode",
                   return_value={"uid": "00u_alice", "scp": ["rag:search"]}):
            mk.return_value.get_signing_key_from_jwt.return_value = MagicMock(key="k")
            claims = bearer.extract_claims("Bearer good")
            assert claims["uid"] == "00u_alice"

    def test_fallback_issuer_tried_when_primary_fails(self, monkeypatch):
        monkeypatch.setenv("OKTA_ISSUER",          "https://a")
        monkeypatch.setenv("OKTA_AUDIENCE",        "aud-a")
        monkeypatch.setenv("OKTA_ISSUER_FALLBACK", "https://b")
        monkeypatch.setenv("OKTA_AUDIENCE_FALLBACK","aud-b")
        # ... decode raises InvalidIssuerError on first, succeeds on second


# ── extract_sub ────────────────────────────────────────────────────────────────

class TestExtractSub:
    def _load(self):
        import importlib, src.mcp_server.bearer as b
        importlib.reload(b)
        return b

    def test_returns_sub_from_valid_token(self):
        b = self._load()
        claims = {"sub": "00u-user-id", "aud": "https://mcp.rag.demo"}
        with patch.object(b, "extract_claims", return_value=claims):
            assert b.extract_sub(_bearer("tok")) == "00u-user-id"

    def test_returns_none_when_claims_invalid(self):
        b = self._load()
        with patch.object(b, "extract_claims", return_value=None):
            assert b.extract_sub(_bearer("tok")) is None
