"""Tests for Studio identity provisioning — POST /api/users/sync.

Layers under test, from the inside out:
  identity_from_claims  — claim → Identity, and the refusal to treat `sub` as an email
  the TTL cache         — set / get / expiry / invalidate
  provision_user        — the §4.3 upsert, including the email-change recovery path
  the route             — status codes and the three distinct 401 reasons

JWT verification itself is stubbed at `middleware.rbac._extract_claims` — one seam, which
wraps `auth.extract_claims_from_jwt` — so `extract_identity` and `identity_from_claims` run
for real in the route tests.

DB behaviour that these tests mock — the ON CONFLICT upsert, the `xmax = 0` created flag,
and the user_sub unique violation — was verified against a live Postgres 16 when the
migration was applied; see the plan's verification notes.
"""
import uuid
from datetime import datetime, timedelta
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.exc import IntegrityError

import middleware.rbac as rbac
import user_routes
from database import get_db
from middleware.rbac import Identity, NoEmailClaim, identity_from_claims

AUTH = {"Authorization": "Bearer test-token"}


class FakeResult:
    """Stands in for a SQLAlchemy Result — only .one()/.one_or_none() are used."""

    def __init__(self, row):
        self._row = row

    def one(self):
        if self._row is None:
            raise AssertionError("one() called with no row")
        return self._row

    def one_or_none(self):
        return self._row


class FakeUniqueViolation(Exception):
    """Mimics asyncpg's UniqueViolationError, which carries .constraint_name."""

    def __init__(self, constraint_name):
        super().__init__(f"duplicate key value violates unique constraint \"{constraint_name}\"")
        self.constraint_name = constraint_name


def integrity_error(constraint_name, *, with_attr=True):
    orig = (
        FakeUniqueViolation(constraint_name)
        if with_attr
        else Exception(f'duplicate key ... unique constraint "{constraint_name}"')
    )
    return IntegrityError("INSERT INTO studio_user ...", {}, orig)


@pytest.fixture(autouse=True)
def clear_cache():
    rbac._user_cache.clear()
    yield
    rbac._user_cache.clear()


@pytest.fixture
def mock_db():
    session = MagicMock()
    session.execute = AsyncMock()
    session.commit = AsyncMock()
    session.rollback = AsyncMock()
    return session


@pytest.fixture
def client(mock_db):
    app = FastAPI(title="Test Studio API")
    app.include_router(user_routes.router)

    async def _get_test_db():
        return mock_db

    app.dependency_overrides[get_db] = _get_test_db
    test_client = TestClient(app, raise_server_exceptions=False)
    test_client.mock_db = mock_db
    yield test_client
    app.dependency_overrides.clear()


# ── identity_from_claims ─────────────────────────────────────────────────────


def test_email_is_lowercased_and_stripped():
    ident = identity_from_claims({"email": "  A.B@Okta.COM  ", "sub": "S1"})
    assert ident.email == "a.b@okta.com"
    assert ident.user_sub == "S1"


def test_sub_is_never_used_as_email():
    """The whole reason we don't reuse auth.extract_user_email_from_jwt.

    A `sub` written into the UNIQUE email column would make the row unmatchable once a
    token carrying a real email arrives, producing two identities for one human.
    """
    with pytest.raises(NoEmailClaim):
        identity_from_claims({"sub": "00u1abcdefg"})


@pytest.mark.parametrize("email", ["", "   ", "not-an-email", "00u1abcdefg"])
def test_unusable_email_claims_rejected(email):
    with pytest.raises(NoEmailClaim):
        identity_from_claims({"email": email, "sub": "S1"})


def test_display_name_prefers_name_claim():
    ident = identity_from_claims(
        {"email": "a@okta.com", "name": "Ada L", "given_name": "Ada", "family_name": "L"}
    )
    assert ident.display_name == "Ada L"


def test_display_name_falls_back_to_given_family():
    ident = identity_from_claims(
        {"email": "a@okta.com", "given_name": "Ada", "family_name": "Lovelace"}
    )
    assert ident.display_name == "Ada Lovelace"


