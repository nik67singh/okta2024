"""Who is the user, and what role do they have.

The ALB performs the Okta login and forwards the identity as a signed JWT in
the x-amzn-oidc-data header. This module verifies it and maps the Okta groups
claim to a Role (Admin or User); teams and permissions come from the DB.
"""

import hashlib
import os
import urllib.request
from functools import lru_cache

import jwt
import reflex as rx

from tdi_portal import db
from tdi_portal.roles import (
    ALL,
    GROUP_PREFIX,
    Permission,
    Role,
    Team,
    all_teams,
    effective_permissions,
    in_team,
    role_from_groups,
    team_by_key,
    team_for_project,
    team_label,
    team_permissions,
)

ALB_ARN = os.environ.get("TDI_ALB_ARN", "")
# Local development only: trust an unsigned token / the TDI_DEV_* identity.
# Never set on ECS. Without it, anything not verified against ALB_ARN is anonymous.
ALLOW_UNSIGNED = os.environ.get("TDI_ALLOW_UNSIGNED_DEV") == "1"
# Local development only: the portal runs behind scripts/local_login_proxy.py,
# which signs people in and out at /_login. Log in and Log out then go there.
def local_login_enabled(environ=os.environ) -> bool:
    """Needs all three: the local-only unsigned mode, no ALB, and TDI_LOCAL_LOGIN=1."""
    return (environ.get("TDI_ALLOW_UNSIGNED_DEV") == "1" and not environ.get("TDI_ALB_ARN")
            and environ.get("TDI_LOCAL_LOGIN") == "1")


LOCAL_LOGIN = local_login_enabled()
AWS_REGION = os.environ.get("AWS_REGION", "us-east-1")


@lru_cache(maxsize=8)
def _alb_public_key(kid: str) -> str:
    url = f"https://public-keys.auth.elb.{AWS_REGION}.amazonaws.com/{kid}"
    with urllib.request.urlopen(url, timeout=5) as resp:  # noqa: S310 - fixed https host
        return resp.read().decode()


def _strip_padding(token: str) -> str:
    # ALB emits padded base64url segments, which PyJWT rejects.
    return ".".join(part.rstrip("=") for part in token.split("."))


# How long past its expiry this session's own, already-verified ALB token is
# still accepted on a tab change (see UserState.load_user). Bounded so a page
# left open for days is re-checked through the ALB.
TOKEN_GRACE_SECONDS = 8 * 3600


def claims_from_token(token: str, allow_expired: bool = False) -> dict:
    """Verified claims, or {} if the token is missing or fails verification.

    Fails closed: with no TDI_ALB_ARN the token is rejected, unless
    TDI_ALLOW_UNSIGNED_DEV=1 (local dev), where the signature is not checked.
    That flag must never be set behind the ALB, or anyone who can reach the
    container can forge the header.

    allow_expired accepts a token up to TOKEN_GRACE_SECONDS past its expiry
    (signature and signer are still verified). UserState.load_user uses it for
    a token this session already verified while it was fresh; see there.
    """
    if not token:
        return {}
    # PyJWT 2.15.1 accepts ALB padding and verifies the original signed bytes.
    try:
        if not ALB_ARN:
            if ALLOW_UNSIGNED:
                return jwt.decode(token, options={"verify_signature": False})
            return {}
        header = jwt.get_unverified_header(token)
        from time import time

        expires_at = header.get("exp")
        if (
            header.get("signer") != ALB_ARN
            or not isinstance(expires_at, (int, float))
            or expires_at <= time() - (TOKEN_GRACE_SECONDS if allow_expired else 0)
        ):
            return {}
        return jwt.decode(
            token, _alb_public_key(header["kid"]), algorithms=["ES256"]
        )
    except Exception:  # bad signature, expired, key fetch failure: treat as anonymous
        return {}


def request_claims(headers: dict[str, str]) -> dict:
    """Claims for a request, from its lower-cased headers: the verified ALB
    token, or locally (TDI_ALLOW_UNSIGNED_DEV, no ALB) the TDI_DEV_* identity.
    {} when anonymous. Shared by load_user and plain HTTP routes like /api/report."""
    claims = claims_from_token(headers.get("x-amzn-oidc-data", ""))
    if not claims and ALLOW_UNSIGNED and not ALB_ARN:  # local dev without the ALB
        dev_groups = os.environ.get("TDI_DEV_GROUPS", "")
        claims = {
            "email": os.environ.get("TDI_DEV_EMAIL", ""),
            "groups": [g.strip() for g in dev_groups.split(",") if g.strip()],
        }
    return claims


def can_see_project(claims: dict, project: str) -> bool:
    """May this identity see a project's reports? The same rule as
    UserState.can_see_team: Admins all, a User their teams, anonymous none.
    Grants are read from the database each time."""
    email = claims.get("email", "").lower()
    if not email:
        return False
    if role_from_groups(claims.get("groups")) is Role.ADMIN:
        return True
    teams, _ = db.get_grants(email)
    return in_team(teams, team_for_project(project).key)


