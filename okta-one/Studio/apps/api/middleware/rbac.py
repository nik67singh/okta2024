"""Studio RBAC — identity provisioning and authoring authorization (Phase 1).

Two halves, in dependency order:

1. **Provisioning** — turn a verified Okta JWT into a row in `studio_user`, idempotently.
   `studio_role_assignment.user_id` and `.granted_by` are both NOT NULL FKs into that table,
   so nothing about RBAC works until a human has an identity row.
2. **Authorization** — resolve that row into a `Principal`, then apply the decision order
   (design §5.3) through the `require_owner` / `require_super_admin` route dependencies.

The caller's `user_id` is ALWAYS derived from the verified token's `sub` claim. It is never
read from a header, query param or body, so it cannot be forged: a caller who edits their
request can change which token they present, but not which identity that token maps to.

`sub` is the resolution key rather than `email` for two reasons. It is stable across an email
change, which email obviously is not; and it is the platform-wide identity namespace — the
value `docs/business-events-glossary.md` calls `user_sub` and that `api/` keys thread ownership
off. Studio authoring identities and platform identities therefore line up without a
translation step.

Studio validates **id_tokens** (audience = client_id), where that identifier is the `sub`
claim; id_tokens carry no `uid`. Okta puts the same identifier in `uid` on org-AS **access
tokens**, where `sub` is the login instead — which is why `api/`'s bearer adapter and
`backend/agent/auth.py` both read `uid or sub`. Plain `sub` is correct HERE and only here; a
path that starts accepting access tokens must switch to `uid or sub` or it will silently key
identities off an email address.

Every decision is both computed and logged (see `_audit`), and a denial always blocks the
request — there is no shadow mode. The soak that used to gate this on STUDIO_RBAC_ENFORCE has
completed; enforcement is unconditional.

JWT verification is NOT reimplemented here — it stays in main.py, which owns the Studio
API's JWKS client and issuer/audience config. We call `main.extract_claims_from_jwt`, which
shares that machinery with `extract_user_email_from_jwt` and `extract_user_groups_from_jwt`
but returns the full claim set. The full set is required: `extract_user_email_from_jwt`
returns `email or sub` as one string, and an opaque `sub` written into the UNIQUE `email`
column would create a second identity row for the same human as soon as a token carrying a
real email arrived.
"""

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any, Callable, Dict, List, Optional, Tuple
from uuid import UUID

from fastapi import Depends, Header, HTTPException, Request
from sqlalchemy import (
    ARRAY,
    and_,
    any_,
    bindparam,
    cast,
    literal_column,
    or_,
    select,
    text,
    update,
)
from sqlalchemy.dialects.postgresql import UUID as PgUUID
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql import Select, func

import config
from feature_flags import flags

from config import UDP_RAG_ADMIN_GROUP
from database import EvalJob, Skill, StudioUser, get_db
from database import studio_rbac_policy as srp
from database import studio_role_assumption as assumption
from database import studio_role_assignment as sra
from enums import (
    StudioEntityType,
    StudioRbacAction,
    StudioRbacResource,
)
from observability import bind_context, get_logger

logger = get_logger(__name__)


def _extract_claims(authorization: Optional[str]) -> Optional[Dict[str, Any]]:
    """Verify the token via auth.py's JWT helper and return its claims, or None.

    An ImportError is deliberately NOT caught: that would mean the module failed to load,
    which is a deployment fault, and reporting it as 401 would send people looking at Okta.
    """
    from auth import extract_claims_from_jwt

    return extract_claims_from_jwt(authorization)


# user_sub -> {user_id, email, status, expiry}. Saves one indexed SELECT per request on the
# identity lookup. Mirrors middleware/fga_auth.py's cache shape.
#
# It caches IDENTITY ONLY — never roles. Ownership and super_admin are re-read from
# studio_role_assignment on every request. Caching them would reintroduce exactly the
# staleness window that §4.2 gives as the reason for not using FGA here: a builder who was
# just granted co-ownership has to see it on their very next request, not up to a TTL later.
_user_cache: Dict[str, Dict] = {}
USER_CACHE_TTL_SECONDS = 60

# Postgres auto-names the UNIQUE constraint on a single column `<table>_<column>_key`.
# The migration declares `user_sub TEXT UNIQUE`, so this is that constraint.
_USER_SUB_CONSTRAINT = "studio_user_user_sub_key"


class NoEmailClaim(Exception):
    """The token verified, but carries no usable `email` claim.

    Distinct from "not authenticated": the caller's token is genuine, the Okta app is
    misconfigured (the `email` scope is missing from the authorization server policy).
    Worth its own type so the route can say which of the two happened.
    """


@dataclass(frozen=True)
class Identity:
    """The subset of JWT claims that provisioning writes."""

    email: str  # already lower-cased and stripped
    user_sub: Optional[str]
    display_name: Optional[str]


def identity_from_claims(claims: Dict[str, Any]) -> Identity:
    """Pull the identity claims out of a verified token. Raises NoEmailClaim if absent.

    The `@` check is not validation for its own sake — it stops an opaque `sub` that
    happens to be sitting in the `email` claim from being stored as an address.
    """
    email = str(claims.get("email") or "").strip().lower()
    if not email or "@" not in email:
        raise NoEmailClaim(
            "verified token carries no usable 'email' claim "
            f"(claims present: {sorted(claims.keys())})"
        )

    display_name = str(claims.get("name") or "").strip()
    if not display_name:
        # Okta populates given_name/family_name even when `name` is absent.
        parts = [str(claims.get(k) or "").strip() for k in ("given_name", "family_name")]
        display_name = " ".join(p for p in parts if p).strip()

    # Plain `sub`, NOT `uid or sub`: Studio validates id_tokens, which carry the Okta user
    # identifier in `sub` and have no `uid` claim at all. This is the value the platform calls
    # user_sub. See the module docstring for the access-token case, where the two swap.
    user_sub = str(claims.get("sub") or "").strip()
    return Identity(
        email=email,
        user_sub=user_sub or None,
        display_name=display_name or None,
    )


def extract_identity(authorization: Optional[str]) -> Optional[Identity]:
    """Verify the Authorization header and return the identity it carries.

    Returns None when the token is missing/invalid/expired (⇒ 401). Raises NoEmailClaim
    when the token is genuine but has no email (⇒ also 401, different reason).
    """
    claims = _extract_claims(authorization)
    if claims is None:
        return None
    return identity_from_claims(claims)


def get_cached_user(user_sub: str) -> Optional[Tuple[UUID, str, str]]:
    """Return (user_id, email, status) for a cached user_sub, or None on miss/expiry."""
    entry = _user_cache.get(user_sub)
    if entry is None:
        return None
    if datetime.now() > entry["expiry"]:
        del _user_cache[user_sub]
        return None
    return entry["user_id"], entry["email"], entry["status"]


def set_cached_user(user_sub: str, user_id: UUID, email: str, status: str) -> None:
    _user_cache[user_sub] = {
        "user_id": user_id,
        "email": email,
        "status": status,
        "expiry": datetime.now() + timedelta(seconds=USER_CACHE_TTL_SECONDS),
    }


def invalidate_user(user_sub: str) -> None:
    """Drop a cached identity — call after deactivating a user or changing their email."""
    _user_cache.pop(user_sub, None)


async def provision_user(db: AsyncSession, identity: Identity) -> Tuple[UUID, str, bool]:
    """Create or refresh the caller's `studio_user` row. Returns (user_id, status, created).

    Implements design §4.3. The caller owns the commit.

    This always writes — it does NOT short-circuit on a cache hit. Recording the login is
    the point of the call, so skipping the write would silently stop `last_login_at` from
    advancing. The cache is populated as a side effect, for the read-heavy principal
    resolution path that comes later.

    `created` distinguishes a first-ever login from a returning user. It reads Postgres'
    `xmax` system column on the returned tuple: zero means the row was genuinely inserted,
    non-zero means the ON CONFLICT path updated an existing row. There is no other way to
    tell the two apart from a single upsert.
    """
    insert_stmt = pg_insert(StudioUser).values(
        email=identity.email,
        user_sub=identity.user_sub,
        display_name=identity.display_name,
        status="active",
    )
    stmt = insert_stmt.on_conflict_do_update(
        index_elements=[StudioUser.email],
        set_={
            "last_login_at": func.now(),
            # COALESCE both ways round on purpose: keep the sub we already trust, but
            # prefer a freshly supplied display name when we have one. Never overwrite a
            # known value with NULL. first_login_at is deliberately untouched.
            "user_sub": func.coalesce(StudioUser.user_sub, insert_stmt.excluded.user_sub),
            "display_name": func.coalesce(
                insert_stmt.excluded.display_name, StudioUser.display_name
            ),
        },
    ).returning(
        StudioUser.user_id,
        StudioUser.status,
        literal_column("(xmax = 0)").label("created"),
    )

    try:
        user_id, status, created = (await db.execute(stmt)).one()
    except IntegrityError as exc:
        if not _is_user_sub_conflict(exc):
            raise
        # Same person, new address: their email changed in Okta, so the INSERT collided on
        # the UNIQUE user_sub instead of on email, and ON CONFLICT (email) never fired.
        # This is exactly the case user_sub exists to survive, so follow the sub and move
        # the address rather than stranding them with a second row.
        #
        # The failed statement poisons the session, so the rollback is mandatory before
        # issuing another. Safe here because provisioning is the only work in this
        # transaction — do not fold other writes into this session ahead of it.
        await db.rollback()
        user_id, status = await _reassign_email(db, identity)
        created = False

    # Only cacheable when the token supplied a sub — the cache is keyed on it. A row
    # provisioned without one (e.g. a future backfill from created_by) simply pays the
    # identity SELECT until its owner next signs in and fills user_sub.
    if identity.user_sub:
        set_cached_user(identity.user_sub, user_id, identity.email, status)
    return user_id, status, bool(created)


async def _reassign_email(db: AsyncSession, identity: Identity) -> Tuple[UUID, str]:
    """Point an existing user_sub row at a new email address."""
    result = await db.execute(
        update(StudioUser)
        .where(StudioUser.user_sub == identity.user_sub)
        .values(
            email=identity.email,
            last_login_at=func.now(),
            display_name=func.coalesce(identity.display_name, StudioUser.display_name),
        )
        .returning(StudioUser.user_id, StudioUser.status)
    )
    row = result.one_or_none()
    if row is None:
        # The user_sub that just caused a unique violation is now gone — a concurrent
        # request changed it. Re-read by email; whichever request won, the row exists.
        existing = (
            await db.execute(
                select(StudioUser.user_id, StudioUser.status).where(
                    StudioUser.email == identity.email
                )
            )
        ).one()
        return existing[0], existing[1]

    logger.info(
        "studio_user_email_changed",
        target_user_id=str(row[0]),
        new_email=identity.email,
        matched_on="user_sub",
    )
    # The cached entry still carries the OLD email, and the cache is keyed on sub, so the
    # stale email would keep being served for up to a TTL. Drop it; the caller re-caches.
    if identity.user_sub:
        invalidate_user(identity.user_sub)
    return row[0], row[1]


def _is_user_sub_conflict(exc: IntegrityError) -> bool:
    """True when the IntegrityError is the user_sub UNIQUE violation specifically."""
    constraint = getattr(getattr(exc, "orig", None), "constraint_name", None)
    if constraint:
        return constraint == _USER_SUB_CONSTRAINT
    # asyncpg does not always surface constraint_name through SQLAlchemy's wrapper.
    return _USER_SUB_CONSTRAINT in str(exc)


# ═════════════════════════════════════════════════════════════════════════════
# Authorization — principal resolution and the §5.3 decision order
# ═════════════════════════════════════════════════════════════════════════════


@dataclass(frozen=True)
class Principal:
    """The authenticated caller.

    Entity ownership is deliberately NOT a field. A user may own thousands of entities and
    a request only ever touches one, so ownership is queried per-request against
    idx_sra_by_entity rather than preloaded.
    """

    user_id: UUID
    email: str
    is_super_admin: bool
    groups: list[str]
    is_reviewer: bool = False
    assumed_role: Optional[str] = None
    assumed_at: Optional[datetime] = None
    assumption_expires_at: Optional[datetime] = None

    @property
    def is_assuming_role(self) -> bool:
        return self.assumed_role is not None

    @property
    def actor_is_super_admin(self) -> bool:
        return self.is_assuming_role or self.is_super_admin

    @property
    def uses_real_entity_grants(self) -> bool:
        """Whether per-entity grants are read from the real user's rows.

        True outside an assumption, and for an assumed `owner`, which is an owner of exactly
        what the real user owns. The strict simulations (`skill_sme`, `any_user`) ignore real
        grants and own nothing.
        """
        return self.assumed_role in (None, "owner")

    def scoped_min_role(self, min_role: str) -> str:
        """`min_role`, raised to `owner` for an assumed owner.

        An assumed owner acts only through the real user's `owner` grants; a real `skill_sme`
        grant must not widen what the owner role can reach.
        """
        if self.assumed_role == "owner" and min_role == "skill_sme":
            return "owner"
        return min_role


