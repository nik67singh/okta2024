"""Unit tests for app.core.crypto — encryption and cookie signing."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json

import pytest
from cryptography.fernet import Fernet
from pydantic import ValidationError

from app.core.config import Settings
from app.core.crypto import (
    _derive_hmac_key,
    decrypt_token,
    encrypt_token,
    sign_session_cookie,
    verify_session_cookie,
)

SESSION_SECRET = "cookie-signing-secret-for-tests-only"
OTHER_SESSION_SECRET = "different-cookie-signing-secret-for-tests"
TOKEN_SECRET = Fernet.generate_key().decode()
OTHER_TOKEN_SECRET = Fernet.generate_key().decode()


# ---------------------------------------------------------------------------
# encrypt_token / decrypt_token
# ---------------------------------------------------------------------------


def test_encrypt_decrypt_roundtrip() -> None:
    """Encrypting then decrypting with the token key gives back the original."""
    plaintext = "eyJhbGciOiJSUzI1NiJ9.test-id-token"
    ciphertext = encrypt_token(plaintext, TOKEN_SECRET)

    assert ciphertext != plaintext  # must actually be encrypted
    assert decrypt_token(ciphertext, TOKEN_SECRET) == plaintext


def test_encrypt_produces_different_ciphertext_each_call() -> None:
    """Fernet uses a random IV — two encryptions of the same value differ."""
    plaintext = "same-plaintext"
    ct1 = encrypt_token(plaintext, TOKEN_SECRET)
    ct2 = encrypt_token(plaintext, TOKEN_SECRET)
    assert ct1 != ct2  # different IVs → different ciphertexts


def test_decrypt_wrong_secret_raises() -> None:
    """Decrypting with a different secret must raise ValueError."""
    ciphertext = encrypt_token("some-token", TOKEN_SECRET)
    with pytest.raises(ValueError, match="Failed to decrypt"):
        decrypt_token(ciphertext, OTHER_TOKEN_SECRET)


def test_decrypt_tampered_ciphertext_raises() -> None:
    """Flipping a byte in the ciphertext must raise ValueError."""
    ciphertext = encrypt_token("some-token", TOKEN_SECRET)
    # Corrupt the last character
    tampered = ciphertext[:-1] + ("A" if ciphertext[-1] != "A" else "B")
    with pytest.raises(ValueError):
        decrypt_token(tampered, TOKEN_SECRET)


# ---------------------------------------------------------------------------
# sign_session_cookie / verify_session_cookie
# ---------------------------------------------------------------------------


def test_sign_verify_roundtrip() -> None:
    """Signing then verifying the same session_id returns the expected payload."""
    session_id = "550e8400-e29b-41d4-a716-446655440000"
    cookie = sign_session_cookie(session_id, SESSION_SECRET)

    claims = verify_session_cookie(cookie, SESSION_SECRET)
    assert claims is not None
    assert claims["sid"] == session_id


def test_verify_tampered_signature_returns_none() -> None:
    """Flipping the last character of the HMAC hex → verify returns None."""
    cookie = sign_session_cookie("session-id-abc", SESSION_SECRET)
    payload, sig = cookie.rsplit(".", 1)
    # Flip last hex digit
    bad_sig = sig[:-1] + ("0" if sig[-1] != "0" else "1")
    tampered = f"{payload}.{bad_sig}"

    assert verify_session_cookie(tampered, SESSION_SECRET) is None


def test_verify_wrong_secret_returns_none() -> None:
    """A cookie signed with one secret must not verify against another."""
    cookie = sign_session_cookie("session-id-xyz", SESSION_SECRET)
    assert verify_session_cookie(cookie, OTHER_SESSION_SECRET) is None


def test_verify_truncated_cookie_returns_none() -> None:
    """A cookie with no dot separator must return None without raising."""
    assert verify_session_cookie("nodothere", SESSION_SECRET) is None


def test_verify_empty_cookie_returns_none() -> None:
    """An empty string must return None without raising."""
    assert verify_session_cookie("", SESSION_SECRET) is None


def test_verify_missing_sid_field_returns_none() -> None:
    """A well-formed HMAC over a payload that lacks 'sid' must return None."""
    # Build a valid signature over a payload without the "sid" key
    bad_payload = json.dumps({"not_sid": "x"}).encode()
    encoded = base64.urlsafe_b64encode(bad_payload).decode().rstrip("=")
    key = _derive_hmac_key(SESSION_SECRET)
    sig = hmac.new(key, encoded.encode(), hashlib.sha256).hexdigest()
    cookie = f"{encoded}.{sig}"

    assert verify_session_cookie(cookie, SESSION_SECRET) is None


def test_cookie_and_token_keys_cannot_be_substituted() -> None:
    """Cookie-signing and token-encryption roots are independent."""
    ciphertext = encrypt_token("sensitive-token", TOKEN_SECRET)
    cookie = sign_session_cookie("session-id-xyz", SESSION_SECRET)

    with pytest.raises(ValueError, match="TOKEN_SECRET must"):
        decrypt_token(ciphertext, SESSION_SECRET)
    assert verify_session_cookie(cookie, TOKEN_SECRET) is None


def test_token_secret_requires_a_fernet_key() -> None:
    """Configuration rejects token-encryption secrets that are not Fernet keys."""
    with pytest.raises(ValidationError, match="TOKEN_SECRET must"):
        Settings(token_secret="not-a-fernet-key")


def test_token_secret_is_required_for_auth() -> None:
    """Authentication configuration cannot start without a token-encryption key."""
    assert "TOKEN_SECRET" in Settings(token_secret="").validate_required_for_auth()
