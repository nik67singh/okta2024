"""Encrypt the session cookie a queued eval run keeps in its ``eval_jobs`` row (BTGAI-3366).

A run that waits in a queue, or is picked up by another pod, has to call the chat BFF as the user who
started it, and the only credential that does that is the user's ``okta1_session`` cookie. It used to
live only in the memory of the pod that started the run. A queued run keeps it in the database, so it
is encrypted: AES-256-GCM, with the run's id bound in as associated data so a value copied from one
row cannot be decrypted as another's. It is wiped when the run no longer needs it.

The key is ``EVAL_SESSION_KEY`` (base64, 32 bytes) from the service's secret blob. With no key,
``is_configured()`` is false and the queue stays off; nothing here ever falls back to storing the
cookie in the clear.
"""
import base64
import binascii
import os
from typing import Optional

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

import config

_NONCE_BYTES = 12
_KEY_BYTES = 32


class SessionCryptoError(Exception):
    """The value cannot be encrypted or decrypted (no key, a wrong key, or a damaged value)."""


def _key() -> bytes:
    raw = config.EVAL_SESSION_KEY
    if not raw:
        raise SessionCryptoError("EVAL_SESSION_KEY is not set")
    try:
        key = base64.b64decode(raw, validate=True)
    except (binascii.Error, ValueError) as error:
        raise SessionCryptoError("EVAL_SESSION_KEY is not valid base64") from error
    if len(key) != _KEY_BYTES:
        raise SessionCryptoError(f"EVAL_SESSION_KEY must decode to {_KEY_BYTES} bytes")
    return key


def is_configured() -> bool:
    try:
        _key()
    except SessionCryptoError:
        return False
    return True


def encrypt_session(eval_id: str, cookie: str) -> bytes:
    """``nonce || ciphertext`` for the cookie, bound to ``eval_id``."""
    nonce = os.urandom(_NONCE_BYTES)
    return nonce + AESGCM(_key()).encrypt(nonce, cookie.encode("utf-8"), eval_id.encode("utf-8"))


def decrypt_session(eval_id: str, blob: Optional[bytes]) -> str:
    if not blob or len(blob) <= _NONCE_BYTES:
        raise SessionCryptoError("no stored session")
    nonce, ciphertext = bytes(blob[:_NONCE_BYTES]), bytes(blob[_NONCE_BYTES:])
    try:
        return AESGCM(_key()).decrypt(nonce, ciphertext, eval_id.encode("utf-8")).decode("utf-8")
    except InvalidTag as error:
        raise SessionCryptoError("stored session cannot be decrypted") from error