_ASSUME_ROLE_ENVIRONMENTS = frozenset({"dev", "uat"})
# Mirrors config._DEPLOYED_ENVIRONMENTS: the tiers the local override can never apply to.
_DEPLOYED_ENVIRONMENTS = frozenset({"dev", "uat", "prod"})


def assume_role_enabled() -> bool:
    """Fail closed unless both the deploy tier and runtime flag allow assumptions.

    One exception, for local runs only: STUDIO_ASSUME_ROLE_LOCAL enables it outright when
    ENVIRONMENT is not a deployed tier, since no AppConfig agent runs locally to serve the
    flag. On dev/uat/prod the override is ignored and the flag stays the only switch.
    """
    environment = config.ENVIRONMENT.strip().lower()
    if environment not in _DEPLOYED_ENVIRONMENTS:
        return config.STUDIO_ASSUME_ROLE_LOCAL
    if environment not in _ASSUME_ROLE_ENVIRONMENTS:
        return False
    return flags().is_enabled("studio_assume_role_enabled", default=False)


async def _active_assumption(db: AsyncSession, actor_user_id: UUID):
    return (
        await db.execute(
            select(
                assumption.c.assumed_role,
                assumption.c.created_at,
                assumption.c.expires_at,
            )
            .where(
                assumption.c.actor_user_id == actor_user_id,
                assumption.c.revoked_at.is_(None),
                assumption.c.expires_at > func.now(),
            )
            .limit(1)
        )
    ).one_or_none()


def is_udp_rag_admin(principal: Principal) -> bool:
    """Check if principal is in the UDP RAG admin group."""
    return UDP_RAG_ADMIN_GROUP in principal.groups


def is_rag_admin_principal(principal: Principal) -> bool:
    """The UDP Data admin rule: super_admin role AND UDP_RAG_ADMIN_GROUP membership.

    Both halves are required for approve/reject on the data platform
    (`rag/routes.py::_require_udp_rag_admin`). Test RAG is group-only and uses
    `is_udp_rag_admin` via `rag_proxy.require_rag_admin`. Mirrored on the frontend by
    `canApproveUdpRagResources` in apps/web/src/lib/rag-groups.ts.
    """
    return principal.is_super_admin and is_udp_rag_admin(principal)


def can_view_document_identity(principal: Principal) -> bool:
    """Gate for seeing a document's title/link in a data source's document list.

    Looser than `is_rag_admin_principal`: either half qualifies (super_admin
    role OR UDP_RAG_ADMIN_GROUP membership), not both.
    """
    return principal.is_super_admin or is_udp_rag_admin(principal)


class Deactivated(Exception):
    """A known user whose row is not active. Refused with 401, never downgraded."""


class CannotAssumeRole(Exception):
    """The requested target cannot be used for a temporary role assumption."""


async def resolve_principal(db: AsyncSession, authorization: Optional[str]) -> Optional[Principal]:
    """Verified token -> Principal. None when unauthenticated. Raises Deactivated / NoEmailClaim.

    Resolution order (design §5.2), cheapest first:
      1. verify the token
      2. identity cache, keyed on `sub`
      3. SELECT by user_sub — indexed by studio_user_user_sub_key
      4. still nothing: provision. This is the "resolve OR provision" §5.2 asks for, and it
         doubles as the repair path for a row whose user_sub is NULL: provision_user upserts
         on email and COALESCEs the sub in, linking the row for every later request.

    A `sub`-only lookup would be wrong on its own, because a row can legitimately have no
    user_sub — anything a future created_by backfill inserts will. Step 4 covers that, and it
    is also why step 4 needs an email claim: an existing user resolves from `sub` alone, but a
    brand-new one cannot be created without an address.
    """
    claims = _extract_claims(authorization)
    if claims is None:
        return None

    user_sub = str(claims.get("sub") or "").strip()
    user_id = email = status = None

    if user_sub:
        cached = get_cached_user(user_sub)
        if cached is not None:
            user_id, email, status = cached
        else:
            row = (
                await db.execute(
                    select(StudioUser.user_id, StudioUser.email, StudioUser.status).where(
                        StudioUser.user_sub == user_sub
                    )
                )
            ).one_or_none()
            if row is not None:
                user_id, email, status = row
                set_cached_user(user_sub, user_id, email, status)

    if user_id is None:
        # Raises NoEmailClaim when the token has no address to key the upsert on.
        identity = identity_from_claims(claims)
        user_id, status, _ = await provision_user(db, identity)
        email = identity.email

    # Bound before the active check so the deny line for a deactivated user carries it too.
    bind_context(user_id=str(user_id))

    if status != "active":
        raise Deactivated(f"{email} is {status}")

    is_super_admin = await has_global_role(db, user_id, "super_admin")
    is_reviewer = await has_global_role(db, user_id, "reviewer")
    # Coerced to a list, not passed through: `is_udp_rag_admin` does `in principal.groups`,
    # which on a scalar claim would substring-match a similarly-prefixed group name.
    # Same rule as auth.extract_user_groups_from_jwt.
    groups = claims.get("groups") or []
    principal = Principal(
        user_id=user_id,
        email=email,
        is_super_admin=is_super_admin,
        is_reviewer=is_reviewer,
        groups=list(groups) if isinstance(groups, list) else [],
    )
    if not is_super_admin or not assume_role_enabled():
        return principal

    active = await _active_assumption(db, user_id)
    if active is None:
        return principal

    assumed_role, assumed_at, expires_at = active

    # Same identity, blank real groups (so is_udp_rag_admin can never fire while assuming),
    # and never a super admin: super_admin is not assumable, and the real grant must not
    # bypass per-entity checks while the actor is viewing as a lesser role.
    return Principal(
        user_id=user_id,
        email=email,
        is_super_admin=False,
        is_reviewer=False,
        groups=[],
        assumed_role=assumed_role,
        assumed_at=assumed_at,
        assumption_expires_at=expires_at,
    )


async def has_global_role(db: AsyncSession, user_id: UUID, role: str) -> bool:
    """True if the user holds a live global (entity-less) grant of `role`.

    Never cached — see the note on _user_cache. Served by uq_sra_live_global.
    """
    return (
        await db.execute(
            select(sra.c.user_id)
            .where(
                sra.c.user_id == user_id,
                sra.c.role == role,
                sra.c.entity_type.is_(None),
                sra.c.revoked_at.is_(None),
            )
            .limit(1)
        )
    ).scalar() is not None


_ASSUMABLE_ROLES = frozenset({"owner", "skill_sme", "any_user"})


async def start_role_assumption(
    db: AsyncSession,
    actor_user_id: UUID,
    role: str,
    *,
    duration: timedelta = timedelta(hours=1),
) -> tuple[str, datetime]:
    """Create or replace an actor's temporary simulation of a fixed role.

    `super_admin` is deliberately not assumable: a simulated super admin would bypass every
    per-entity ownership check, so the actor could act on entities they do not own.

    `role` validation here is belt-and-suspenders: FastAPI's Literal on the request model
    already rejects anything else with a 422 before this is called. There is no target user
    anymore, so there is nothing else here to validate.
    """
    if role not in _ASSUMABLE_ROLES:
        raise CannotAssumeRole(f"{role!r} is not a role that can be assumed.")

    now = datetime.now(timezone.utc)
    expires_at = now + duration
    await db.execute(
        pg_insert(assumption)
        .values(
            actor_user_id=actor_user_id,
            assumed_role=role,
            created_at=now,
            expires_at=expires_at,
        )
        .on_conflict_do_update(
            index_elements=[assumption.c.actor_user_id],
            index_where=assumption.c.revoked_at.is_(None),
            set_={
                "assumed_role": role,
                "created_at": now,
                "expires_at": expires_at,
            },
        )
    )
    return role, expires_at


async def stop_role_assumption(db: AsyncSession, actor_user_id: UUID) -> bool:
    """Revoke the actor's current assumption. Returns False when already reverted."""
    # TODO: Splunk owns the audit trail, so hard-delete reverted rows and configure pg_cron
    # (or the platform scheduler) to delete expired rows instead of retaining them here.
    result = await db.execute(
        update(assumption)
        .where(
            assumption.c.actor_user_id == actor_user_id,
            assumption.c.revoked_at.is_(None),
        )
        .values(revoked_at=func.now())
    )
    return result.rowcount > 0


async def is_owner(db: AsyncSession, user_id: UUID, entity_type: str, entity_id: str) -> bool:
    """True if the user holds a live `owner` grant on this specific entity.

    Never cached — a co-owner grant must take effect on the next request. Served by
    idx_sra_by_entity.
    """
    parsed = _as_uuid(entity_id)
    if parsed is None:
        return False
    return (
        await db.execute(
            select(sra.c.user_id)
            .where(
                sra.c.user_id == user_id,
                sra.c.role == "owner",
                sra.c.entity_type == entity_type,
                sra.c.entity_id == parsed,
                sra.c.revoked_at.is_(None),
            )
            .limit(1)
        )
    ).scalar() is not None


async def principal_is_owner(
    db: AsyncSession, principal: Principal, entity_type: str, entity_id: str
) -> bool:
    """Whether the effective principal owns an entity.

    A strictly simulated role (`skill_sme`, `any_user`) owns nothing. An assumed `owner`
    owns only what the real user owns.
    """
    if not principal.uses_real_entity_grants:
        return False
    return await is_owner(db, principal.user_id, entity_type, entity_id)


async def principal_owns_any(
    db: AsyncSession, principal: Principal, entity_type: str, entity_ids: Any
) -> bool:
    """owns_any for the effective principal — same simulation rules as principal_is_owner."""
    if not principal.uses_real_entity_grants:
        return False
    return await owns_any(db, principal.user_id, entity_type, entity_ids)


async def owns_any(
    db: AsyncSession, user_id: UUID, entity_type: str, entity_ids: Any
) -> bool:
    """True if the user owns AT LEAST ONE of `entity_ids` — the ANY quantifier of design R3.

    ANY, not ALL: the Stage 0 decision is that owning one of a multi-parent eval's Expert
    Agents is enough to act on that eval. The two are indistinguishable on a single-element
    list, so this is only ever visibly correct against a list of several.

    `entity_ids` is typed `Any` deliberately. Its real source is `eval_jobs.skill_ids`, a JSONB
    column with no CHECK constraint, so both a non-list and a list holding non-uuids are
    representable. Each fails closed:

    * not a list — including a `str`, which would otherwise iterate per character -> False
    * elements that do not parse as uuids are dropped rather than handed to the driver, which
      raises on a non-uuid in a uuid[] bind and would turn a genuine owner into a 500
    * nothing parseable left -> False, without a query. Empty is NOT vacuously true: an eval
      naming no parent has no ownership to derive, which §5.3 resolves to Super-Admin-only.

    One round trip whatever the list length, via `= ANY(uuid[])` served by idx_sra_by_entity.
    """
    if not isinstance(entity_ids, list):
        return False
    parsed = [u for u in (_as_uuid(v) for v in entity_ids) if u is not None]
    if not parsed:
        return False
    return (
        await db.execute(
            select(sra.c.user_id)
            .where(
                sra.c.user_id == user_id,
                sra.c.role == "owner",
                sra.c.entity_type == entity_type,
                # `= ANY(uuid[])` and NOT .in_(), which would expand to one bind per
                # element: a single array parameter keeps the round trip count and the
                # statement shape fixed however long the list is. The bind carries a real
                # list, not a "{a,b}" literal — asyncpg infers the parameter type from the
                # CAST and raises DataError when handed a string.
                sra.c.entity_id
                == any_(cast(bindparam("entity_ids", parsed), ARRAY(PgUUID(as_uuid=True)))),
                sra.c.revoked_at.is_(None),
            )
            .limit(1)
        )
    ).scalar() is not None