def test_display_name_and_sub_absent_are_none():
    ident = identity_from_claims({"email": "a@okta.com"})
    assert ident.display_name is None
    assert ident.user_sub is None


# ── cache ────────────────────────────────────────────────────────────────────


def test_cache_roundtrip_and_invalidate():
    """Keyed on user_sub (the id_token `sub`), not email — the sub survives an email change."""
    uid = uuid.uuid4()
    rbac.set_cached_user("00uABC", uid, "a@okta.com", "active")
    assert rbac.get_cached_user("00uABC") == (uid, "a@okta.com", "active")

    rbac.invalidate_user("00uABC")
    assert rbac.get_cached_user("00uABC") is None


def test_cache_expiry_evicts():
    rbac._user_cache["00uABC"] = {
        "user_id": uuid.uuid4(),
        "email": "a@okta.com",
        "status": "active",
        "expiry": datetime.now() - timedelta(seconds=1),
    }
    assert rbac.get_cached_user("00uABC") is None
    assert "00uABC" not in rbac._user_cache  # evicted, not just reported stale


def test_cache_miss_is_none():
    assert rbac.get_cached_user("00uNOBODY") is None


# ── provision_user ───────────────────────────────────────────────────────────


async def test_provision_new_user(mock_db):
    uid = uuid.uuid4()
    mock_db.execute.return_value = FakeResult((uid, "active", True))

    ident = Identity(email="a@okta.com", user_sub="S1", display_name="A B")
    user_id, status, created = await rbac.provision_user(mock_db, ident)

    assert (user_id, status, created) == (uid, "active", True)
    assert rbac.get_cached_user("S1") == (uid, "a@okta.com", "active")


async def test_provision_returning_user_is_not_created(mock_db):
    uid = uuid.uuid4()
    mock_db.execute.return_value = FakeResult((uid, "active", False))

    ident = Identity(email="a@okta.com", user_sub="S1", display_name=None)
    _, _, created = await rbac.provision_user(mock_db, ident)

    assert created is False


async def test_provision_always_writes_even_on_cache_hit(mock_db):
    """Sync must not short-circuit on the cache — recording the login is the point."""
    uid = uuid.uuid4()
    rbac.set_cached_user("S1", uid, "a@okta.com", "active")
    mock_db.execute.return_value = FakeResult((uid, "active", False))

    ident = Identity(email="a@okta.com", user_sub="S1", display_name=None)
    await rbac.provision_user(mock_db, ident)

    assert mock_db.execute.await_count == 1


async def test_provision_caches_deactivated_status(mock_db):
    uid = uuid.uuid4()
    mock_db.execute.return_value = FakeResult((uid, "deactivated", False))

    ident = Identity(email="gone@okta.com", user_sub="S1", display_name=None)
    _, status, _ = await rbac.provision_user(mock_db, ident)

    assert status == "deactivated"
    assert rbac.get_cached_user("S1") == (uid, "gone@okta.com", "deactivated")


async def test_email_change_follows_user_sub(mock_db):
    """Same person, new address: ON CONFLICT (email) can't fire, user_sub UNIQUE trips.

    The design's §4.3 SQL 500s here. We follow the sub and move the address instead of
    stranding the user with a second row.
    """
    uid = uuid.uuid4()
    mock_db.execute.side_effect = [
        integrity_error("studio_user_user_sub_key"),
        FakeResult((uid, "active")),
    ]

    ident = Identity(email="a.new@okta.com", user_sub="S1", display_name=None)
    user_id, status, created = await rbac.provision_user(mock_db, ident)

    assert (user_id, status, created) == (uid, "active", False)
    mock_db.rollback.assert_awaited_once()  # mandatory: the failed stmt poisons the session


async def test_email_change_detected_without_constraint_attr(mock_db):
    """asyncpg does not always surface constraint_name through SQLAlchemy's wrapper."""
    uid = uuid.uuid4()
    mock_db.execute.side_effect = [
        integrity_error("studio_user_user_sub_key", with_attr=False),
        FakeResult((uid, "active")),
    ]

    ident = Identity(email="a.new@okta.com", user_sub="S1", display_name=None)
    user_id, _, _ = await rbac.provision_user(mock_db, ident)
    assert user_id == uid


