"""Application-level encryption and signing for sensitive data.

Provides:
- Fernet encryption (AES-128-CBC + HMAC-SHA256) for values stored in Redis,
  using the independently provisioned ``TOKEN_SECRET``.
- HMAC-SHA256 signing for the session cookie, derived from ``SESSION_SECRET``.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
from functools import lru_cache

from cryptography.fernet import Fernet, InvalidToken

_HMAC_SALT = b"okta-one:cookie-signing:v1"
_HMAC_ITERATIONS = 480_000


@lru_cache(maxsize=4)
def _fernet(token_secret: str) -> Fernet:
    """Build the cached Fernet instance for an independently generated key."""
    try:
        return Fernet(token_secret.encode())
    except ValueError as exc:
        raise ValueError("TOKEN_SECRET must be a URL-safe base64-encoded Fernet key") from exc


def encrypt_token(plaintext: str, token_secret: str) -> str:
    """Encrypt a plaintext string and return a URL-safe base64 ciphertext.

    Args:
        plaintext: The value to encrypt (e.g. a JWT ID token).
        token_secret: An independently generated Fernet key from ``TOKEN_SECRET``.

    Returns:
        A Fernet token string (URL-safe base64, includes IV + ciphertext + HMAC).
    """
    return _fernet(token_secret).encrypt(plaintext.encode()).decode()


def decrypt_token(ciphertext: str, token_secret: str) -> str:
    """Decrypt a Fernet ciphertext back to the original plaintext.

    Args:
        ciphertext: The encrypted token produced by :func:`encrypt_token`.
        token_secret: The same independently generated Fernet key used during
            encryption.

    Returns:
        The original plaintext string.

    Raises:
        ValueError: If decryption fails (wrong key, tampered data, etc.).
    """
    try:
        return _fernet(token_secret).decrypt(ciphertext.encode()).decode()
    except InvalidToken as exc:
        raise ValueError("Failed to decrypt token — key mismatch or data tampered") from exc


# ---------------------------------------------------------------------------
# HMAC-signed session cookie (single cookie carrying session_id only)
# ---------------------------------------------------------------------------


@lru_cache(maxsize=4)
def _derive_hmac_key(session_secret: str) -> bytes:
    """Derive a 32-byte HMAC key from the session-signing secret (cached)."""
    return hashlib.pbkdf2_hmac(
        "sha256",
        session_secret.encode(),
        _HMAC_SALT,
        _HMAC_ITERATIONS,
    )


def sign_session_cookie(session_id: str, session_secret: str) -> str:
    """Create an HMAC-signed cookie value containing only the session_id.

    Format: ``<base64-payload>.<hmac-hex>``

    The payload is ``{"sid": "<session_id>"}``.  The token_ref_id lives
    in the Redis session, not the cookie — keeping it out of the cookie
    avoids a re-sign on every token refresh and simplifies the threat model.
    The HMAC prevents the frontend (or an attacker) from tampering with
    the session_id.
    """
    payload = json.dumps({"sid": session_id}).encode()
    encoded = base64.urlsafe_b64encode(payload).decode().rstrip("=")
    key = _derive_hmac_key(session_secret)
    sig = hmac.new(key, encoded.encode(), hashlib.sha256).hexdigest()
    return f"{encoded}.{sig}"


def verify_session_cookie(cookie_value: str, session_secret: str) -> dict | None:
    """Verify and decode the HMAC-signed session cookie.

    Returns:
        ``{"sid": "<session_id>"}`` or ``None`` if the signature is
        invalid or the cookie is malformed.
    """
    parts = cookie_value.split(".", 1)
    if len(parts) != 2:
        return None

    encoded, sig = parts
    key = _derive_hmac_key(session_secret)
    expected = hmac.new(key, encoded.encode(), hashlib.sha256).hexdigest()

    if not hmac.compare_digest(sig, expected):
        return None

    try:
        padded = encoded + "=" * (-len(encoded) % 4)
        payload = json.loads(base64.urlsafe_b64decode(padded))
        if "sid" not in payload:
            return None
        return payload
    except (json.JSONDecodeError, ValueError):
        return None