async def grant_owner(
    db: AsyncSession,
    user_id: UUID,
    entity_type: str,
    entity_id: str,
    granted_by: Optional[UUID] = None,
    role: str = "owner",
) -> bool:
    """Record `user_id` as holding `role` on an entity. True if newly granted, False if
    already live.

    `role` defaults to "owner" — every existing call site predates `skill_sme` and passes
    no role, so behavior for them is unchanged. The only other valid value today is
    "skill_sme" (see scope_shape's CHECK constraint, 202609240002) — a second per-skill
    grantable role with weaker rights than owner (used to gate Feedback reads; see
    require_policy()'s min_role='skill_sme' branch), sharing this same scoped-grant shape.
    Never "any_user"/"super_admin" here — "any_user" is not a valid studio_role_assignment
    role at all (only a studio_rbac_policy.min_role value), and "super_admin" grants are
    global (NULL entity_type/entity_id), which is what grant_super_admin is for instead.

    `granted_by` defaults to the target themselves, which is right for the create path this was
    written for — they created the entity, and there is no system principal to attribute it to
    (that seed migration was dropped). A co-owner grant passes the granting admin/owner instead,
    so the audit trail says who handed the role out; see grant_entity_owner.

    Does NOT commit. The caller's transaction owns this write, which is the point: §5.3 step 3
    requires the owner row to land in the SAME transaction as the entity insert, so a failure
    after the insert cannot leave an ownerless entity behind.

    ON CONFLICT DO NOTHING against uq_sra_live_scoped makes a retry harmless. Because that index
    is partial on `revoked_at IS NULL`, re-granting someone whose grant was revoked inserts a
    NEW row rather than colliding — the revoked one stays as history. The index is keyed on
    (user_id, role, entity_type, entity_id), so a skill_sme grant and an owner grant for the
    SAME (user, entity) are two independent rows — granting/revoking one never touches the other.

    A non-UUID `entity_id` raises — see _require_uuid. There is no safe fall-back for a write:
    storing a NULL entity_id would be a grant scoped to nothing that no ownership check can ever
    match.
    """
    result = await db.execute(
        pg_insert(sra)
        .values(
            user_id=user_id,
            role=role,
            entity_type=entity_type,
            entity_id=_require_uuid(entity_id, "grant_owner: entity_id"),
            granted_by=granted_by if granted_by is not None else user_id,
        )
        .on_conflict_do_nothing(
            index_elements=["user_id", "role", "entity_type", "entity_id"],
            # Restates uq_sra_live_scoped's partial predicate, which is what lets
            # Postgres infer that index rather than looking for a full one.
            index_where=sra.c.revoked_at.is_(None),
        )
    )
    return bool(result.rowcount)


async def grant_owners(
    db: AsyncSession, user_ids: list[UUID], entity_type: str, entity_id: str
) -> None:
    """Record multiple users as owners of a just-created entity. More efficient than grant_owner() in a loop.

    granted_by for each user is themselves — they were granted ownership, and there is no system
    principal to attribute it to (that seed migration was dropped).

    Does NOT commit. The caller's transaction owns this write, which is the point:
    requires the owner rows to land in the SAME transaction as the entity insert.

    ON CONFLICT DO NOTHING makes retries harmless. Uses batch INSERT in a single statement for
    efficiency — reduces DB roundtrips from N to 1 for N owners.
    """
    if not user_ids:
        return

    values = [
        {
            "user_id": uid,
            "role": "owner",
            "entity_type": entity_type,
            "entity_id": entity_id,
            "granted_by": uid,
        }
        for uid in user_ids
    ]

    stmt = pg_insert(sra).values(values)
    stmt = stmt.on_conflict_do_nothing(
        index_elements=["user_id", "role", "entity_type", "entity_id"],
        # Restates uq_sra_live_scoped's partial predicate, which is what lets
        # Postgres infer that index rather than looking for a full one.
        index_where=sra.c.revoked_at.is_(None),
    )

    await db.execute(stmt)


async def revoke_owners_not_in(
    db: AsyncSession, keep_user_ids: list[UUID], entity_type: str, entity_id: str
) -> None:
    """Soft-revoke every live owner grant on an entity EXCEPT those in `keep_user_ids`.

    Counterpart to grant_owners() for PATCH-style "set the owners list to exactly this" calls:
    grant_owners() is additive only, so without this, an owner dropped from a payload keeps
    editing/archiving/transitioning the entity forever via their stale studio_role_assignment row.

    Does NOT commit. The caller's transaction owns this write, same as grant_owners().
    """
    conditions = [
        sra.c.role == "owner",
        sra.c.entity_type == entity_type,
        sra.c.entity_id == entity_id,
        sra.c.revoked_at.is_(None),
    ]

    if keep_user_ids:
        conditions.append(sra.c.user_id.notin_(keep_user_ids))

    stmt = (
        update(sra).where(and_(*conditions)).values(revoked_at=func.now(), revoked_by=sra.c.user_id)
    )

    await db.execute(stmt)


# ═════════════════════════════════════════════════════════════════════════════
# Role management — the write side of grants, global (super_admin) and scoped (owner)
# ═════════════════════════════════════════════════════════════════════════════
#
# Read by rbac_routes.py. These raise domain exceptions rather than HTTPException so the
# policy lives here (where it cannot be forgotten by a new caller) while the status-code
# mapping stays in the router.


class NoSuchUser(Exception):
    """No studio_user row for the given user_id."""


class NotASuperAdmin(Exception):
    """The target holds no live global super_admin grant, so there is nothing to revoke."""


class NotAReviewer(Exception):
    """The target holds no live global reviewer grant, so there is nothing to revoke."""


class CannotRevokeReviewer(Exception):
    """Only the grant creator or a Super Admin may revoke a reviewer grant."""


class TargetDeactivated(Exception):
    """Refusing to grant to a user whose row is not active."""


class CannotRevokeSelf(Exception):
    """A Super Admin may not revoke their own grant."""


class LastSuperAdmin(Exception):
    """Refusing to revoke the only remaining Super Admin."""


class NotAnOwner(Exception):
    """The target holds no live `owner` grant on this entity, so there is nothing to revoke."""


class LastOwner(Exception):
    """Refusing to revoke the only remaining ACTIVE owner of an entity."""


class UnsupportedEntityType(Exception):
    """No owner grants can be managed for this entity_type — see owner_managed_entity_types."""


async def provision_user_by_email(db: AsyncSession, email: str) -> Tuple[UUID, str, bool]:
    """Get or create a studio_user row from an email alone. Returns (user_id, status, created).

    The counterpart to provision_user, for a target who has presented no token — the person
    being granted a role may never have opened Studio. This is precisely why studio_user keeps a
    surrogate user_id instead of keying on the token's `sub`: a grant needs an FK target that
    can exist before any claim does.

    `user_sub` and `display_name` are left NULL; the COALESCE in provision_user fills them on
    that person's first login, which also links this row to their token.

    Caveat worth knowing: `first_login_at` is NOT NULL and defaults to now(), so for a row
    created here it reads as the grant time rather than a real login. The alternative — making
    the column nullable — costs more than the imprecision does.

    Does NOT commit; the caller's transaction owns the write.
    """
    insert_stmt = pg_insert(StudioUser).values(email=email.strip().lower(), status="active")
    stmt = insert_stmt.on_conflict_do_update(
        index_elements=[StudioUser.email],
        # A no-op SET, purely so RETURNING yields a row on the conflict path too.
        set_={"email": insert_stmt.excluded.email},
    ).returning(
        StudioUser.user_id,
        StudioUser.status,
        literal_column("(xmax = 0)").label("created"),
    )
    user_id, status, created = (await db.execute(stmt)).one()
    return user_id, status, bool(created)


async def provision_emails(
    db: AsyncSession, emails: list[str]
) -> dict[str, tuple[UUID, str, bool]]:
    """Get or create studio_user rows for multiple emails in batch. Returns dict of email -> (user_id, status, created).

    More efficient than calling provision_user_by_email() in a loop for multiple emails.
    Idempotent: re-running with the same emails produces no new rows.

    The counterpart to provision_user, for targets who have presented no token — people
    being granted a role may never have opened Studio. This is precisely why studio_user keeps a
    surrogate user_id instead of keying on the token's `sub`: a grant needs an FK target that
    can exist before any claim does.

    `user_sub` and `display_name` are left NULL; the COALESCE in provision_user fills them on
    that person's first login, which also links this row to their token.

    Caveat: `first_login_at` defaults to now(), so for rows created here it reads as the provision
    time rather than a real login. The alternative — making the column nullable — costs more.

    Does NOT commit; the caller's transaction owns the write.
    """
    if not emails:
        return {}

    normalized = {e.strip().lower() for e in emails if e}
    if not normalized:
        return {}

    insert_stmt = pg_insert(StudioUser).values(
        [{"email": e, "status": "active"} for e in normalized]
    )
    stmt = insert_stmt.on_conflict_do_update(
        index_elements=[StudioUser.email],
        set_={"email": insert_stmt.excluded.email},
    ).returning(
        StudioUser.email,
        StudioUser.user_id,
        StudioUser.status,
        literal_column("(xmax = 0)").label("created"),
    )

    result_map = {}
    for e, user_id, status, created in (await db.execute(stmt)).all():
        result_map[e] = (user_id, status, bool(created))
    return result_map


async def grant_super_admin(db: AsyncSession, target_user_id: UUID, granted_by: UUID) -> bool:
    """Grant the global super_admin role. True if newly granted, False if already live.

    Idempotent via uq_sra_live_global — the partial unique index over (user_id, role) where the
    grant is live and global. The inference predicate is restated so Postgres picks that index
    and not uq_sra_live_scoped.

    Refuses a deactivated target: resolve_principal raises Deactivated for them regardless, so
    the grant would never take effect and the admin list would display a role that does nothing.
    """
    status = (
        await db.execute(select(StudioUser.status).where(StudioUser.user_id == target_user_id))
    ).scalar_one_or_none()
    if status is None:
        raise NoSuchUser(str(target_user_id))
    if status != "active":
        raise TargetDeactivated(f"user is {status}")

    result = await db.execute(
        pg_insert(sra)
        .values(
            user_id=target_user_id,
            role="super_admin",
            entity_type=None,
            entity_id=None,
            granted_by=granted_by,
        )
        .on_conflict_do_nothing(
            index_elements=["user_id", "role"],
            index_where=and_(sra.c.revoked_at.is_(None), sra.c.entity_type.is_(None)),
        )
    )
    return bool(result.rowcount)


async def revoke_super_admin(db: AsyncSession, target_user_id: UUID, revoked_by: UUID) -> None:
    """Soft-revoke the global super_admin role. Raises rather than returning a status.

    Two guards, both here rather than in the router so a future caller cannot skip them:

    * **Self-revoke is refused.** A one-click accident in a UI otherwise demotes the person
      holding the console, and with the runbook-SQL bootstrap there is no in-app way back.
    * **The last live Super Admin cannot be revoked.** There is no STUDIO_BOOTSTRAP_ADMINS
      floor, so zero admins means admin is unreachable until someone runs SQL against the
      database directly.

    The count is taken under `FOR UPDATE` over the live global grants, and that lock is the
    whole correctness argument. A plain count-then-update is not enough: under READ COMMITTED
    two concurrent revokes each see 2 remaining, each conclude they are not the last, and both
    commit — leaving zero admins, which is the exact lockout this guard exists to prevent. The
    lock serializes them so the second transaction re-reads 1 and is refused.

    Does NOT commit; the caller's transaction owns the write.
    """
    if target_user_id == revoked_by:
        raise CannotRevokeSelf(str(target_user_id))

    live = (
        (
            await db.execute(
                select(sra.c.user_id)
                .where(
                    sra.c.role == "super_admin",
                    sra.c.entity_type.is_(None),
                    sra.c.revoked_at.is_(None),
                )
                .with_for_update()
            )
        )
        .scalars()
        .all()
    )

    if target_user_id not in live:
        # Distinguish "no such person" from "that person is not an admin" — a UI showing a
        # stale list needs to tell those apart.
        exists = (
            await db.execute(select(StudioUser.user_id).where(StudioUser.user_id == target_user_id))
        ).scalar_one_or_none()
        if exists is None:
            raise NoSuchUser(str(target_user_id))
        raise NotASuperAdmin(str(target_user_id))

    if len(live) <= 1:
        raise LastSuperAdmin(str(target_user_id))

    await db.execute(
        update(sra)
        .where(
            sra.c.user_id == target_user_id,
            sra.c.role == "super_admin",
            sra.c.entity_type.is_(None),
            sra.c.revoked_at.is_(None),
        )
        .values(revoked_at=func.now(), revoked_by=revoked_by)
    )


