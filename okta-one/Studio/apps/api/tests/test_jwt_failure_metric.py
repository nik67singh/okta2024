"""JWT rejections are counted as JWTValidationFailure; routine expiry is not."""

from unittest.mock import MagicMock, patch

import jwt
import pytest

import auth


def _client_raising(exc: Exception) -> MagicMock:
    client = MagicMock()
    client.get_signing_key_from_jwt.side_effect = exc
    return client


def _emitted_reasons(emit: MagicMock) -> list[str]:
    return [c.kwargs["dimensions"]["reason"] for c in emit.call_args_list]


@pytest.fixture
def configured():
    with patch.object(auth, "OKTA_AUDIENCE", "api://test"), patch("auth.emit_metric") as emit:
        yield emit


@pytest.mark.parametrize(
    "exc, reason",
    [
        (jwt.InvalidAudienceError("aud"), "audience_mismatch"),
        (jwt.InvalidIssuerError("iss"), "issuer_mismatch"),
        (jwt.DecodeError("garbled"), "decode_failed"),
        (jwt.PyJWKClientConnectionError("down"), "jwks_unreachable"),
        (RuntimeError("boom"), "verification_error"),
    ],
)
def test_claims_extraction_counts_each_failure_reason(configured, exc, reason):
    with patch.object(auth, "_get_jwks_client", return_value=_client_raising(exc)):
        assert auth.extract_claims_from_jwt("Bearer t") is None

    assert _emitted_reasons(configured) == [reason]
    dims = configured.call_args.kwargs["dimensions"]
    assert dims == {"reason": reason, "token_type": "id_token"}
    assert configured.call_args.args[:2] == ("JWTValidationFailure", 1)


def test_email_extraction_counts_a_failure_too(configured):
    with patch.object(
        auth, "_get_jwks_client", return_value=_client_raising(jwt.InvalidIssuerError("iss"))
    ):
        assert auth.extract_user_email_from_jwt("Bearer t") is None

    assert _emitted_reasons(configured) == ["issuer_mismatch"]


def test_an_expired_token_is_not_counted(configured):
    with patch.object(
        auth, "_get_jwks_client", return_value=_client_raising(jwt.ExpiredSignatureError("exp"))
    ):
        assert auth.extract_claims_from_jwt("Bearer t") is None

    configured.assert_not_called()


def test_no_token_is_not_counted(configured):
    assert auth.extract_claims_from_jwt(None) is None
    configured.assert_not_called()


def test_rag_proxy_uses_configured_issuer_and_audience():
    import rag_proxy

    with patch.object(rag_proxy, "OKTA_ISSUER", "https://example.okta.com"), patch.object(
        rag_proxy, "OKTA_AUDIENCE", "studio-client"
    ):
        assert rag_proxy._trusted_issuer_pairs() == [
            ("https://example.okta.com", "studio-client")
        ]
