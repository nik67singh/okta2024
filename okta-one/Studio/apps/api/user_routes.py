"""Studio user routes.

    POST /api/users/sync    identity provisioning on login
    GET  /api/users/search  Okta people-directory lookup

`sync` is called once per sign-in from the web app's NextAuth `jwt` callback, with NO body —
the identity comes from the verified JWT, so a caller cannot provision or impersonate anyone
but themselves. The provisioning itself lives in middleware/rbac.py; this module is only the
HTTP shell (status codes, response shape, commit boundary).

`search` proxies Okta's Users Management API (GET /api/v1/users) via `q` (simple prefix match)
or `search` (SCIM filter expression) — never both in the same request, since Okta rejects
that combination; if both are supplied, `search` takes priority and `q` is ignored (see
okta_directory_client.search_users, which also documents how active-only filtering is
enforced differently for each param). Any authenticated Studio user may call it — it is a
general-purpose directory lookup, not an admin surface (contrast with GET /api/rbac/users,
which is Super-Admin-only and searches Studio's own studio_user table, not Okta's).
"""
from typing import Any, Dict, Optional

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db
from middleware.rbac import NoEmailClaim, extract_identity, provision_user, require_authenticated
from observability import get_logger
from okta_directory_client import OktaDirectoryNotConfigured, get_okta_directory_client
from schemas import OktaUserSearchResponse, OktaUserSummary

logger = get_logger(__name__)

router = APIRouter(prefix="/api/users", tags=["users"])

_authenticated_only = require_authenticated()


class UserSyncResponse(BaseModel):
    userId: str
    email: str
    status: str
    # True only on a first-ever login. The frontend does not need it; it is here because
    # it is the one signal worth logging — a spike in `created` means either onboarding or
    # something duplicating identities.
    created: bool


@router.post("/sync", response_model=UserSyncResponse)
async def sync_user(request: Request, db: AsyncSession = Depends(get_db)):
    """Create or refresh the caller's studio_user row (design §4.3). Idempotent.

    401 in three distinct cases, separated by `code` so a failure is diagnosable from the
    response alone rather than requiring a server log:
      NOT_AUTHENTICATED — no token, or it failed signature/expiry/issuer/audience checks
      NO_EMAIL_CLAIM    — token is genuine but carries no email (Okta scope misconfigured)
      USER_DEACTIVATED  — known user, marked as a leaver
    """
    try:
        identity = extract_identity(request.headers.get("authorization"))
    except NoEmailClaim as exc:
        # Not the caller's fault and not a credential problem — the authorization server
        # is not releasing the claim. Say so, because "401" alone sends people hunting the
        # wrong thing.
        logger.warning("user_sync_rejected_no_email_claim", error=_safe_log(exc))
        raise HTTPException(
            status_code=401,
            detail={
                "code": "NO_EMAIL_CLAIM",
                "message": (
                    "Token carries no 'email' claim. Add the `email` scope to the Okta "
                    "authorization server policy for this app."
                ),
            },
        )

    if identity is None:
        raise HTTPException(
            status_code=401,
            detail={
                "code": "NOT_AUTHENTICATED",
                "message": "A valid Okta bearer token is required.",
            },
        )

    user_id, status, created = await provision_user(db, identity)
    # Commit before the status check: a deactivated user's attempt is still a login
    # attempt, and last_login_at is the audit trail that shows a leaver is still trying.
    await db.commit()

    if created:
        logger.info("studio_user_provisioned", user_id=str(user_id), email=identity.email)

    if status != "active":
        logger.warning(
            "user_sync_rejected_deactivated",
            email=_safe_log(identity.email),
            status=_safe_log(status),
            user_id=str(user_id),
        )
        raise HTTPException(
            status_code=401,
            detail={
                "code": "USER_DEACTIVATED",
                "message": "This account is deactivated in Okta One Studio.",
            },
        )

    return UserSyncResponse(
        userId=str(user_id), email=identity.email, status=status, created=created
    )


def _safe_log(value: Any) -> str:
    """Strip CR/LF from values before logging to prevent log-injection."""
    return str(value).replace("\r", "").replace("\n", "")


def _to_okta_user_summary(raw: Dict[str, Any]) -> OktaUserSummary:
    profile = raw.get("profile") or {}
    full_name = " ".join(
        part for part in (profile.get("firstName"), profile.get("lastName")) if part
    ) or None
    return OktaUserSummary(fullName=full_name, email=profile.get("email"))


@router.get(
    "/search",
    response_model=OktaUserSearchResponse,
    dependencies=[Depends(_authenticated_only)],
)
async def search_okta_users(
    q: Optional[str] = Query(None, max_length=200, description="Simple prefix match against name/email/login. Ignored if `search` is also given."),
    search: Optional[str] = Query(None, max_length=500, description="SCIM filter expression, e.g. profile.department eq \"Engineering\". Takes priority over `q`."),
    limit: int = Query(20, ge=1, le=200, description="Max results (Okta's own page-size ceiling)."),
):
    """Look up users in the Okta people directory. Requires at least one of `q` or `search` —
    this is a search, not a full-directory listing.
    """
    # Stripped before the guard below (and before use) — a whitespace-only value (e.g. " ")
    # is truthy in Python and would otherwise sail past "at least one required" straight into
    # an unintended broad/unfiltered lookup against Okta.
    q = q.strip() if q else None
    search = search.strip() if search else None
    if not q and not search:
        raise HTTPException(status_code=400, detail="At least one of `q` or `search` is required")

    try:
        okta_client = get_okta_directory_client()
    except OktaDirectoryNotConfigured:
        raise HTTPException(status_code=503, detail="Okta directory lookup is not configured")

    try:
        raw_users = await okta_client.search_users(q=q, search=search, limit=limit)
    except httpx.ConnectError:
        raise HTTPException(status_code=502, detail="Could not connect to Okta")
    except httpx.TimeoutException:
        raise HTTPException(status_code=504, detail="Okta did not respond within 10 seconds")
    except httpx.HTTPStatusError as exc:
        status_code = exc.response.status_code
        detail = exc.response.text[:300]
        if status_code == 400:
            raise HTTPException(status_code=400, detail=f"Okta rejected the request: {detail}")
        raise HTTPException(status_code=502, detail=f"Okta returned {status_code}: {detail}")
    except HTTPException:
        raise
    except Exception as e:
        logger.exception("okta_users_search_failed", error=_safe_log(e))
        raise HTTPException(status_code=500, detail=f"Okta directory lookup failed: {str(e)}")

    users = [_to_okta_user_summary(u) for u in raw_users]
    logger.info("okta_users_searched", result_count=len(users), has_q=bool(q), has_search=bool(search))
    return OktaUserSearchResponse(users=users)