async def list_super_admins(db: AsyncSession) -> list:
    """Every live global super_admin grant, with who granted it. Served by uq_sra_live_global."""
    ra = sra.alias("ra")
    u = StudioUser.__table__.alias("u")
    g = StudioUser.__table__.alias("g")
    return (
        await db.execute(
            select(
                u.c.user_id,
                u.c.email,
                u.c.display_name,
                u.c.status,
                ra.c.granted_at,
                # Labelled because u.email is already in the row; the routes read these
                # by attribute name.
                g.c.email.label("granted_by_email"),
            )
            .select_from(
                ra.join(u, u.c.user_id == ra.c.user_id)
                # Outer join: granted_by is NOT NULL, but a row seeded by runbook SQL points
                # at a user that a later cleanup could have removed. Prefer a missing grantor
                # over dropping the admin from the list.
                .outerjoin(g, g.c.user_id == ra.c.granted_by)
            )
            .where(
                ra.c.role == "super_admin",
                ra.c.entity_type.is_(None),
                ra.c.revoked_at.is_(None),
            )
            .order_by(u.c.email)
        )
    ).all()


async def grant_reviewer(db: AsyncSession, target_user_id: UUID, granted_by: UUID) -> bool:
    """Grant the global reviewer role. True if newly granted, False if already live."""
    status = (
        await db.execute(select(StudioUser.status).where(StudioUser.user_id == target_user_id))
    ).scalar_one_or_none()
    if status is None:
        raise NoSuchUser(str(target_user_id))
    if status != "active":
        raise TargetDeactivated(f"user is {status}")

    result = await db.execute(
        pg_insert(sra)
        .values(
            user_id=target_user_id,
            role="reviewer",
            entity_type=None,
            entity_id=None,
            granted_by=granted_by,
        )
        .on_conflict_do_nothing(
            index_elements=["user_id", "role"],
            index_where=and_(sra.c.revoked_at.is_(None), sra.c.entity_type.is_(None)),
        )
    )
    return bool(result.rowcount)


async def revoke_reviewer(
    db: AsyncSession,
    target_user_id: UUID,
    revoked_by: UUID,
    *,
    allow_any: bool = False,
) -> None:
    """Soft-revoke a global reviewer grant."""
    conditions = [
        sra.c.user_id == target_user_id,
        sra.c.role == "reviewer",
        sra.c.entity_type.is_(None),
        sra.c.revoked_at.is_(None),
    ]
    if not allow_any:
        conditions.append(sra.c.granted_by == revoked_by)
    result = await db.execute(
        update(sra)
        .where(*conditions)
        .values(revoked_at=func.now(), revoked_by=revoked_by)
    )
    if result.rowcount:
        return

    exists = (
        await db.execute(select(StudioUser.user_id).where(StudioUser.user_id == target_user_id))
    ).scalar_one_or_none()
    if exists is None:
        raise NoSuchUser(str(target_user_id))
    if not allow_any:
        live_reviewer = (
            await db.execute(
                select(sra.c.user_id).where(
                    sra.c.user_id == target_user_id,
                    sra.c.role == "reviewer",
                    sra.c.entity_type.is_(None),
                    sra.c.revoked_at.is_(None),
                )
            )
        ).scalar_one_or_none()
        if live_reviewer is not None:
            raise CannotRevokeReviewer(str(target_user_id))
    raise NotAReviewer(str(target_user_id))


async def list_reviewers(db: AsyncSession) -> list:
    """Every user with a live global reviewer grant."""
    ra = sra.alias("ra")
    u = StudioUser.__table__.alias("u")
    g = StudioUser.__table__.alias("g")
    return (
        await db.execute(
            select(
                u.c.user_id,
                u.c.email,
                u.c.display_name,
                u.c.status,
                ra.c.granted_at,
                ra.c.granted_by,
                g.c.email.label("granted_by_email"),
            )
            .select_from(
                ra.join(u, u.c.user_id == ra.c.user_id).outerjoin(g, g.c.user_id == ra.c.granted_by)
            )
            .where(
                ra.c.role == "reviewer",
                ra.c.entity_type.is_(None),
                ra.c.revoked_at.is_(None),
            )
            .order_by(u.c.email)
        )
    ).all()


async def search_users(db: AsyncSession, query: str, limit: int = 20) -> list:
    """Typeahead over studio_user by email or display name, flagged with super_admin status.

    This is NOT a directory: it only finds people who already have a studio_user row, i.e. who
    have signed in or been granted a role. Promoting someone who has never opened Studio goes
    through provision_user_by_email instead, which is why the grant endpoint takes a raw email.
    """
    # Escape LIKE metacharacters so a user typing '%' or '_' searches for that literal rather
    # than matching everything. Backslash first, or it double-escapes the ones added after it.
    escaped = query.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    pattern = f"%{escaped}%"
    u = StudioUser.__table__.alias("u")
    ra = sra.alias("ra")
    return (
        await db.execute(
            select(
                u.c.user_id,
                u.c.email,
                u.c.display_name,
                u.c.status,
                select(ra.c.user_id)
                .where(
                    ra.c.user_id == u.c.user_id,
                    ra.c.role == "super_admin",
                    ra.c.entity_type.is_(None),
                    ra.c.revoked_at.is_(None),
                )
                .exists()
                .label("is_super_admin"),
            )
            .where(
                or_(
                    u.c.email.ilike(pattern, escape="\\"),
                    func.coalesce(u.c.display_name, "").ilike(pattern, escape="\\"),
                )
            )
            .order_by(u.c.email)
            .limit(limit)
        )
    ).all()


# ─── scoped (owner) grants ───────────────────────────────────────────────────
#
# The co-ownership half of role management, served by require_entity_owner: an owner of an
# entity may hand ownership of that same entity to someone else, and take it back. Sibling of
# the super_admin trio above, and deliberately shaped like it — status check before grant, soft
# revoke under a FOR UPDATE lock, domain exceptions rather than HTTPException.
#
# Two things differ from the global case, both because the scope is narrower:
#
#   * There is no CannotRevokeSelf. Renouncing your own ownership of one entity is a legitimate
#     act — you are not holding the console, and the last-owner guard below already stops the
#     case that would strand the entity. (A Super Admin revoking themselves globally has no way
#     back short of runbook SQL, which is why that one is refused.)
#   * The floor counts ACTIVE owners only. See revoke_entity_owner.
#
# `entity_type` is never taken on trust: every caller reaches these through the
# require_entity_owner guard, which rejects a type absent from _ENTITY_EXISTS before any of
# this runs. Passing an unregistered type here would write a grant no existence check can ever
# 404 against.


async def grant_entity_owner(
    db: AsyncSession,
    target_user_id: UUID,
    entity_type: str,
    entity_id: str,
    granted_by: UUID,
    role: str = "owner",
) -> bool:
    """Grant `role` on one entity. True if newly granted, False if the target already had it.

    `role` defaults to "owner"; every pre-existing call site is unaffected. Pass
    role="skill_sme" for the weaker, Feedback-scoped grant — see grant_owner's docstring
    for why that's the only other valid value here.

    Idempotent via grant_owner's ON CONFLICT against uq_sra_live_scoped.

    Refuses a deactivated target for the same reason grant_super_admin does: resolve_principal
    raises Deactivated for them regardless, so the grant would never take effect and the owner
    list would display a role that does nothing.

    Does NOT commit; the caller's transaction owns the write.
    """
    status = (
        await db.execute(select(StudioUser.status).where(StudioUser.user_id == target_user_id))
    ).scalar_one_or_none()
    if status is None:
        raise NoSuchUser(str(target_user_id))
    if status != "active":
        raise TargetDeactivated(f"user is {status}")

    return await grant_owner(
        db, target_user_id, entity_type, entity_id, granted_by=granted_by, role=role
    )


async def revoke_entity_owner(
    db: AsyncSession,
    target_user_id: UUID,
    entity_type: str,
    entity_id: str,
    revoked_by: UUID,
    role: str = "owner",
) -> None:
    """Soft-revoke a `role` grant on one entity. Raises rather than returning a status.

    `role` defaults to "owner"; every pre-existing call site is unaffected. Pass
    role="skill_sme" to revoke the weaker, Feedback-scoped grant instead — see
    grant_owner's docstring for why that's the only other valid value here.

    One guard, and it is the whole reason this is not a bare UPDATE: **the last ACTIVE owner
    cannot be revoked.** An ownerless entity is actionable by Super Admin alone — it drops out of
    every /access inventory and no builder can edit it again — and grant_owner's contract already
    treats "no ownerless entity" as an invariant worth putting inside a transaction to protect.

    **This floor applies ONLY when role="owner".** It is NOT part of the generalized
    behavior — skill_sme has no equivalent "last SME" floor, deliberately: losing every
    skill_sme grant on a skill is not a lockout the way losing every owner is, because the
    owners (who always exist, by the very floor this docstring describes) can still act on
    the entity and re-grant skill_sme to someone. So for role="skill_sme" this function
    revokes unconditionally once the target is confirmed to hold a live grant, with no
    holder-count check at all.

    The holder set is read under `FOR UPDATE`, and that lock is the correctness argument, exactly
    as in revoke_super_admin. A plain count-then-update is not enough: under READ COMMITTED two
    concurrent revokes each see 2 owners, each conclude they are not the last, and both commit —
    leaving the entity ownerless, which is the precise outcome this guard exists to prevent. The
    lock serializes them so the second transaction re-reads 1 and is refused. (For role="owner"
    only — see above; a skill_sme revoke still takes this same lock for simplicity/consistency of
    the read, it just never acts on the active-count it produces.)

    `FOR UPDATE OF ra` locks the GRANT rows only. Widening it to the joined studio_user rows
    would make every co-owner revoke contend with provision_user's upsert, i.e. with those
    people's logins, for no benefit — their status is read, never written, here.

    **The floor counts active owners, not live grants** — a deliberate divergence from
    revoke_super_admin, which counts grants regardless of holder status. A deactivated owner
    cannot act on the entity at all (resolve_principal raises Deactivated for them), so counting
    them would let the guard be satisfied by someone who can never use the grant, leaving the
    entity effectively ownerless while the check reports success. The corollary: revoking a
    deactivated owner always succeeds, because it cannot lower the active count.

    Does NOT commit; the caller's transaction owns the write.
    """
    target_entity_id = _require_uuid(entity_id, "revoke_entity_owner: entity_id")
    # Inner join, not outer: user_id is a NOT NULL FK into studio_user, so every live grant has an
    # identity row. Unlike list_super_admins' grantor join, there is nothing to be lenient about.
    ra = sra.alias("ra")
    u = StudioUser.__table__.alias("u")
    holders = (
        await db.execute(
            select(ra.c.user_id, u.c.status)
            .select_from(ra.join(u, u.c.user_id == ra.c.user_id))
            .where(
                ra.c.role == role,
                ra.c.entity_type == entity_type,
                ra.c.entity_id == target_entity_id,
                ra.c.revoked_at.is_(None),
            )
            # of=ra keeps the lock on the grant rows — see the docstring.
            .with_for_update(of=ra)
        )
    ).all()

    live = {row[0] for row in holders}
    if target_user_id not in live:
        # Distinguish "no such person" from "that person does not own this" — a UI showing a
        # stale owner list needs to tell those apart.
        exists = (
            await db.execute(select(StudioUser.user_id).where(StudioUser.user_id == target_user_id))
        ).scalar_one_or_none()
        if exists is None:
            raise NoSuchUser(str(target_user_id))
        raise NotAnOwner(str(target_user_id))

    # The "last active holder cannot be revoked" floor — owner-only, see docstring.
    if role == "owner":
        active = {row[0] for row in holders if row[1] == "active"}
        if target_user_id in active and len(active) <= 1:
            raise LastOwner(str(target_user_id))

    await db.execute(
        update(sra)
        .where(
            sra.c.user_id == target_user_id,
            sra.c.role == role,
            sra.c.entity_type == entity_type,
            sra.c.entity_id == target_entity_id,
            sra.c.revoked_at.is_(None),
        )
        .values(revoked_at=func.now(), revoked_by=revoked_by)
    )