async def test_other_integrity_errors_are_not_swallowed(mock_db):
    mock_db.execute.side_effect = integrity_error("studio_user_email_key")

    ident = Identity(email="a@okta.com", user_sub="S1", display_name=None)
    with pytest.raises(IntegrityError):
        await rbac.provision_user(mock_db, ident)


async def test_email_change_lost_race_falls_back_to_email_lookup(mock_db):
    """A concurrent request already moved the sub — re-read by email rather than 500."""
    uid = uuid.uuid4()
    mock_db.execute.side_effect = [
        integrity_error("studio_user_user_sub_key"),
        FakeResult(None),            # UPDATE ... WHERE user_sub matched nothing
        FakeResult((uid, "active")),  # SELECT by email
    ]

    ident = Identity(email="a.new@okta.com", user_sub="S1", display_name=None)
    user_id, status, _ = await rbac.provision_user(mock_db, ident)
    assert (user_id, status) == (uid, "active")


# ── auth.extract_claims_from_jwt ─────────────────────────────────────────────
# The verifier rbac.py delegates to. Signs real RS256 tokens against a throwaway keypair
# and stubs only the JWKS lookup, so the decode arguments (algorithms/audience/issuer) are
# exercised for real — a wrong audience or issuer here would sail past a mock-only test.

ISSUER = "https://test.okta.com/oauth2/test"
AUDIENCE = "api://test"


@pytest.fixture(scope="module")
def rsa_key():
    from cryptography.hazmat.primitives.asymmetric import rsa

    return rsa.generate_private_key(public_exponent=65537, key_size=2048)


@pytest.fixture
def signed_token(rsa_key):
    import jwt as pyjwt

    def _make(claims=None, **overrides):
        import time

        payload = {
            "sub": "00u1abcdefg",
            "email": "Ada.Lovelace@Okta.com",
            "name": "Ada Lovelace",
            "aud": AUDIENCE,
            "iss": ISSUER,
            "exp": int(time.time()) + 600,
        }
        payload.update(claims or {})
        payload.update(overrides)
        return pyjwt.encode(payload, rsa_key, algorithm="RS256")

    return _make


@pytest.fixture
def verifying_main(rsa_key):
    """auth.py's JWT helpers, with their JWKS lookup pointed at the throwaway public key."""
    import auth

    signing_key = MagicMock()
    signing_key.key = rsa_key.public_key()
    jwks = MagicMock()
    jwks.get_signing_key_from_jwt.return_value = signing_key

    with patch.object(auth, "_get_jwks_client", return_value=jwks), patch.object(
        auth, "OKTA_AUDIENCE", AUDIENCE
    ), patch.object(auth, "OKTA_ISSUER", ISSUER):
        yield auth


def test_extract_claims_returns_full_claim_set(verifying_main, signed_token):
    """The reason this helper exists: email, sub and name as separate values."""
    claims = verifying_main.extract_claims_from_jwt(f"Bearer {signed_token()}")

    assert claims is not None
    assert claims["email"] == "Ada.Lovelace@Okta.com"  # raw; rbac.py normalizes
    assert claims["sub"] == "00u1abcdefg"
    assert claims["name"] == "Ada Lovelace"


def test_extract_claims_accepts_bare_token_without_bearer_prefix(
    verifying_main, signed_token
):
    assert verifying_main.extract_claims_from_jwt(signed_token()) is not None


def test_extract_claims_feeds_identity_end_to_end(verifying_main, signed_token):
    """Verifier → Identity, with no stubbing between them."""
    with patch.object(rbac, "_extract_claims", verifying_main.extract_claims_from_jwt):
        ident = rbac.extract_identity(f"Bearer {signed_token()}")

    assert ident == Identity(
        email="ada.lovelace@okta.com", user_sub="00u1abcdefg", display_name="Ada Lovelace"
    )


def test_extract_claims_rejects_expired_token(verifying_main, signed_token):
    import time

    expired = signed_token(exp=int(time.time()) - 60)
    assert verifying_main.extract_claims_from_jwt(f"Bearer {expired}") is None