class UserState(rx.State):
    # Backend-only (leading underscore): never sent to the browser and not
    # settable from it, so a client can't promote itself. Written only by
    # load_user from the verified ALB token. Read-only copies for the UI follow.
    _email: str = ""
    _role: str = Role.USER.value
    _groups: list[str] = []
    _team_keys: list[str] = []
    _permission_keys: list[str] = []
    # A fingerprint of the ALB token this session verified while it was fresh
    # (sha256, never the token itself); see load_user.
    _token_fp: str = ""
    # Whether load_user has run for this session. Until then the page only has
    # the defaults it was built with (no email), so the header and the
    # signed-in-only tabs show a loading state instead of "Log in" or "Admins
    # only". A UI hint only: permissions never read it.
    user_checked: bool = False

    @rx.var
    def email(self) -> str:
        return self._email

    @rx.var
    def role(self) -> str:
        return self._role

    @rx.var
    def groups(self) -> list[str]:
        """Okta groups from the token that belong to this portal."""
        return self._groups

    @rx.var
    def signed_in(self) -> bool:
        return bool(self._email)

    @rx.var
    def logout_enabled(self) -> bool:
        # Without an Okta logout URL, Log out only clears the ALB cookie and the
        # live Okta session signs the user straight back in, so don't offer it.
        # Local login (TDI_LOCAL_LOGIN, scripts/local_login_proxy.py) has its own
        # sign-out, so it's offered there too.
        return bool(os.environ.get("TDI_OKTA_LOGOUT_URL")) or LOCAL_LOGIN

    @rx.var
    def is_admin(self) -> bool:
        return self._role == Role.ADMIN.value

    @rx.var
    def can_trigger(self) -> bool:
        """UI hint only (disables buttons); handlers must still call can() server-side."""
        return self.can(Permission.TRIGGER_JOB)

    @rx.var
    def can_run_axe_scan(self) -> bool:
        """UI hint only; AxeState.start_scan checks can() server-side."""
        return self.can(Permission.RUN_AXE_SCAN)

    @rx.var
    def teams(self) -> list[str]:
        """Team labels for display. Admins see every team."""
        if self.is_admin:
            return [t.label for t in all_teams()]
        return [team_label(k) for k in self._team_keys if k == ALL or team_by_key(k)]

    def can(self, permission: Permission | str) -> bool:
        """Server-side check, e.g. in a job-trigger handler:
        if not (await self.get_state(UserState)).can(Permission.TRIGGER_JOB): ...
        """
        # No verified identity (no email) means no permissions at all, not even the
        # defaults: anonymous must never pass a check like can(VIEW_REPORTS).
        if not self._email:
            return False
        key = permission.value if isinstance(permission, Permission) else permission
        return key in effective_permissions(Role(self._role), self._permission_keys, self._team_keys)

    def refresh_grants(self) -> None:
        """Re-read this user's teams and permissions from the database.

        load_user reads them once, at page load; an admin's change on the Access
        tab only updates the database. Handlers that keep running for a long
        time (polling, starting runs) call this first, so a removed team or
        Trigger jobs permission takes effect without a reload. The identity
        (email, role) isn't re-read: it comes from the verified ALB token."""
        if self._email:
            self._team_keys, self._permission_keys = db.get_grants(self._email)
        else:
            self._team_keys, self._permission_keys = [], []

    def can_see_team(self, team: Team) -> bool:
        """Server-side: may this user see a team's projects (runs, pipelines)?
        Admins see everything; a User sees the teams they're a member of.
        Anonymous (no verified email) sees nothing."""
        if not self._email:
            return False
        return self.is_admin or in_team(self._team_keys, team.key)

    def can_trigger_team(self, team: Team) -> bool:
        """Server-side: may this user start a workflow owned by `team`? Needs Trigger
        jobs (individually, by default, or from that team's set) plus membership of that team; Admins hold both implicitly."""
        if not self._email:
            return False
        if self.is_admin:
            return True
        # The team's own permission set applies to its projects only.
        return in_team(self._team_keys, team.key) and Permission.TRIGGER_JOB.value in team_permissions(
            Role(self._role), self._permission_keys, team.key
        )

    @rx.event
    def load_user(self):
        """Who this session is. Runs first on every page, including each
        client-side tab change.

        A tab change runs over the page's existing WebSocket, so the headers it
        sees are the ones the ALB sent when that socket connected, including
        the x-amzn-oidc-data token from that moment. The token is short-lived,
        so after a while it has expired even though the Okta / ALB session is
        fine, and a strict check would show the user as logged out until they
        refresh the page. So: the same token this session already verified
        while it was fresh is still accepted after it expires, with its
        signature and signer checked again, for up to TOKEN_GRACE_SECONDS. Any
        other token must be fresh, as before.

        If a signed-in session still can't be verified (past the grace, or the
        token no longer checks out), the page reloads instead of showing the
        user as logged out: a full load goes through the ALB, which sends a
        fresh token, or the Okta sign-in if the session really ended."""
        headers = {k.lower(): v for k, v in self.router.headers.raw_headers.items()}
        claims = request_claims(headers)
        token = headers.get("x-amzn-oidc-data", "")
        fingerprint = hashlib.sha256(token.encode()).hexdigest() if token else ""
        if claims and token:
            self._token_fp = fingerprint
        elif not claims and token and fingerprint == self._token_fp:
            claims = claims_from_token(token, allow_expired=True)
        was_signed_in = bool(self._email)
        if not claims:
            self._token_fp = ""
        self._email = claims.get("email", "").lower()
        self._role = role_from_groups(claims.get("groups")).value
        raw_groups = claims.get("groups") or []
        if isinstance(raw_groups, str):
            raw_groups = [raw_groups]
        self._groups = sorted(g for g in raw_groups if g.startswith(GROUP_PREFIX))
        self.user_checked = True
        if self._email:
            db.record_login(self._email, self._role)
            self._team_keys, self._permission_keys = db.get_grants(self._email)
        else:
            self._team_keys, self._permission_keys = [], []
            if was_signed_in and token and ALB_ARN:
                # Signed in a moment ago, unverifiable now: get a fresh token
                # through the ALB rather than leave a page that looks logged out.
                return rx.call_script("window.location.reload()")