async def list_entity_owners(
    db: AsyncSession, entity_type: str, entity_id: str, role: str = "owner"
) -> list:
    """Every live `role` grant on one entity, with who granted it. Served by idx_sra_by_entity.

    `role` defaults to "owner"; every pre-existing call site is unaffected. Pass
    role="skill_sme" to list the weaker, Feedback-scoped grant instead — see grant_owner's
    docstring for why that's the only other valid value here. The two lists are always
    disjoint by construction, never a shared row: uq_sra_live_scoped is keyed on
    (user_id, role, entity_type, entity_id), so a user who holds both grants on the same
    entity has two separate rows, one per role, each surfaced only by its own role's call.

    Includes deactivated holders. They cannot act on the entity, but they still hold the grant,
    and hiding them would leave an owner list you cannot revoke from — the row would be absent
    while DELETE on it kept succeeding.
    """
    ra = sra.alias("ra")
    u = StudioUser.__table__.alias("u")
    g = StudioUser.__table__.alias("g")
    return (
        await db.execute(
            select(
                u.c.user_id,
                u.c.email,
                u.c.display_name,
                u.c.status,
                ra.c.granted_at,
                g.c.email.label("granted_by_email"),
            )
            .select_from(
                ra.join(u, u.c.user_id == ra.c.user_id)
                # Outer join, for the reason given in list_super_admins: granted_by is NOT NULL,
                # but a row seeded by runbook SQL can point at a since-removed user. Prefer a
                # missing grantor over dropping the owner from the list.
                .outerjoin(g, g.c.user_id == ra.c.granted_by)
            )
            .where(
                ra.c.role == role,
                ra.c.entity_type == entity_type,
                ra.c.entity_id == _require_uuid(entity_id, "list_entity_owners: entity_id"),
                ra.c.revoked_at.is_(None),
            )
            .order_by(u.c.email)
        )
    ).all()


async def active_owners_by_entity(
    db: AsyncSession, entity_type: str, entity_ids: Any
) -> Dict[str, list]:
    """Active `owner` holders for many entities at once, grouped by entity id (as a string).

    The bulk, read-surface counterpart to list_entity_owners. Both surfaces exist by intent and
    they differ on one row deliberately:

    * list_entity_owners is the MANAGEMENT list, behind the owner-gated
      /api/rbac/entities/{type}/{id}/owners. It includes deactivated holders because they still
      hold the grant, and a row you cannot see but can still DELETE is the worse failure.
    * this is the DISPLAY list, embedded in entity read payloads (SkillResponse). Nothing is
      revoked from it, so a deactivated holder is noise: they cannot act on the entity, and
      naming them in "who owns this" would answer a question nobody asked. Filtered to
      `status = 'active'`.

    Neither is an authorization decision — is_owner alone answers that, and it does not consult
    this. Note that embedding the result in an entity read payload puts the ownership graph on
    whatever guard that route carries, which for the skill reads is any active user rather than
    the owner-only guard the management route uses.

    Grouped rather than flat so a caller assembling N responses does one query, not N. Absent
    keys mean no active owner; callers should default to an empty list rather than expecting one.

    `entity_ids` is typed `Any` for the same reason as owns_any: the guarantees on the caller's
    id list are weak. A non-list (a bare `str` would otherwise iterate per character) and
    unparseable elements degrade to no-result rather than reaching the driver, which raises on a
    non-uuid in a uuid[] bind.

    One round trip whatever the list length, served by idx_sra_by_entity. Never cached, for the
    reason on is_owner.
    """
    if not isinstance(entity_ids, list):
        return {}
    # Unparseable ids are dropped rather than raised on: they cannot name a live entity, and this
    # feeds a display field where degrading beats a 500 on the catalog read.
    parsed = [u for u in (_as_uuid(v) for v in entity_ids) if u is not None]
    if not parsed:
        return {}

    ra = sra.alias("ra")
    u = StudioUser.__table__.alias("u")
    rows = (
        await db.execute(
            select(
                ra.c.entity_id,
                u.c.user_id,
                u.c.email,
                u.c.display_name,
                u.c.status,
            )
            .select_from(ra.join(u, u.c.user_id == ra.c.user_id))
            .where(
                ra.c.role == "owner",
                ra.c.entity_type == entity_type,
                # `= ANY(uuid[])` and NOT .in_(), so the round trip count and the statement
                # shape stay fixed however many entities the caller is assembling. See the
                # longer note in owns_any on why the bind carries a real list.
                ra.c.entity_id
                == any_(cast(bindparam("owner_entity_ids", parsed), ARRAY(PgUUID(as_uuid=True)))),
                ra.c.revoked_at.is_(None),
                u.c.status == "active",
            )
            # Stable order within each entity, so a UI diffing successive responses sees no
            # phantom changes.
            .order_by(ra.c.entity_id, u.c.email)
        )
    ).all()

    grouped: Dict[str, list] = {}
    for row in rows:
        grouped.setdefault(str(row.entity_id), []).append(row)
    return grouped


# Existence lookups for the 404-before-403 rule, per entity type. Adding an entity type is
# one entry here.
#
# Statement BUILDERS rather than fixed statements, because each one needs the id bound in.
# Building a `select()` keeps them independent of any particular set of ORM models, which is
# the property the previous SQL-string version was after: a type whose table lives in another
# database can be added by selecting from a Table declared for it, without that table having to
# be part of this app's mapper configuration.
#
# Keyed by StudioEntityType, so a key that names no DB label cannot be written; the lookups
# below still pass the raw string off a path param, which resolves to the same entry because
# the enum carries a `str` mixin. Both halves are pinned by tests/test_studio_enums.py.
_ENTITY_EXISTS: Dict[StudioEntityType, Callable[[UUID], Select]] = {
    StudioEntityType.Skill: lambda entity_id: select(Skill.skill_id).where(
        Skill.skill_id == entity_id, Skill.deleted_at.is_(None)
    ),
}

# The same knowledge in bulk, for the ownership inventory below. Sibling of _ENTITY_EXISTS: that
# one answers "does this one id exist" for the 404-before-403 rule, this one narrows a whole grant
# list to the entities still alive. Takes a list of uuids and returns the live subset, so adding
# an entity type is one entry in each map.
_LIVE_ENTITY_IDS: Dict[StudioEntityType, Callable[[List[UUID]], Select]] = {
    StudioEntityType.Skill: lambda entity_ids: select(Skill.skill_id).where(
        Skill.skill_id
        == any_(cast(bindparam("entity_ids", entity_ids), ARRAY(PgUUID(as_uuid=True)))),
        Skill.deleted_at.is_(None),
    ),
}


def _as_uuid(value: Any) -> Optional[UUID]:
    """Parse a path param as a UUID, or None if it isn't one."""
    try:
        return UUID(str(value))
    except (ValueError, AttributeError, TypeError):
        return None


def _require_uuid(value: Any, field: str) -> UUID:
    """Parse a UUID, raising rather than returning None.

    For the paths where None is not a usable answer. `column == None` compiles to `IS NULL`, so
    feeding an unparsed value into a comparison would not fail — it would quietly ask a different
    question (match the rows whose entity_id is NULL) and, on a write, store a grant scoped to
    nothing. Raising keeps the old behaviour of the SQL cast, which also refused garbage; only
    the error is clearer.

    Read paths that can fail closed use _as_uuid and return False instead. That difference is
    deliberate: a denied answer is safe, a wrong-question answer is not.
    """
    parsed = _as_uuid(value)
    if parsed is None:
        raise ValueError(f"{field} is not a UUID: {value!r}")
    return parsed


def owner_managed_entity_types() -> frozenset:
    """Entity types whose `owner` grants can be managed over HTTP (require_entity_owner).

    Derived from _ENTITY_EXISTS rather than listed separately, and that coupling is the
    point: without an existence check there is no 404-before-403, so a route taking the type as
    a path param could not serve it safely — it would answer 403 for ids that do not exist and
    become the enumeration oracle §5.3 step 3 is there to close.

    Computed per call, not cached in a module constant, so it cannot go stale against the
    registry — same single-source-of-truth reasoning as owned_entity_ids grouping off the enum
    values it actually finds.

    `eval` is absent and must stay absent: evals carry no owner rows at all and derive
    permission from their parent Expert Agents (see require_eval_owner), so a grant written
    against one would invent a source of truth nothing reads.
    """
    return frozenset(_ENTITY_EXISTS)


async def entity_exists(db: AsyncSession, entity_type: str, entity_id: str) -> bool:
    build = _ENTITY_EXISTS.get(entity_type)
    if build is None:
        # Refuse to guess. Returning True would silently turn a 404 into a 403 and leak
        # whether the id is real; returning False would 404 every valid request.
        raise NotImplementedError(
            f"no existence check registered for entity_type={entity_type!r} — "
            "add it to _ENTITY_EXISTS"
        )
    # A path param that isn't a UUID cannot name an existing row. Check before the query:
    # a uuid comparison against garbage raises in Postgres, which would surface as a 500
    # instead of the 404 this case deserves.
    parsed = _as_uuid(entity_id)
    if parsed is None:
        return False
    return (await db.execute(build(parsed))).scalar() is not None


# ═════════════════════════════════════════════════════════════════════════════
# Ownership inventory — the capability payload of GET /api/rbac/access (§5.5)
# ═════════════════════════════════════════════════════════════════════════════
#
# The set-level counterpart to the per-request guards: is_owner answers "may this caller act on
# THIS entity", these answer "which entities may they act on at all", so the UI can render edit
# affordances without probing each row for a 403.
#
# Presentation only, on the same terms as eval_permissions: nothing here is an authorization
# decision, and every write is re-decided by require_owner / require_eval_owner. The two must not
# disagree, though — an id reported here that the guard then refuses produces a button that fails
# on click, which is the §5.4 failure this payload exists to prevent.


async def _live_entity_ids(db: AsyncSession, entity_type: str, entity_ids: List[str]) -> List[str]:
    """`entity_ids` minus the ones whose entity is gone, order preserved.

    Needed because a grant outlives its entity: delete_skill (main.py) soft-deletes and does not
    revoke, so an unfiltered inventory would hand the UI Expert Agents that no longer exist.

    An entity type with no registered filter passes through UNFILTERED, with a warning.
    Deliberately unlike entity_exists, which raises rather than guess: there a guess changes an
    authorization decision, here it changes a hint that every write re-decides anyway — and a 500
    on the endpoint the UI boots from is the worse failure. The warning is how the gap gets
    noticed before someone builds on the stale ids.
    """
    build = _LIVE_ENTITY_IDS.get(entity_type)
    if build is None:
        # Add the entity type to _LIVE_ENTITY_IDS to fix.
        logger.warning(
            "rbac_ownership_live_filter_missing",
            entity_type=str(entity_type),
            unfiltered_grant_count=len(entity_ids),
        )
        return list(entity_ids)
    # The ids arrive as strings (owned_entity_ids stringifies them) but the bind is a uuid[], so
    # parse them back. Unparseable ones are dropped rather than raised on, consistent with this
    # function degrading rather than failing: they came out of a uuid column, so this filters
    # nothing in practice, and an id that cannot be a uuid cannot name a live entity either.
    parsed = [u for u in (_as_uuid(v) for v in entity_ids) if u is not None]
    if not parsed:
        return []
    # A real list, not a "{a,b}" literal — see the note in owns_any.
    rows = (await db.execute(build(parsed))).all()
    live = {str(r[0]) for r in rows}
    return [entity_id for entity_id in entity_ids if entity_id in live]


async def owned_entity_ids(db: AsyncSession, user_id: UUID) -> Dict[str, List[str]]:
    """Every live `owner` grant this user holds, grouped by entity type.

    Grouped generically off whatever `studio_entity_type` values the rows carry rather than
    against a list of the types this code knows about, so `tool` and `udp_data_source` grants
    appear the day they are first written. StudioEntityType mirrors that enum, and is deliberately
    NOT used to filter here: nothing verifies the mirror against the migration that owns the DB
    type, so a label added by a revision newer than this build is absent from the enum, and
    filtering through it would silently drop those grants out of the inventory instead of merely
    leaving them unnamed in Python. Keys are therefore plain strings.

    Every id here is a real `owner` row. Nothing is derived — there is no second pass turning
    owned skills into the evals that name them, because eval ownership is asked per-eval at the
    point of action and never listed (see require_eval_owner).

    Reports REAL grants only, including for a Super Admin. Their role already lets them act on
    everything and the caller of this function knows it (`Principal.is_super_admin`), so
    enumerating the catalog here would both be unbounded and claim grants that do not exist —
    the same honesty rule eval_permissions follows for `isOwner`.

    Never cached, for the reason on is_owner: a co-owner grant has to take effect on the next
    request. One query for the grants, plus one per distinct entity type for liveness.
    """
    rows = (
        await db.execute(
            select(sra.c.entity_type, sra.c.entity_id)
            .where(
                sra.c.user_id == user_id,
                sra.c.role == "owner",
                # Excludes global grants (both columns NULL), i.e. super_admin rows and any
                # future entity-less role. entity_id is checked too so a half-populated row
                # cannot put a null into the payload.
                sra.c.entity_type.isnot(None),
                sra.c.entity_id.isnot(None),
                sra.c.revoked_at.is_(None),
            )
            # Stable order, so a UI diffing successive responses sees no phantom changes.
            .order_by(sra.c.entity_type, sra.c.entity_id)
        )
    ).all()

    grouped: Dict[str, List[str]] = {}
    for entity_type, entity_id in rows:
        grouped.setdefault(str(entity_type), []).append(str(entity_id))

    inventory: Dict[str, List[str]] = {}
    for entity_type, entity_ids in grouped.items():
        live = await _live_entity_ids(db, entity_type, entity_ids)
        # A type whose every grant is dangling is omitted rather than reported as an empty
        # list — "no ownership" and "ownership of nothing" are the same answer to the UI.
        if live:
            inventory[entity_type] = live
    return inventory