def test_extract_claims_rejects_wrong_audience(verifying_main, signed_token):
    assert verifying_main.extract_claims_from_jwt(f"Bearer {signed_token(aud='api://other')}") is None


def test_extract_claims_rejects_wrong_issuer(verifying_main, signed_token):
    assert (
        verifying_main.extract_claims_from_jwt(f"Bearer {signed_token(iss='https://evil.example')}")
        is None
    )


def test_extract_claims_rejects_token_signed_by_another_key(verifying_main):
    import time

    import jwt as pyjwt
    from cryptography.hazmat.primitives.asymmetric import rsa

    attacker = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    forged = pyjwt.encode(
        {"sub": "x", "email": "evil@okta.com", "aud": AUDIENCE, "iss": ISSUER,
         "exp": int(time.time()) + 600},
        attacker,
        algorithm="RS256",
    )
    assert verifying_main.extract_claims_from_jwt(f"Bearer {forged}") is None


def test_extract_claims_fails_closed_when_okta_unconfigured(signed_token):
    """No unverified fallback — an unconfigured environment must not mint identities."""
    import auth

    with patch.object(auth, "OKTA_AUDIENCE", ""):
        assert auth.extract_claims_from_jwt(f"Bearer {signed_token()}") is None


def test_extract_claims_none_without_header(verifying_main):
    assert verifying_main.extract_claims_from_jwt(None) is None
    assert verifying_main.extract_claims_from_jwt("") is None


# ── route ────────────────────────────────────────────────────────────────────


def test_sync_returns_200_for_new_user(client):
    uid = uuid.uuid4()
    claims = {"email": "  A.B@Okta.com ", "sub": "S1", "name": "A B"}
    with patch.object(rbac, "_extract_claims", return_value=claims), patch.object(
        user_routes, "provision_user", AsyncMock(return_value=(uid, "active", True))
    ):
        resp = client.post("/api/users/sync", headers=AUTH)

    assert resp.status_code == 200
    assert resp.json() == {
        "userId": str(uid),
        "email": "a.b@okta.com",  # normalized, not the raw claim
        "status": "active",
        "created": True,
    }
    client.mock_db.commit.assert_awaited_once()


def test_sync_takes_no_body(client):
    """Identity comes from the token, so a caller cannot provision anyone but themselves."""
    uid = uuid.uuid4()
    with patch.object(
        rbac, "_extract_claims", return_value={"email": "a@okta.com", "sub": "S1"}
    ), patch.object(
        user_routes, "provision_user", AsyncMock(return_value=(uid, "active", False))
    ):
        resp = client.post("/api/users/sync", headers=AUTH, json={"email": "evil@okta.com"})

    assert resp.status_code == 200
    assert resp.json()["email"] == "a@okta.com"


def test_sync_401_without_token(client):
    with patch.object(rbac, "_extract_claims", return_value=None):
        resp = client.post("/api/users/sync")

    assert resp.status_code == 401
    assert resp.json()["detail"]["code"] == "NOT_AUTHENTICATED"


def test_sync_401_when_token_has_no_email_and_writes_nothing(client):
    with patch.object(rbac, "_extract_claims", return_value={"sub": "00u1abc"}), patch.object(
        user_routes, "provision_user", AsyncMock()
    ) as provision:
        resp = client.post("/api/users/sync", headers=AUTH)

    assert resp.status_code == 401
    assert resp.json()["detail"]["code"] == "NO_EMAIL_CLAIM"
    provision.assert_not_awaited()
    client.mock_db.commit.assert_not_awaited()


def test_sync_401_for_deactivated_user_but_still_records_the_attempt(client):
    uid = uuid.uuid4()
    with patch.object(
        rbac, "_extract_claims", return_value={"email": "gone@okta.com", "sub": "S1"}
    ), patch.object(
        user_routes, "provision_user", AsyncMock(return_value=(uid, "deactivated", False))
    ):
        resp = client.post("/api/users/sync", headers=AUTH)

    assert resp.status_code == 401
    assert resp.json()["detail"]["code"] == "USER_DEACTIVATED"
    # last_login_at is the audit trail showing a leaver is still trying to get in.
    client.mock_db.commit.assert_awaited_once()
