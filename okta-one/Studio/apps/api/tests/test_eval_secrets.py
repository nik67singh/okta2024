"""The encrypted session cookie a queued eval run keeps in its row (BTGAI-3366)."""
import base64
import os

import pytest

import config
import eval_secrets
from eval_secrets import SessionCryptoError

KEY = base64.b64encode(os.urandom(32)).decode()


@pytest.fixture(autouse=True)
def _key(monkeypatch):
    monkeypatch.setattr(config, "EVAL_SESSION_KEY", KEY)


def test_a_cookie_round_trips_for_its_own_run():
    blob = eval_secrets.encrypt_session("run-1", "okta1_session=abc")

    assert eval_secrets.decrypt_session("run-1", blob) == "okta1_session=abc"


def test_the_stored_value_does_not_contain_the_cookie():
    assert b"okta1_session=abc" not in eval_secrets.encrypt_session("run-1", "okta1_session=abc")


def test_each_encryption_uses_a_fresh_nonce():
    assert eval_secrets.encrypt_session("run-1", "c") != eval_secrets.encrypt_session("run-1", "c")


def test_a_value_copied_to_another_run_does_not_decrypt():
    blob = eval_secrets.encrypt_session("run-1", "cookie")

    with pytest.raises(SessionCryptoError):
        eval_secrets.decrypt_session("run-2", blob)


def test_a_tampered_value_does_not_decrypt():
    blob = bytearray(eval_secrets.encrypt_session("run-1", "cookie"))
    blob[-1] ^= 1

    with pytest.raises(SessionCryptoError):
        eval_secrets.decrypt_session("run-1", bytes(blob))


def test_a_value_made_with_another_key_does_not_decrypt(monkeypatch):
    blob = eval_secrets.encrypt_session("run-1", "cookie")
    monkeypatch.setattr(config, "EVAL_SESSION_KEY", base64.b64encode(os.urandom(32)).decode())

    with pytest.raises(SessionCryptoError):
        eval_secrets.decrypt_session("run-1", blob)


@pytest.mark.parametrize("blob", [None, b"", b"short"])
def test_nothing_stored_is_reported_not_returned_as_an_empty_cookie(blob):
    with pytest.raises(SessionCryptoError, match="no stored session"):
        eval_secrets.decrypt_session("run-1", blob)


@pytest.mark.parametrize("bad", ["", "not base64!!", base64.b64encode(b"too short").decode()])
def test_without_a_usable_key_nothing_is_encrypted_and_the_queue_stays_off(monkeypatch, bad):
    monkeypatch.setattr(config, "EVAL_SESSION_KEY", bad)

    assert eval_secrets.is_configured() is False
    with pytest.raises(SessionCryptoError):
        eval_secrets.encrypt_session("run-1", "cookie")


def test_a_valid_key_is_reported_as_configured():
    assert eval_secrets.is_configured() is True