async def owned_skill_names_by_email(db: AsyncSession, email: str) -> List[str]:
    """skill_name for every skill `email` holds a live `owner` grant on, resolved entirely
    within `db`.

    Deliberately keyed by email rather than a `Principal.user_id` the caller already has:
    `studio_user.user_id` is a per-database identity, so a user_id resolved against one
    database (e.g. Studio's main DB) cannot be reused to look up ownership in a *different*
    database session — which callers whose feature spans more than one environment/DB need
    (e.g. a feature reading a different environment's data than the one the caller
    authenticated against). Looking up by email inside the target `db` re-resolves the
    correct user_id for that specific database instead.

    Read-only: unlike provision_user_by_email, never creates a studio_user row. A caller with
    no row in `db` simply owns nothing there, which is the correct answer, not an error.
    """
    row = (await db.execute(select(StudioUser.user_id).where(StudioUser.email == email))).first()
    if row is None:
        return []
    ownership = await owned_entity_ids(db, row[0])
    skill_ids = ownership.get("skill", [])
    if not skill_ids:
        return []
    result = await db.execute(select(Skill.skill_name).where(Skill.skill_id.in_(skill_ids)))
    return [r[0] for r in result.all()]


async def qualifying_skill_names_by_email(
    db: AsyncSession, email: str, min_role: str, assumed_role: Optional[str] = None
) -> List[str]:
    """Skill names where the caller's scoped role meets the policy minimum.

    `any_user` is not a `studio_role_assignment` grant at all — it means every skill
    qualifies, with no ownership/SME check — so it is handled before
    `_qualifying_scoped_roles` (which only ever names skill_sme/owner) rather than through
    it; routing it through that helper would return an empty role list and, in turn, an
    empty skill list, silently filtering out every skill for a policy that is supposed to
    grant everyone unscoped access.

    `assumed_role`, when set to `skill_sme` or `any_user`, means the caller is under strict
    simulation: real scoped grants are ignored entirely, and the answer is a bare rank
    comparison against `min_role` — every skill if the assumed role qualifies, none
    otherwise. An assumed `owner` is not simulated this way: it is limited to the real
    user's own grants, so it takes the same path as an unassuming caller.
    """
    if assumed_role not in (None, "owner"):
        if ROLE_RANK[assumed_role] < ROLE_RANK[min_role]:
            return []
        min_role = "any_user"
    if assumed_role == "owner" and min_role == "skill_sme":
        min_role = "owner"
    if min_role == "any_user":
        rows = await db.execute(
            select(Skill.skill_name).where(Skill.deleted_at.is_(None)).order_by(Skill.skill_name)
        )
        return [row[0] for row in rows.all()]
    roles = _qualifying_scoped_roles(min_role)
    if not roles:
        return []
    user_id = (
        await db.execute(select(StudioUser.user_id).where(StudioUser.email == email))
    ).scalar_one_or_none()
    if user_id is None:
        return []
    rows = await db.execute(
        select(Skill.skill_name)
        .join(sra, sra.c.entity_id == Skill.skill_id)
        .where(
            sra.c.user_id == user_id,
            sra.c.role.in_(roles),
            sra.c.entity_type == StudioEntityType.Skill,
            sra.c.revoked_at.is_(None),
            Skill.deleted_at.is_(None),
        )
        .distinct()
        .order_by(Skill.skill_name)
    )
    return [row[0] for row in rows.all()]


async def qualifying_skill_ids(
    db: AsyncSession, user_id: UUID, min_role: str, assumed_role: Optional[str] = None
) -> List[str]:
    """Skill ids where `user_id`'s scoped role meets the policy minimum.

    Same contract as qualifying_skill_names_by_email, keyed by user_id (a route handler
    that already resolved a Principal has no reason to re-resolve it by email) and
    returning ids rather than names for collection filtering (e.g. GET /api/skills).

    `assumed_role`, when set, means the caller is under role assumption — see
    qualifying_skill_names_by_email's docstring for the exact contract.
    """
    if assumed_role not in (None, "owner"):
        if ROLE_RANK[assumed_role] < ROLE_RANK[min_role]:
            return []
        min_role = "any_user"
    if assumed_role == "owner" and min_role == "skill_sme":
        min_role = "owner"
    if min_role == "any_user":
        rows = await db.execute(select(Skill.skill_id).where(Skill.deleted_at.is_(None)))
        return [str(row[0]) for row in rows.all()]
    roles = _qualifying_scoped_roles(min_role)
    if not roles:
        return []
    rows = await db.execute(
        select(Skill.skill_id)
        .join(sra, sra.c.entity_id == Skill.skill_id)
        .where(
            sra.c.user_id == user_id,
            sra.c.role.in_(roles),
            sra.c.entity_type == StudioEntityType.Skill,
            sra.c.revoked_at.is_(None),
            Skill.deleted_at.is_(None),
        )
        .distinct()
    )
    return [str(row[0]) for row in rows.all()]


def _audit(decision: str, reason: str, **fields: Any) -> None:
    """One structured log event per decision — the audit trail for every allow/deny."""
    event_fields = {k: v for k, v in fields.items() if v is not None}
    if decision == "deny":
        logger.warning("rbac_decision", decision=decision, reason=reason, **event_fields)
    else:
        logger.info("rbac_decision", decision=decision, reason=reason, **event_fields)


def _deny(status_code: int, code: str, message: str) -> None:
    """Raise. Every denial blocks the request — there is no non-blocking mode."""
    raise HTTPException(status_code=status_code, detail={"code": code, "message": message})


async def _principal_or_deny(
    db: AsyncSession, authorization: Optional[str], *, route: str
) -> Principal:
    """Steps 1 of the decision order: authenticate, or deny with a specific reason."""
    try:
        principal = await resolve_principal(db, authorization)
    except Deactivated as exc:
        _audit("deny", "deactivated", route=route)
        _deny(401, "USER_DEACTIVATED", str(exc))
    except NoEmailClaim:
        _audit("deny", "no_email_claim", route=route)
        _deny(
            401,
            "NO_EMAIL_CLAIM",
            "Token carries no 'email' claim, so no identity can be established.",
        )

    if principal is None:
        _audit("deny", "unauthenticated", route=route)
        _deny(401, "NOT_AUTHENTICATED", "A valid Okta bearer token is required.")
    return principal


def require_super_admin():
    """Route dependency: only a Super Admin may proceed.

    Used where the permission matrix gives Owner no rights at all — skill DELETE in UAT, and
    every Tool / Kendra-Collection mutation when those are wired up. Always blocks a non-admin,
    including an unauthenticated caller — there is no non-blocking mode to opt out of.
    """

    async def dependency(
        request: Request,
        db: AsyncSession = Depends(get_db),
        authorization: Optional[str] = Header(None),
    ) -> Principal:
        route = f"{request.method} {request.url.path}"
        principal = await _principal_or_deny(db, authorization, route=route)

        if principal.is_super_admin:
            _audit("allow", "super_admin", route=route, user=principal.email)
            return principal

        _audit("deny", "not_super_admin", route=route, user=principal.email)
        _deny(403, "FORBIDDEN", "This action requires a Studio Super Admin.")
        return principal

    return dependency


def require_assumption_actor():
    """Route dependency for starting or ending an assumption as the real actor."""

    async def dependency(
        request: Request,
        db: AsyncSession = Depends(get_db),
        authorization: Optional[str] = Header(None),
    ) -> Principal:
        route = f"{request.method} {request.url.path}"
        principal = await _principal_or_deny(db, authorization, route=route)

        if not assume_role_enabled():
            _audit("deny", "assume_role_disabled", route=route, user=principal.email)
            _deny(404, "NOT_FOUND", "Role assumption is not available.")
        if not principal.actor_is_super_admin:
            _audit("deny", "not_super_admin_actor", route=route, user=principal.email)
            _deny(403, "FORBIDDEN", "This action requires a Studio Super Admin.")
        return principal

    return dependency


class RbacEnumDrift(Exception):
    """One of the studio_rbac_* Python enum mirrors no longer matches its Postgres type.

    Raised by verify_rbac_enums_match_db(), called once at app startup (main.py). This is
    a hard failure, not a warning: require_policy()/get_policy() compare Principal-derived
    Python enum members straight into a WHERE clause the database casts against the REAL
    type — if a label was renamed or removed on one side only, a route could silently stop
    matching any policy row (falling into require_policy's fail-closed "missing row"
    branch, since a search key that no longer exists as a value in either place produces no
    match, not an error) or, worse, both sides could still agree on a label whose SEMANTIC
    meaning drifted. Crashing on startup blocks the deploy instead of shipping a security
    gate that quietly stopped doing what enums.py claims it does. Same rationale as
    StudioEntityType's own "UNVERIFIED COPY" warning — this check exists so that warning
    stops being true for the studio_rbac_* family specifically.
    """


async def verify_rbac_enums_match_db(db: AsyncSession) -> None:
    """Fail loudly if enums.py's studio_rbac_* mirrors have drifted from the live DB types.

    Every one of these Python enums is referenced as a static value at import time (Table
    column definitions in database.py, require_policy(...)/get_policy(...) call sites in
    skills/routes.py and eval_routes.py) — so this cannot rebuild the enums FROM the
    database at import time without rewriting every call site back to bare strings, which
    is the exact protection introducing the enums was for. Comparing after the fact, once
    per process at startup, is the check that fits: enums.py stays the single source of
    truth every caller is typed against, and this is only a tripwire for the day the two
    fall out of sync.

    Not run per-request: enum labels are DDL, changed only by a migration, so a per-request
    check would spend a query pair confirming something that cannot change between two
    requests served by the same running process.
    """
    mismatches: List[str] = []
    for pg_type_name, py_enum in (
        ("studio_rbac_resource", StudioRbacResource),
        ("studio_rbac_action", StudioRbacAction),
    ):
        rows = await db.execute(
            text(
                "SELECT e.enumlabel FROM pg_enum e "
                "JOIN pg_type t ON e.enumtypid = t.oid "
                "WHERE t.typname = :type_name"
            ),
            {"type_name": pg_type_name},
        )
        db_labels = {row[0] for row in rows}
        py_labels = {m.value for m in py_enum}
        if db_labels != py_labels:
            mismatches.append(f"{pg_type_name}: db={sorted(db_labels)!r} py={sorted(py_labels)!r}")

    if mismatches:
        raise RbacEnumDrift(
            "studio_rbac_* enum mirror(s) in enums.py no longer match their Postgres "
            "type(s) — " + "; ".join(mismatches)
        )


async def get_policy(
    db: AsyncSession, resource: StudioRbacResource, action: StudioRbacAction
) -> Optional[Any]:
    """The studio_rbac_policy row for (resource, action) in THIS database, or None.

    No environment filter: each deploy tier (dev/uat/prod) runs its own Aurora cluster
    (see cicd/ci.yaml), so this database only ever holds that tier's rows — there is
    nothing to disambiguate within a single query. None means (resource, action) is
    unseeded here — see require_policy's fail-closed handling of that case. Exposed on
    its own (not only through require_policy) because filter_by_owner is not a
    role/access-level gate: a route reads it directly to decide whether to apply its own
    row-level filter (e.g. Feedback's owned-skills scoping), after require_policy's
    min_role check has already passed.

    `resource`/`action` are typed as the enum mirrors, not bare str, so a call site
    passing an unregistered resource/action fails at the Python call (AttributeError on
    the enum member, or a type-checker error) rather than reaching the database and
    relying on the `studio_rbac_resource`/`studio_rbac_action` cast to reject it.
    """
    return (
        await db.execute(
            select(srp.c.min_role, srp.c.filter_by_owner).where(
                srp.c.resource == resource,
                srp.c.action == action,
            )
        )
    ).one_or_none()


