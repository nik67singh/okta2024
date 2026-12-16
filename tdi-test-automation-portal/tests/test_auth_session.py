"""Changing tabs must not log a signed-in user out.

A tab change re-runs UserState.load_user over the page's existing WebSocket,
whose headers still carry the ALB token from when the socket connected. These
tests use real ES256 tokens the way the ALB signs them, then let that token
expire, as it does on a page left open for a while."""

import time
from types import SimpleNamespace

import jwt
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec

from tdi_portal import auth, db

ALB = "arn:aws:elasticloadbalancing:us-west-2:1:loadbalancer/app/portal/abc"


@pytest.fixture(scope="module")
def keys():
    def pair():
        k = ec.generate_private_key(ec.SECP256R1())
        pem = k.public_key().public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo)
        return k, pem.decode()
    return {"alb": pair(), "attacker": pair()}


@pytest.fixture
def fresh_db(tmp_path, monkeypatch):
    from sqlalchemy import create_engine
    from sqlalchemy.pool import NullPool
    engine = create_engine(f"sqlite:///{tmp_path}/t.db", poolclass=NullPool)
    db.Base.metadata.create_all(engine)
    monkeypatch.setattr(db, "engine", engine)
    yield
    engine.dispose()


@pytest.fixture
def alb(monkeypatch, keys, fresh_db):
    monkeypatch.setattr(auth, "ALB_ARN", ALB)
    monkeypatch.setattr(auth, "ALLOW_UNSIGNED", False)
    monkeypatch.setattr(auth, "_alb_public_key", lambda kid: {"k1": keys["alb"][1]}[kid])
    db.set_grants("dev@okta.com", ["okta_one"], ["trigger_job"], "test")


def token(keys, *, exp_in=600.0, email="dev@okta.com", key="alb", signer=ALB):
    claims = {"email": email, "groups": ["tdi-devprod-portal-user"]}
    return jwt.encode(claims, keys[key][0], algorithm="ES256",
                      headers={"signer": signer, "kid": "k1", "exp": time.time() + exp_in})


class Clock:
    """Moves time.time forward for the expiry check only."""

    def __init__(self, monkeypatch):
        self.offset = 0.0
        real = time.time
        monkeypatch.setattr(time, "time", lambda: real() + self.offset)


class Tab:
    """One browser tab's UserState; visit(token) is a page load or tab change
    whose socket headers carry that token."""

    def __init__(self, monkeypatch):
        self.state = auth.UserState(_reflex_internal_init=True)
        self._holder = SimpleNamespace(headers=SimpleNamespace(raw_headers={}))
        holder = self._holder
        monkeypatch.setattr(type(self.state), "router", property(lambda self: holder))

    def visit(self, tok):
        self._holder.headers.raw_headers = {"x-amzn-oidc-data": tok} if tok else {}
        return auth.UserState.event_handlers["load_user"].fn(self.state)

    def __getattr__(self, name):
        return getattr(self.state, name)


def session(monkeypatch):
    return Tab(monkeypatch)


def test_tab_changes_after_the_token_expires_stay_signed_in(monkeypatch, alb, keys):
    clock = Clock(monkeypatch)
    st = session(monkeypatch)
    first = token(keys, exp_in=120)          # the ALB's short-lived token
    assert st.visit(first) is None and st._email == "dev@okta.com"
    clock.offset = 30 * 60                   # half an hour later: that token expired long ago
    assert auth.claims_from_token(first) == {}            # a strict check would say "anonymous"
    assert st.visit(first) is None                        # the tab change
    assert st._email == "dev@okta.com" and st._team_keys == ["okta_one"] and st.can("trigger_job")


def test_access_changes_still_apply_on_a_tab_change(monkeypatch, alb, keys):
    clock = Clock(monkeypatch)
    st = session(monkeypatch)
    first = token(keys, exp_in=120)
    st.visit(first)
    db.set_grants("dev@okta.com", [], [], "admin")         # an Admin removes the team
    clock.offset = 30 * 60
    st.visit(first)
    assert st._email == "dev@okta.com" and st._team_keys == [] and not st.can("trigger_job")


def test_a_different_expired_token_is_not_accepted(monkeypatch, alb, keys):
    clock = Clock(monkeypatch)
    st = session(monkeypatch)
    st.visit(token(keys, exp_in=120))
    stale_other = token(keys, exp_in=60, email="someone-else@okta.com")
    clock.offset = 30 * 60
    st.visit(stale_other)                                 # not the token this session verified
    assert st._email == ""


def test_an_expired_token_never_verified_while_fresh_is_anonymous(monkeypatch, alb, keys):
    clock = Clock(monkeypatch)
    old = token(keys, exp_in=60)
    clock.offset = 30 * 60
    st = session(monkeypatch)
    st.visit(old)
    assert st._email == "" and st._team_keys == []


def test_a_forged_token_is_still_rejected(monkeypatch, alb, keys):
    st = session(monkeypatch)
    st.visit(token(keys))
    forged = token(keys, key="attacker", email="admin@okta.com")
    st.visit(forged)
    assert st._email == ""


def test_past_the_grace_period_the_page_reloads_instead_of_looking_logged_out(monkeypatch, alb, keys):
    clock = Clock(monkeypatch)
    st = session(monkeypatch)
    first = token(keys, exp_in=120)
    st.visit(first)
    clock.offset = 120 + auth.TOKEN_GRACE_SECONDS + 60
    event = st.visit(first)
    assert st._email == "" and st._team_keys == []          # no stale access is kept
    assert "location.reload" in str(event)                  # a full load gets a fresh token from the ALB


def test_a_fresh_token_from_a_new_connection_is_used(monkeypatch, alb, keys):
    clock = Clock(monkeypatch)
    st = session(monkeypatch)
    st.visit(token(keys, exp_in=120))
    clock.offset = 30 * 60
    newer = token(keys, exp_in=600 + clock.offset)        # the socket reconnected through the ALB
    assert st.visit(newer) is None and st._email == "dev@okta.com"
    assert st._token_fp != ""


def test_never_signed_in_visitors_dont_reload(monkeypatch, alb):
    st = session(monkeypatch)
    assert st.visit("") is None and st._email == ""


def test_the_token_itself_is_never_stored(monkeypatch, alb, keys):
    st = session(monkeypatch)
    t = token(keys)
    st.visit(t)
    stored = {name: getattr(st.state, name) for name in ("_email", "_role", "_groups", "_team_keys", "_permission_keys", "_token_fp")}
    assert t not in repr(stored) and len(st._token_fp) == 64   # a sha256 fingerprint, not the token


def test_identity_is_unknown_until_load_user_runs(monkeypatch, alb, keys):
    """The header shows a placeholder, not "Log in", until load_user has run."""
    st = session(monkeypatch)
    assert st.user_checked is False                      # the page's built-in default
    st.visit(token(keys))
    assert st.user_checked is True and st.signed_in


def test_an_anonymous_visit_is_checked_too(monkeypatch, alb):
    """Signed out is an answer as well: then "Log in" is the right thing to show."""
    st = session(monkeypatch)
    st.visit("")
    assert st.user_checked is True and not st.signed_in