async def set_policy(
    db: AsyncSession,
    resource: StudioRbacResource,
    action: StudioRbacAction,
    min_role: str,
    filter_by_owner: bool = False,
) -> None:
    """Create or overwrite the studio_rbac_policy row for (resource, action) in THIS
    database. This is the only writer of that table — see the DDL migration's docstring
    for why rows come from here (an admin-only route; see rbac_routes.py) rather than
    Alembic DML: this chain runs unconditionally against every deploy tier's cluster, so
    a seed migration cannot carry one tier's row-set without it landing in every other
    tier's table too. A direct write here only ever touches the database this process is
    actually connected to.

    Upsert via ON CONFLICT on the (resource, action) unique index, not a SELECT-then-
    branch — same idempotency shape as grant_super_admin's insert. Does NOT commit; the
    caller's transaction owns the write, matching grant_entity_owner's convention.

    `min_role` is a bare str, not an enum member, because — unlike resource/action —
    nothing in this codebase mirrors the four-value `studio_role` type as a Python enum
    (studio_role_assignment.role is written the same way, e.g. grant_super_admin's
    literal "super_admin"). The caller (rbac_routes.py) is expected to have already
    restricted it to "owner" | "super_admin" | "any_user" | "skill_sme" at the
    request-model level; a value outside those four is rejected by the
    `studio_role::studio_role` cast the database performs, not by this function.
    """
    await db.execute(
        pg_insert(srp)
        .values(
            resource=resource.value,
            action=action.value,
            min_role=min_role,
            filter_by_owner=filter_by_owner,
        )
        .on_conflict_do_update(
            index_elements=["resource", "action"],
            set_={
                "min_role": min_role,
                "filter_by_owner": filter_by_owner,
                "updated_at": func.now(),
            },
        )
    )


ROLE_RANK = {
    "any_user": 0,
    "skill_sme": 10,
    "owner": 20,
    "super_admin": 30,
}


def _qualifying_scoped_roles(min_role: str) -> list[str]:
    minimum_rank = ROLE_RANK[min_role]
    return [role for role in ("skill_sme", "owner") if ROLE_RANK[role] >= minimum_rank]


async def has_qualifying_entity_role(
    db: AsyncSession,
    user_id: UUID,
    min_role: str,
    entity_type: StudioEntityType,
    entity_id: Optional[str] = None,
) -> bool:
    """Whether a live scoped grant meets `min_role`, optionally on one entity."""
    roles = _qualifying_scoped_roles(min_role)
    if not roles:
        return False

    conditions = [
        sra.c.user_id == user_id,
        sra.c.role.in_(roles),
        sra.c.entity_type == entity_type,
        sra.c.revoked_at.is_(None),
    ]
    if entity_id is not None:
        parsed = _as_uuid(entity_id)
        if parsed is None:
            return False
        conditions.append(sra.c.entity_id == parsed)

    return (
        await db.execute(select(sra.c.user_id).where(*conditions).limit(1))
    ).scalar() is not None


async def policy_allows(
    db: AsyncSession,
    principal: Principal,
    min_role: str,
    *,
    entity_type: StudioEntityType = StudioEntityType.Skill,
    entity_id: Optional[str] = None,
) -> bool:
    """Evaluate one database policy using the static Studio role hierarchy."""
    if min_role not in ROLE_RANK:
        return False
    if principal.is_super_admin:
        return ROLE_RANK["super_admin"] >= ROLE_RANK[min_role]
    if not principal.uses_real_entity_grants:
        # Strict simulation: a simulated role never falls through to the caller's real
        # scoped grants — it is a bare rank comparison, nothing added on top. An assumed
        # `owner` is excluded on purpose: a bare comparison would let it pass on every
        # entity, so it falls through to the per-entity check against the real grants.
        return ROLE_RANK[principal.assumed_role] >= ROLE_RANK[min_role]
    if min_role == "any_user":
        return True
    if min_role == "super_admin":
        return False
    return await has_qualifying_entity_role(
        db,
        principal.user_id,
        principal.scoped_min_role(min_role),
        entity_type,
        entity_id,
    )


def require_policy(
    resource: StudioRbacResource,
    action: StudioRbacAction,
    *,
    entity_type: StudioEntityType = StudioEntityType.Skill,
    path_param: Optional[str] = None,
):
    """Authorize from the current database policy and the static role hierarchy.

    When the policy enables `filter_by_owner` and `path_param` names a route target,
    scoped roles must apply to that entity. Otherwise a qualifying role on any entity of
    `entity_type` is sufficient. Missing or invalid policies fail closed.
    """

    async def dependency(
        request: Request,
        db: AsyncSession = Depends(get_db),
        authorization: Optional[str] = Header(None),
    ) -> Principal:
        route = f"{request.method} {request.url.path}"
        principal = await _principal_or_deny(db, authorization, route=route)
        row = await get_policy(db, resource, action)
        if row is None:
            _audit("deny", "policy_missing", route=route, user=principal.email)
            _deny(403, "FORBIDDEN", "No authorization policy is configured for this action.")
            return principal

        # A global reviewer is a deliberately restricted Studio identity. Reviewers may
        # browse agents and use Test/chat, but must not inherit builder operations merely
        # because several legacy policy rows use the `any_user` floor. A reviewer who also
        # owns an Expert Agent is a Builder too, so their normal owner-based behavior wins.
        if await is_reviewer_only(db, principal):
            reviewer_allowed = (
                resource == StudioRbacResource.Skill and action == StudioRbacAction.Read
            ) or (
                resource == StudioRbacResource.Chat
                and action == StudioRbacAction.Use
                and row.min_role in {"any_user", "skill_sme"}
            )
            if reviewer_allowed:
                _audit(
                    "allow",
                    "reviewer",
                    route=route,
                    user=principal.email,
                )
                return principal
            _audit(
                "deny",
                "reviewer_restricted",
                route=route,
                user=principal.email,
            )
            _deny(
                403,
                "FORBIDDEN",
                "Reviewer access is limited to viewing and testing Expert Agents.",
            )
            return principal

        entity_id = None
        # An assumed owner is always checked against the route's target: its authority is
        # "owner of what the real user owns", so an unfiltered policy must not let owning
        # one entity authorize acting on another.
        if path_param and (row.filter_by_owner or principal.assumed_role == "owner"):
            entity_id = request.path_params.get(path_param)
            if entity_id is None:
                _audit(
                    "deny",
                    "policy_target_missing",
                    route=route,
                    user=principal.email,
                )
                _deny(403, "FORBIDDEN", "The authorization target could not be resolved.")
                return principal
        if await policy_allows(
            db,
            principal,
            row.min_role,
            entity_type=entity_type,
            entity_id=entity_id,
        ):
            _audit(
                "allow",
                "policy_role_satisfied",
                route=route,
                user=principal.email,
                entity=entity_id,
            )
            return principal

        _audit(
            "deny",
            "policy_role_required",
            route=route,
            user=principal.email,
            entity=entity_id,
        )
        _deny(403, "FORBIDDEN", f"This action requires the {row.min_role} role.")
        return principal

    return dependency


async def _decide_ownership(
    db: AsyncSession,
    principal: Principal,
    entity_type: str,
    entity_id: Optional[str],
    *,
    route: str,
) -> None:
    """Steps 2-5 of §5.3 for an already-authenticated principal. Denies via _deny, or returns.

    Factored out of require_owner so require_entity_owner can share it verbatim. The two guards
    decide the same question — may this caller act on this entity — and a route that grants
    ownership must not answer it any differently from the routes that consume ownership; two
    copies of this ladder would eventually disagree about the 404-before-403 ordering, which is
    the one property here that is a security boundary rather than a nicety.
    """
    entity = f"{entity_type}:{entity_id}"

    if principal.is_super_admin:
        _audit("allow", "super_admin", route=route, user=principal.email, entity=entity)
        return

    if not principal.uses_real_entity_grants:
        # Strict simulation: a simulated role never owns a specific entity, regardless of
        # rank — ownership is a real grant, and while assuming, real grants are ignored. An
        # assumed `owner` continues to the real ownership check below.
        _audit("deny", "not_owner", route=route, user=principal.email, entity=entity)
        _deny(403, "FORBIDDEN", f"You are not an owner of this {entity_type}.")
        return

    if not await entity_exists(db, entity_type, entity_id):
        _audit("deny", "not_found", route=route, user=principal.email, entity=entity)
        _deny(404, "NOT_FOUND", f"No such {entity_type}: {entity_id}")
        return

    if await principal_is_owner(db, principal, entity_type, entity_id):
        _audit("allow", "owner", route=route, user=principal.email, entity=entity)
        return

    _audit("deny", "not_owner", route=route, user=principal.email, entity=entity)
    _deny(403, "FORBIDDEN", f"You are not an owner of this {entity_type}.")


def require_owner(entity_type: str, param: str):
    """Route dependency: the caller must own the entity named by path param `param`.

    Decision order (§5.3), and the ORDER IS THE POINT:
      1. not authenticated / deactivated -> 401
      2. super admin                     -> allow (bypass)
      3. entity does not exist           -> 404   <- BEFORE the ownership check
      4. live owner row                  -> allow
      5. otherwise                       -> 403

    Step 3 precedes step 4 deliberately: answering 403 for an id that does not exist tells an
    unauthorized caller that the id is real, which is an enumeration oracle. The guard does
    its own existence lookup rather than relying on the handler's — dependencies run first, so
    the handler's 404 would never be reached.

    Every step above always blocks — an authenticated non-owner never reaches the handler,
    which is what makes ownership a real privilege boundary rather than an observation.
    """

    async def dependency(
        request: Request,
        db: AsyncSession = Depends(get_db),
        authorization: Optional[str] = Header(None),
    ) -> Principal:
        route = f"{request.method} {request.url.path}"
        entity_id = request.path_params.get(param)

        principal = await _principal_or_deny(db, authorization, route=route)
        await _decide_ownership(db, principal, entity_type, entity_id, route=route)
        return principal

    return dependency


def require_entity_owner(type_param: str = "entity_type", id_param: str = "entity_id"):
    """require_owner for a route that names its entity TYPE in the path as well as its id.

    Same §5.3 ladder, via the same _decide_ownership, with one step inserted:

      1. not authenticated / deactivated  -> 401
      1b. entity_type not owner-managed   -> 400   <- always raises, see below
      2-5. exactly as require_owner

    Exists for the co-ownership routes, which are generic over entity type so that `tool` and
    `kendra_collection` become manageable the day they get an _ENTITY_EXISTS entry, with no
    new routes. require_owner cannot serve them: it binds entity_type at decoration time.

    The 400 raises HTTPException DIRECTLY rather than going through _deny, and that is not an
    oversight. _deny is for authorization decisions, and an unregistered entity_type is a
    malformed request — no id is confirmed or denied by answering it (the type vocabulary is
    fixed and public, so this is not an enumeration oracle). Routing it through _deny would also
    be actively broken: the very next step calls entity_exists, which raises
    NotImplementedError for an unregistered type — turning a clear 400 into a 500.
    """

    async def dependency(
        request: Request,
        db: AsyncSession = Depends(get_db),
        authorization: Optional[str] = Header(None),
    ) -> Principal:
        route = f"{request.method} {request.url.path}"
        entity_type = request.path_params.get(type_param)
        entity_id = request.path_params.get(id_param)

        # Authenticate first, before saying anything about the request's shape: §5.3 puts 401
        # ahead of every other answer, and an anonymous caller learning which entity types are
        # manageable is a small leak that costs nothing to avoid.
        principal = await _principal_or_deny(db, authorization, route=route)

        supported = owner_managed_entity_types()
        if entity_type not in supported:
            _audit(
                "deny",
                "unsupported_entity_type",
                route=route,
                user=principal.email,
                entity=f"{entity_type}:{entity_id}",
            )
            raise HTTPException(
                status_code=400,
                detail={
                    "code": "UNSUPPORTED_ENTITY_TYPE",
                    "message": (
                        f"Ownership cannot be managed for entity type {entity_type!r}. "
                        f"Supported: {', '.join(sorted(supported))}."
                        + (
                            " An eval has no owners of its own — permission to act on one is "
                            "derived from the Coworker Skills it covers, so grant ownership of "
                            "those instead."
                            if entity_type == "eval"
                            else ""
                        )
                    ),
                },
            )

        await _decide_ownership(db, principal, entity_type, entity_id, route=route)
        return principal

    return dependency


def require_authenticated(*, strict: bool = False):
    """Route dependency: any active, authenticated user. Identity, no privilege.

    Two kinds of route need exactly this:

    * **Creates.** Anyone may create; the created entity's owner row cannot be written here
      because the entity does not exist yet, so the handler must call grant_owner() inside its
      own transaction. See create_skill in main.py.
    * **Identity-only reads.** The capability endpoint, and the list responses that will annotate
      each row with what the caller may do.

    Emits NO `decision=allow` audit line, unlike require_owner / require_super_admin. Nothing is
    evaluated here — every authenticated caller passes — so an allow line would be request
    logging dressed as an authorization decision, and it would swamp the genuine deny lines in
    the same stream. Denials are still audited, by _principal_or_deny.

    Always blocks an unauthenticated caller: _principal_or_deny raises rather than returning
    None, so a handler taking this dependency's result never has to check for a missing
    principal.

    The `strict` parameter is accepted for compatibility with RAG routes but does not affect
    behavior in this version — authentication checks are always enforced.
    """

    async def dependency(
        request: Request,
        db: AsyncSession = Depends(get_db),
        authorization: Optional[str] = Header(None),
    ) -> Principal:
        route = f"{request.method} {request.url.path}"
        return await _principal_or_deny(db, authorization, route=route)

    return dependency


# ═════════════════════════════════════════════════════════════════════════════
# Evals — permission derived from the parent Expert Agents (design R3)
# ═════════════════════════════════════════════════════════════════════════════
#
# `eval_jobs` gets no owner rows, and eval ownership is never stored, listed or enumerated —
# only asked, about one eval, at the moment someone tries to act on it. The right to act on an
# eval that already exists is read off the Expert Agents it names in `eval_jobs.skill_ids`,
# under the ANY-semantics of owns_any, via `require_eval_owner` for a path param eval_id.
#
# POST /run-routing is different: no eval exists yet, so there is nothing to derive ownership
# from except a body the caller controls — gating on "owns one of the *named* skill_ids" would
# let the caller pick which parent to be judged against. It uses `require_any_skill_owner`
# instead: any builder who owns at least one Expert Agent may kick off a run naming any skills.
#
# There is deliberately no reverse derivation — no "which evals may this caller act on". GET
# /api/rbac/access used to answer that by walking from owned skills to the evals naming them,
# which meant a per-run row count in the payload the UI boots from, a 500-row cap, and a flag to
# admit the cap had been hit. Removed: the per-eval question above is cheap, exact, and needs no
# cap, and eval_permissions already answers it for a row the UI is rendering. Do not reintroduce
# an inventory here — a list of eval ids is the one shape of this that cannot stay both complete
# and small.


async def eval_job_skill_ids(db: AsyncSession, eval_id: str) -> Optional[list]:
    """The parent skill ids an eval names, or None when there is no such job.

    None and [] are different answers and callers must keep them apart: None is "no such eval"
    (-> 404) while [] is "the eval exists but names no parent" (-> 403). Collapsing them either
    404s a real row or confirms to an unauthorized caller that a fabricated eval_id is real.
    """
    # A uuid comparison against garbage raises in Postgres, which would surface as a 500 where
    # this case deserves a 404. Checked before the query for the same reason entity_exists does it.
    parsed = _as_uuid(eval_id)
    if parsed is None:
        return None
    row = (
        await db.execute(select(EvalJob.skill_ids).where(EvalJob.eval_id == parsed))
    ).one_or_none()
    if row is None:
        return None
    # JSONB with no CHECK: report a malformed value as "exists but parentless" ([] -> 403)
    # rather than as a missing row (None -> 404) — fail closed without lying about existence.
    return row[0] if isinstance(row[0], list) else []


async def eval_permissions(
    db: AsyncSession, principal: Optional[Principal], skill_ids: Any
) -> Dict[str, bool]:
    """The per-row capability block for one eval (§5.4). Presentation only.

    Lives beside require_eval_owner because the two must not disagree: a block claiming
    canCancel where the guard answers 403 produces a UI that offers a button which fails on
    click, which is the precise failure §5.4 exists to prevent.

    `principal` stays Optional defensively — every route that reaches this in practice sits
    behind require_authenticated, which never hands the handler a None — but a caller with no
    principal reports no capability rather than raising, keeping this function a pure read.
    """
    if principal is None:
        return {"canCancel": False, "isOwner": False}
    # Resolved even for a Super Admin: canCancel follows from the role, but isOwner has to stay
    # honest about whether a grant actually exists.
    owns_parent = await principal_owns_any(db, principal, StudioEntityType.Skill, skill_ids)
    return {
        "canCancel": principal.is_super_admin or owns_parent,
        "isOwner": owns_parent,
    }


def require_eval_owner(param: str = "eval_id"):
    """Route dependency: the caller must own a parent Expert Agent of the eval named by `param`.

    The §5.3 decision order, with step 3 reading through to the parents:
      1. not authenticated / deactivated -> 401
      2. super admin                     -> allow (bypass, without reading the job at all)
      2b. simulated skill_sme / any_user -> 403   (owns nothing; an assumed owner continues)
      3. no such eval                    -> 404   <- BEFORE any ownership question
      4. eval names no parent skill      -> 403   (audited distinctly — see below)
      5. owns any parent skill           -> allow
      6. otherwise                       -> 403

    Step 4 is a data problem wearing a permission problem's status code, so it gets its own
    audit reason: the log has to separate "this eval predates skill_ids" from "this person is
    not an owner" without going back to the database.
    """

    async def dependency(
        request: Request,
        db: AsyncSession = Depends(get_db),
        authorization: Optional[str] = Header(None),
    ) -> Principal:
        route = f"{request.method} {request.url.path}"
        eval_id = request.path_params.get(param)
        entity = f"eval:{eval_id}"

        principal = await _principal_or_deny(db, authorization, route=route)

        if principal.is_super_admin:
            _audit("allow", "super_admin", route=route, user=principal.email, entity=entity)
            return principal

        if not principal.uses_real_entity_grants:
            # Strict simulation owns no parent Expert Agent; denied ahead of the 404 like
            # _decide_ownership does.
            _audit("deny", "not_parent_skill_owner", route=route, user=principal.email, entity=entity)
            _deny(403, "FORBIDDEN", "You are not an owner of any Coworker Skill this eval covers.")

        skill_ids = await eval_job_skill_ids(db, eval_id)
        if skill_ids is None:
            _audit("deny", "not_found", route=route, user=principal.email, entity=entity)
            _deny(404, "NOT_FOUND", f"No such eval job: {eval_id}")

        if not skill_ids:
            _audit("deny", "no_parent_skill", route=route, user=principal.email, entity=entity)
            _deny(
                403,
                "FORBIDDEN",
                "This eval names no Coworker Skill, so only a Studio Super Admin may act on it.",
            )

        if await principal_owns_any(db, principal, StudioEntityType.Skill, skill_ids):
            _audit(
                "allow", "parent_skill_owner", route=route, user=principal.email, entity=entity
            )
            return principal

        _audit(
            "deny", "not_parent_skill_owner", route=route, user=principal.email, entity=entity
        )
        _deny(403, "FORBIDDEN", "You are not an owner of any Coworker Skill this eval covers.")
        return principal

    return dependency


async def _has_any_skill_role(db: AsyncSession, user_id: UUID, role: str) -> bool:
    """True if `user_id` holds `role` on at least one live skill.

    Shared by require_any_skill_owner() (role="owner") and require_any_skill_sme()
    (role="skill_sme"), plus require_policy()'s min_role='skill_sme' branch — one query,
    one place the SQL can be wrong, rather than three copies drifting independently.
    """
    return (
        await db.execute(
            select(sra.c.user_id)
            .join(Skill, Skill.skill_id == sra.c.entity_id)
            .where(
                sra.c.user_id == user_id,
                sra.c.role == role,
                sra.c.entity_type == StudioEntityType.Skill,
                sra.c.revoked_at.is_(None),
                Skill.deleted_at.is_(None),
            )
            .limit(1)
        )
    ).scalar() is not None


async def is_reviewer_only(db: AsyncSession, principal: Optional[Principal]) -> bool:
    """Whether the principal is a reviewer without ownership of a live skill."""
    return (
        principal is not None
        and principal.is_reviewer
        and not principal.is_super_admin
        and not await _has_any_skill_role(db, principal.user_id, "owner")
    )


def require_any_skill_owner():
    """Route dependency: the caller must own at least one Expert Agent, of any kind.

    This names no particular skill — nothing in the request is checked against ownership,
    only whether an owner row for this user exists at all. Fits a route whose target has no
    owner column of its own to check against (e.g. a LangSmith dataset), or whose target
    doesn't exist yet and is named by a caller-controlled body (POST /run-routing) — in both
    cases "any skill owner" is a stand-in for "a builder, not just any signed-in user". Order:
      1. not authenticated / deactivated  -> 401
      2. super admin                       -> allow (bypass, no ownership read)
      2b. simulated skill_sme / any_user   -> 403 (assumed owner uses the real grants)
      3. owns at least one skill           -> allow
      4. otherwise                         -> 403
    """

    async def dependency(
        request: Request,
        db: AsyncSession = Depends(get_db),
        authorization: Optional[str] = Header(None),
    ) -> Principal:
        route = f"{request.method} {request.url.path}"

        principal = await _principal_or_deny(db, authorization, route=route)

        if principal.is_super_admin:
            _audit("allow", "super_admin", route=route, user=principal.email)
            return principal

        if not principal.uses_real_entity_grants:
            # Strict simulation: skip the real ownership query entirely. A simulated role
            # below owner never qualifies; an assumed owner is checked against the real
            # user's own grants below, since a rank pass would admit someone owning nothing.
            _audit("deny", "assumed_role_rank", route=route, user=principal.email)
            _deny(403, "FORBIDDEN", "This action requires ownership of at least one Coworker Skill.")

        if await _has_any_skill_role(db, principal.user_id, "owner"):
            _audit("allow", "skill_owner", route=route, user=principal.email)
            return principal

        _audit("deny", "not_skill_owner", route=route, user=principal.email)
        _deny(403, "FORBIDDEN", "This action requires ownership of at least one Coworker Skill.")
        return principal

    return dependency


def require_any_skill_sme():
    """Route dependency: the caller must be the skill_sme of at least one Expert Agent.

    Mirrors require_any_skill_owner() exactly, one role down: names no particular skill,
    only whether a live skill_sme grant exists for this user at all. Written as its own
    function rather than a require_any_skill_owner(role=...) parameter, because that
    function is already called directly (with no role argument) from route wiring — adding
    a parameter there would be a wider, riskier change than this small parallel function.
    Both share their query via _has_any_skill_role(). Order identical to
    require_any_skill_owner():
      1. not authenticated / deactivated       -> 401
      2. super admin                            -> allow (bypass, no grant read)
      3. holds a live skill_sme grant on any    -> allow
         skill
      4. otherwise                              -> 403
    """

    async def dependency(
        request: Request,
        db: AsyncSession = Depends(get_db),
        authorization: Optional[str] = Header(None),
    ) -> Principal:
        route = f"{request.method} {request.url.path}"

        principal = await _principal_or_deny(db, authorization, route=route)

        if principal.is_super_admin:
            _audit("allow", "super_admin", route=route, user=principal.email)
            return principal

        if not principal.uses_real_entity_grants:
            # Strict simulation: skip the real grant query entirely — decide by rank alone,
            # same as the other suppression branches. An assumed owner is checked against
            # the real user's own grants below instead.
            if ROLE_RANK[principal.assumed_role] >= ROLE_RANK["skill_sme"]:
                _audit("allow", "assumed_role_rank", route=route, user=principal.email)
                return principal
            _audit("deny", "assumed_role_rank", route=route, user=principal.email)
            _deny(
                403,
                "FORBIDDEN",
                "This action requires being a subject-matter expert on at least one Coworker Skill.",
            )

        sme_role = "owner" if principal.assumed_role == "owner" else "skill_sme"
        if await _has_any_skill_role(db, principal.user_id, sme_role):
            _audit("allow", "skill_sme", route=route, user=principal.email)
            return principal

        _audit("deny", "not_skill_sme", route=route, user=principal.email)
        _deny(
            403,
            "FORBIDDEN",
            "This action requires being a subject-matter expert on at least one Coworker Skill.",
        )
        return principal

    return dependency
