"""Studio RBAC routes — Super Admin and co-ownership management, for the admin UI.

    GET    /api/rbac/access                 who am I, my role, what do I own (any signed-in user)
    GET    /api/rbac/owned-skills           my owned Expert Agent names, by name not id — see below
    GET    /api/rbac/super-admins           the admin table
    POST   /api/rbac/super-admins           promote, by email
    DELETE /api/rbac/super-admins/{user_id} demote (soft revoke)
    PUT    /api/rbac/policies/{resource}/{action}  set the studio_rbac_policy floor (BTGAI-3248)
    GET    /api/rbac/users?q=               typeahead for the picker
    GET    /api/rbac/reviewers              global reviewer table
    POST   /api/rbac/reviewers              add reviewers, by verified employee email
    PATCH  /api/rbac/reviewers              atomically add and remove reviewers
    DELETE /api/rbac/reviewers/{user_id}    remove a reviewer (soft revoke)
    DELETE /api/rbac/reviewers              remove multiple reviewers (soft revoke)

    GET    /api/rbac/entities/{entity_type}/{entity_id}/owners           the owner table
    POST   /api/rbac/entities/{entity_type}/{entity_id}/owners           add a co-owner, by email
    DELETE /api/rbac/entities/{entity_type}/{entity_id}/owners/{user_id} remove one (soft revoke)

Two guards, two audiences. The `super-admins` routes need a Super Admin. The `entities/.../owners`
routes need an **owner of that entity** (Super Admin still bypasses, per §5.3 step 2), which is
what makes co-ownership self-service: a builder can bring a colleague onto their own Expert Agent
without an admin in the loop.

Every route here requires its privilege unconditionally — a denial always blocks, including an
unauthenticated caller's 401. There is no weaker mode to opt into: an anonymous caller granting
themselves Super Admin, or any authenticated caller making themselves the owner of any Expert
Agent in the system, must never be reachable.

The policy guards — no self-revoke and no revoking the last admin globally, no revoking the last
active owner of an entity — live in middleware/rbac.py, not here, so a second caller cannot skip
them. This module is the HTTP shell: status codes, response shape, commit boundary.

────────────────────────────────────────────────────────────────────────────────
Appointing the FIRST Super Admin
────────────────────────────────────────────────────────────────────────────────
There is no STUDIO_BOOTSTRAP_ADMINS floor: `is_super_admin` is true only for a live row in
studio_role_assignment. So on a fresh database nobody can call these routes, and the first admin
has to be inserted directly. Run once per environment:

    -- Idempotent; safe to re-run.
    INSERT INTO studio_role_assignment (user_id, role, entity_type, entity_id, granted_by)
    SELECT u.user_id, 'super_admin', NULL, NULL, u.user_id
    FROM studio_user u
    WHERE u.email = lower('platform.admin@okta.com')
      AND NOT EXISTS (
          SELECT 1 FROM studio_role_assignment ra
          WHERE ra.user_id = u.user_id AND ra.role = 'super_admin'
            AND ra.entity_type IS NULL AND ra.revoked_at IS NULL
      );

`granted_by` is the user themselves because there is no system principal — that seed migration
was dropped, and the column is NOT NULL.

**Prerequisite:** that person must have signed in at least once, so POST /api/users/sync has
created their studio_user row. Otherwise the SELECT matches nothing and the INSERT is a silent
no-op — check `SELECT count(*)` afterwards rather than assuming it worked.

This SQL is also the only recovery if every Super Admin grant is ever revoked, which is why
`revoke_super_admin` refuses to remove the last one.
"""

from datetime import datetime
from typing import Any, Dict, List, Literal, Optional
from uuid import UUID

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from database import Skill, StudioUser, get_db
from enums import (
    SKILL_STATUS_DEACTIVATED,
    StudioEntityType,
    StudioRbacAction,
    StudioRbacResource,
)
from okta_directory_client import (
    OktaDirectoryNotConfigured,
    get_okta_directory_client,
)
from observability import get_logger
from util.audit import audit
from skills.audit_log import record_skill_change
from middleware.rbac import (
    CannotRevokeSelf,
    CannotRevokeReviewer,
    CannotAssumeRole,
    LastOwner,
    LastSuperAdmin,
    NoSuchUser,
    NotAnOwner,
    NotAReviewer,
    NotASuperAdmin,
    Principal,
    TargetDeactivated,
    entity_exists,
    get_policy,
    grant_entity_owner,
    grant_reviewer,
    grant_super_admin,
    is_reviewer_only,
    list_entity_owners,
    list_reviewers,
    list_super_admins,
    owned_entity_ids,
    owned_skill_names_by_email,
    policy_allows,
    provision_user_by_email,
    qualifying_skill_names_by_email,
    require_authenticated,
    require_assumption_actor,
    require_entity_owner,
    require_any_skill_owner,
    require_super_admin,
    revoke_entity_owner,
    revoke_reviewer,
    revoke_super_admin,
    search_users,
    set_policy,
    start_role_assumption,
    stop_role_assumption,
    assume_role_enabled,
)

logger = get_logger(__name__)


def _audit(action: str, *, actor: str, **fields: Any) -> None:
    """Thin wrapper around the shared `audit()` helper (util.audit), tagged for rbac.

    Mirrors skills.routes._audit's `skills_audit=True` convention with an
    `rbac_audit=True` tag instead, so this domain stays independently searchable
    in Splunk.
    """
    audit(action, actor, rbac_audit=True, **fields)


router = APIRouter(prefix="/api/rbac", tags=["rbac"])

# Every route shares one guard instance.
_admin_only = require_super_admin()
_assumption_actor_only = require_assumption_actor()
# /access needs an identity but no privilege.
_authenticated_only = require_authenticated()
# The co-ownership routes. Reads {entity_type} and {entity_id} straight off the path, so one
# instance covers every owner-managed entity type.
_entity_owner_only = require_entity_owner()
# Global reviewers are managed by Builders (any Expert Agent owner) or Super Admins.
_reviewer_manager = require_any_skill_owner()


# ── models ───────────────────────────────────────────────────────────────────

# Every key GET /api/rbac/access can put in `ownership`, for the SCHEMA only — see the note on
# the field. Exactly the DB enum's labels, because every id in that map is now a real `owner`
# row: nothing is derived, so no key exists that studio_entity_type has no label for. Read off
# the enum rather than listed, so this cannot drift from it independently — though the enum itself
# is an unverified copy of the DB type, so a label can exist that neither of them names.
_OWNERSHIP_KEYS = [t.value for t in StudioEntityType]

# The exact (resource, action) pairs BTGAI-3248 wires require_policy()/get_policy() onto —
# see skills/routes.py's _skill_create_policy/_skill_edit_policy and eval_routes.py's
# _eval_run_policy/_dataset_upload_policy, plus parse_feedback_query's direct
# get_policy() call. Not a generic walk of studio_rbac_policy: GET /access publishes a
# capability check for exactly the routes that gate on it today, the same closed-key-space
# convention `ownership` already uses via `_OWNERSHIP_KEYS`.
_POLICY_CHECKS: List[tuple] = [
    (StudioRbacResource.Skill, StudioRbacAction.Create),
    (StudioRbacResource.Skill, StudioRbacAction.Edit),
    (StudioRbacResource.Skill, StudioRbacAction.Read),
    (StudioRbacResource.Chat, StudioRbacAction.Use),
    (StudioRbacResource.EvalRun, StudioRbacAction.Run),
    (StudioRbacResource.EvalRun, StudioRbacAction.Read),
    (StudioRbacResource.Dataset, StudioRbacAction.Upload),
    (StudioRbacResource.Feedback, StudioRbacAction.Read),
    # Page-read policies (BTGAI-3773): reported so the UI can gate the Dashboard, Tools, Data
    # and Digital Coworkers pages, which have no route-level require_policy() of their own.
    (StudioRbacResource.Dashboard, StudioRbacAction.Read),
    (StudioRbacResource.Tools, StudioRbacAction.Read),
    (StudioRbacResource.Data, StudioRbacAction.Read),
    (StudioRbacResource.Coworkers, StudioRbacAction.Read),
]
_POLICY_KEYS = [f"{resource.value}:{action.value}" for resource, action in _POLICY_CHECKS]


class PolicyCapability(BaseModel):
    """One entry of AccessResponse.policies — see that field's docstring for the contract."""

    allowed: bool = Field(
        ...,
        description=(
            "True when the caller's highest applicable role satisfies the current database "
            "policy. Target-specific routes still re-evaluate against their target entity."
        ),
    )
    filterByOwner: bool = Field(
        False,
        description=(
            "Whether scoped roles and returned rows are restricted to the target entity or "
            "qualifying assignments (for example Skill edit and Feedback read)."
        ),
    )
    skillNames: List[str] = Field(
        default_factory=list,
        description="Skills on which the caller meets this policy's minimum scoped role.",
    )


EffectiveRole = Literal["super_admin", "owner", "skill_sme", "any_user"]


class AccessResponse(BaseModel):
    # The `#` comments in this class are for whoever edits it; the `description=` text is the
    # contract, and it is the only half a client ever sees. Keep the two from disagreeing.
    #
    # An explicit example because the one FastAPI generates for a Dict field is
    # {"additionalProp1": ["string"]}, which shows a reader nothing about what a key can be —
    # the exact question `propertyNames` on `ownership` was added to answer.
    model_config = {
        "json_schema_extra": {
            "examples": [
                {
                    "isSuperAdmin": False,
                    "isReviewer": False,
                    "email": "ada@okta.com",
                    "effectiveRole": "owner",
                    "canAssumeRole": False,
                    "assumption": None,
                    "ownership": {
                        "skill": [
                            "8f14e45f-ea6c-4d2b-9f7a-1b3c5d7e9f01",
                            "2b9d6a1c-7e3f-4a58-8c02-6d4e1f9a3b57",
                        ],
                        "tool": ["c1a7f3e2-5b48-4d19-9e6a-0f2b8c4d7a13"],
                    },
                    "policies": {
                        "skill:create": {
                            "allowed": True,
                            "filterByOwner": False,
                            "skillNames": [],
                        },
                        "chat:use": {
                            "allowed": False,
                            "filterByOwner": False,
                            "skillNames": [],
                        },
                        "feedback:read": {
                            "allowed": True,
                            "filterByOwner": True,
                            "skillNames": ["Account Support"],
                        },
                    },
                }
            ]
        }
    }

    isSuperAdmin: bool = Field(
        ...,
        description=(
            "True when the caller holds a live global Super Admin grant, which permits acting "
            "on every entity. Read this alongside `ownership`, not instead of it: an admin's "
            "`ownership` reports only their real grants, so this flag is the only field that "
            "reports the wider permission."
        ),
    )
    isReviewer: bool = Field(
        False,
        description=(
            "True when the caller holds a live global reviewer grant. A caller who also "
            "owns an Expert Agent remains a Builder and uses the normal Builder view."
        ),
    )
    email: str = Field(..., description="The caller's verified email, lower-cased.")
    # BTGAI-3773: the UI shows an "access required" state for a caller with no Studio role.
    # `any_user` is not a grant (see policy_allows) — it is what is left when nothing else
    # applies — so without this field the frontend would have to infer it from `ownership`,
    # which only lists `owner` grants and so cannot tell a skill_sme apart from nobody.
    effectiveRole: EffectiveRole = Field(
        ...,
        description=(
            "The caller's highest Studio role: `super_admin` (global grant), `owner` (a live "
            "owner grant on any live entity), `skill_sme` (a live SME grant on a live Expert "
            "Agent), or `any_user` (none of those — the caller is signed in but holds no "
            "Studio role). Under role assumption this is the assumed role (`owner`, `skill_sme` "
            "or `any_user`; `super_admin` cannot be assumed).\n\n"
            "Presentation only, like the rest of this payload: it chooses what the UI "
            "renders, and every route still decides access server-side."
        ),
    )
    canAssumeRole: bool = Field(
        False,
        description=(
            "True when the authenticated actor is a real Super Admin (also while assuming a "
            "role, so they can switch back) and role assumption is enabled for this deploy "
            "tier. The assumable roles are `owner`, `skill_sme` and `any_user`."
        ),
    )
    assumption: Optional["RoleAssumptionResponse"] = Field(
        None,
        description="The active temporary role assumption, if one is currently applied.",
    )

    # Everything the caller owns, keyed by entity type: {"skill": ["<uuid>", ...]}. A type with
    # no ownership is absent rather than present-and-empty. Keyed generically off the entity_type
    # enum, so a new grantable type appears here without a change to this model.
    #
    # The key space IS published, as JSON Schema `propertyNames`, so a client can generate a
    # keyed type off the OpenAPI document instead of hand-copying the labels. FastAPI emits
    # OpenAPI 3.1, i.e. JSON Schema 2020-12, where propertyNames is the construct for "the keys
    # of this object are drawn from this set".
    #
    # Published but NOT enforced: the annotation stays `Dict[str, ...]` rather than becoming
    # Dict[StudioEntityType, ...], even though every key IS a label of that enum now that nothing
    # derived shares the map. Under the enum, a key arriving from a migration newer than this
    # build would make Pydantic raise while serialising the response — a 500 on the endpoint the
    # UI boots from, during exactly the rolling-deploy window where the database is ahead of some
    # instances, and only for the callers holding the new grant rather than for everyone (so it
    # would present as a user-specific mystery). _live_entity_ids already chose to degrade rather
    # than raise in that situation. A stale line in the docs is the cheaper wrong answer: an
    # unrecognised key still serialises, it is merely undocumented until the next build.
    #
    # Every id here is a live `owner` row, so an id from this map is a legitimate argument to the
    # co-ownership routes. That was NOT true while derived eval ids shared the map — they named
    # no row in studio_role_assignment, and the map had to be read with that caveat in mind.
    # Keeping it that way is the point of removing the derivation: one map, one meaning.
    ownership: Dict[str, List[str]] = Field(
        default_factory=dict,
        json_schema_extra={"propertyNames": {"enum": _OWNERSHIP_KEYS}},
        description=(
            "Ids the caller owns, keyed by entity type. Every id is a live `owner` grant — "
            "nothing here is inferred from anything else. A type the caller owns nothing of is "
            "omitted rather than sent as an empty list.\n\n"
            "Eval runs are deliberately absent: they have no owners of their own. The right to "
            "start or cancel one follows from the Expert Agents it covers and is checked per "
            "request, so ask `GET /api/eval/status/{eval_id}` for its `permissions` block "
            "instead of looking for eval ids here.\n\n"
            "`propertyNames` lists the keys this build knows about. Treat an unlisted key as "
            "possible rather than as an error — a key can be added by a database migration "
            "before this document catches up.\n\n"
            "Presentation only: every write is decided again server-side, so use this to choose "
            "which controls to render, not as an authorization answer."
        ),
    )

    # BTGAI-3248 policy floors, keyed "<resource>:<action>" — exactly the pairs
    # require_policy()/get_policy() are called with today (see _POLICY_CHECKS). A key
    # absent here is not possible for THIS build (unlike `ownership`'s open-ended key
    # space, this list is closed and enumerated eagerly below) — propertyNames documents
    # that closed set for a client that wants a keyed type off the OpenAPI document.
    #
    # Precomputed here rather than left for the frontend to infer from `isSuperAdmin`
    # alone, for the same reason `owned-skills` is fetched up front for Feedback: a route
    # that will 403 should be knowable before the click, not just after it.
    policies: Dict[str, PolicyCapability] = Field(
        default_factory=dict,
        json_schema_extra={"propertyNames": {"enum": _POLICY_KEYS}},
        description=(
            "Capability check for each policy-gated (resource, action) pair BTGAI-3248 "
            'names, keyed "<resource>:<action>" (e.g. "chat:use"). Every key this build '
            "knows about is always present — unlike `ownership`, there is no per-caller "
            "absence, since a policy floor is a property of the deploy tier, not of what "
            "the caller happens to own.\n\n"
            "`allowed` uses the same role hierarchy and policy evaluator as the protected "
            "routes. Target-specific permissions are re-evaluated with the target entity "
            "server-side on every request."
        ),
    )


class SuperAdminEntry(BaseModel):
    userId: str
    email: str
    displayName: Optional[str] = None
    status: str
    grantedAt: Optional[str] = None
    grantedByEmail: Optional[str] = None
    # Lets the UI disable your own remove button instead of letting you click into a 409.
    isSelf: bool


class GrantSuperAdminRequest(BaseModel):
    email: str = Field(..., min_length=3, description="Okta email address to promote.")


class GrantReviewerRequest(BaseModel):
    emails: List[str] = Field(
        ...,
        min_length=1,
        max_length=100,
        description="Okta employee email addresses to grant reviewer access.",
    )


AssumedRole = Literal["owner", "skill_sme", "any_user"]


class StartRoleAssumptionRequest(BaseModel):
    role: AssumedRole


class RoleAssumptionResponse(BaseModel):
    active: bool
    role: AssumedRole
    expiresAt: datetime


class GrantSuperAdminResponse(BaseModel):
    userId: str
    email: str
    # False when the person already held the role — the call is idempotent, and the UI can stay
    # quiet rather than claiming it did something.
    granted: bool
    # True when this created their studio_user row, i.e. they have never signed in to Studio.
    userCreated: bool


class ReviewerEntry(BaseModel):
    userId: str
    email: str
    displayName: Optional[str] = None
    status: str
    grantedAt: Optional[str] = None
    grantedByEmail: Optional[str] = None
    isSelf: bool
    canRemove: bool


class GrantReviewerResult(BaseModel):
    userId: str
    email: str
    displayName: Optional[str] = None
    granted: bool
    userCreated: bool


class GrantReviewerResponse(BaseModel):
    reviewers: List[GrantReviewerResult]


class RevokeReviewersRequest(BaseModel):
    userIds: List[UUID] = Field(..., min_length=1, max_length=100)


class RevokeReviewerResult(BaseModel):
    userId: str
    revoked: bool


class RevokeReviewersResponse(BaseModel):
    reviewers: List[RevokeReviewerResult]


class UpdateReviewersRequest(BaseModel):
    addEmails: List[str] = Field(default_factory=list, max_length=100)
    removeUserIds: List[UUID] = Field(default_factory=list, max_length=100)

    @model_validator(mode="after")
    def validate_change_count(self):
        change_count = len(self.addEmails) + len(self.removeUserIds)
        if change_count == 0:
            raise ValueError("At least one reviewer addition or removal is required.")
        if change_count > 100:
            raise ValueError("A maximum of 100 reviewer changes is allowed.")
        return self


class UpdateReviewersResponse(BaseModel):
    added: List[GrantReviewerResult]
    removed: List[RevokeReviewerResult]


class ApiErrorDetail(BaseModel):
    code: str
    message: str


class ApiErrorResponse(BaseModel):
    detail: ApiErrorDetail


_REVIEWER_ERROR_RESPONSES = {
    400: {"model": ApiErrorResponse, "description": "Invalid reviewer request."},
    401: {"model": ApiErrorResponse, "description": "Authentication required."},
    403: {"model": ApiErrorResponse, "description": "Reviewer operation forbidden."},
    404: {"model": ApiErrorResponse, "description": "Reviewer or user not found."},
    502: {"model": ApiErrorResponse, "description": "Employee directory unavailable."},
    503: {"model": ApiErrorResponse, "description": "Employee directory not configured."},
    504: {"model": ApiErrorResponse, "description": "Employee directory timed out."},
}


class UserSearchEntry(BaseModel):
    userId: str
    email: str
    displayName: Optional[str] = None
    status: str
    isSuperAdmin: bool


class EntityOwnerEntry(BaseModel):
    userId: str
    email: str
    displayName: Optional[str] = None
    # `deactivated` holders are listed rather than hidden — they still hold the grant, and a row
    # you cannot see but can still DELETE is worse than one shown greyed out.
    status: str
    grantedAt: Optional[str] = None
    grantedByEmail: Optional[str] = None
    isSelf: bool


class GrantEntityOwnerRequest(BaseModel):
    email: str = Field(..., min_length=3, description="Okta email address to make a co-owner.")
    role: Literal["owner", "skill_sme"] = Field(
        "owner",
        description=(
            "Which grant to create. 'skill_sme' is only valid when entity_type is "
            "'skill' — see _validate_entity_role. Defaults to 'owner' so every existing "
            "caller of this endpoint is unaffected."
        ),
    )


class GrantEntityOwnerResponse(BaseModel):
    userId: str
    email: str
    # False when they already owned it — the call is idempotent, and the UI can stay quiet
    # rather than claiming it did something.
    granted: bool
    # True when this created their studio_user row, i.e. they have never signed in to Studio.
    userCreated: bool


class PutRbacPolicyRequest(BaseModel):
    """Body for PUT /api/rbac/policies/{resource}/{action} (BTGAI-3248).

    `min_role` is a plain Literal, not the StudioRbacResource/Action pattern: unlike
    resource/action, nothing in this codebase mirrors the four-value `studio_role` type as
    a Python enum (see set_policy's docstring) — this Literal gets the same "reject
    anything else with a 422, not a 500" outcome without inventing one.

    Values use the static hierarchy any_user < skill_sme < owner < super_admin. The policy
    dependency is the complete role gate: scoped roles are checked against the route target
    when one is configured, otherwise against any skill assignment.
    """

    minRole: Literal["owner", "super_admin", "any_user", "skill_sme"] = Field(
        ..., description="The floor require_policy() enforces for this (resource, action)."
    )
    filterByOwner: bool = Field(
        False,
        description=(
            "When true, target routes require minRole on the target entity and collection "
            "routes scope rows to entities where the caller meets minRole."
        ),
    )


class RbacPolicyResponse(BaseModel):
    resource: str
    action: str
    minRole: str
    filterByOwner: bool


# ── routes ───────────────────────────────────────────────────────────────────


async def _effective_role(
    db: AsyncSession, principal: Principal, ownership: Dict[str, List[str]]
) -> EffectiveRole:
    """Highest role for AccessResponse.effectiveRole, cheapest check first.

    `ownership` is already filtered to live entities (owned_entity_ids), so a grant left
    behind on a soft-deleted Expert Agent does not count. The skill_sme lookup reuses
    qualifying_skill_names_by_email, which applies the same liveness rule and is only
    reached for a caller who owns nothing.
    """
    if principal.is_assuming_role:
        # Same rule policy_allows applies to an assumed role.
        return principal.assumed_role
    if principal.is_super_admin:
        return "super_admin"
    if ownership:
        return "owner"
    if await qualifying_skill_names_by_email(db, principal.email, "skill_sme"):
        return "skill_sme"
    return "any_user"


@router.get("/access", response_model=AccessResponse)
async def get_access(
    principal: Principal = Depends(_authenticated_only), db: AsyncSession = Depends(get_db)
):
    """Capability check for the caller (design §5.5). Any signed-in user; no role required.

    NOT admin-guarded: this is how the UI decides whether to render the admin screen at all. A
    non-admin gets `isSuperAdmin: false` and a 200, not a 403 — a 403 would force the frontend to
    treat an expected answer as an error.

    Also the caller's ownership inventory — one map from entity type to the ids they hold a live
    `owner` grant on — so the UI can decide which edit controls to render without probing every
    row for a 403. Reads are open to every authenticated user (§3.1) — this does not change what
    anyone may *see*, only what the UI offers to act on.

    Three properties the frontend has to know about this payload:

    * **Presentation only.** Every write re-decides server-side via require_owner /
      require_eval_owner. Treat it as a hint that is already stale by the time it arrives.
    * **A Super Admin's `ownership` is their real ownership, not everything.** Their override is
      reported once, as `isSuperAdmin`. Ignoring that flag and reading only `ownership` will
      under-report what an admin may do.
    * **Grants only — nothing derived.** An eval run has no owner of its own; the right to start
      or cancel one is read off the Expert Agents it covers, per request. So this map never
      contains eval ids, and their absence says nothing about whether the caller may act on
      them. For that, read the `permissions` block on GET /api/eval/status/{eval_id}.

    Also carries `policies` (BTGAI-3248) — see PolicyCapability's docstring. Resolved with
    the exact same get_policy() + fail-closed-missing-row logic require_policy() uses, so a
    route's real 403 boundary and what this reports can never disagree on the min_role half
    of the decision (per-entity ownership is still not accounted for — see that docstring).
    """
    # One query, and the whole payload. There is no second hop deriving evals from the owned
    # skills — that was the only thing here that scaled with usage rather than with grants.
    #
    # A simulated skill_sme / any_user owns nothing real (strict simulation), so its inventory
    # is empty rather than a query against the caller's real grants. An assumed owner owns
    # exactly what the real user owns, so it reports the real inventory.
    ownership = (
        await owned_entity_ids(db, principal.user_id)
        if principal.uses_real_entity_grants
        else {}
    )
    reviewer_only = await is_reviewer_only(db, principal)

    policies: Dict[str, PolicyCapability] = {}
    for resource, action in _POLICY_CHECKS:
        row = await get_policy(db, resource, action)
        if reviewer_only:
            allowed = row is not None and (
                (resource == StudioRbacResource.Skill and action == StudioRbacAction.Read)
                or (
                    resource == StudioRbacResource.Chat
                    and action == StudioRbacAction.Use
                    and row.min_role in {"any_user", "skill_sme"}
                )
            )
        else:
            allowed = row is not None and await policy_allows(db, principal, row.min_role)
        skill_scope_min_role = (
            "any_user"
            if reviewer_only
            and resource == StudioRbacResource.Skill
            and action == StudioRbacAction.Read
            else row.min_role if row is not None else None
        )
        skill_names = (
            await qualifying_skill_names_by_email(
                db,
                principal.email,
                skill_scope_min_role,
                assumed_role=principal.assumed_role,
            )
            if row is not None
            and row.filter_by_owner
            and not principal.is_super_admin
            and skill_scope_min_role is not None
            else []
        )
        policies[f"{resource.value}:{action.value}"] = PolicyCapability(
            allowed=allowed,
            filterByOwner=bool(row.filter_by_owner) if row is not None else False,
            skillNames=skill_names,
        )

    effective_role = await _effective_role(db, principal, ownership)

    # resolve_principal provisions on first sight, so this read can write a studio_user row.
    await db.commit()
    return AccessResponse(
        isSuperAdmin=principal.is_super_admin,
        isReviewer=principal.is_reviewer,
        email=principal.email,
        effectiveRole=effective_role,
        canAssumeRole=principal.actor_is_super_admin and assume_role_enabled(),
        assumption=(
            RoleAssumptionResponse(
                active=True,
                role=principal.assumed_role,
                expiresAt=principal.assumption_expires_at,
            )
            if principal.is_assuming_role and principal.assumption_expires_at is not None
            else None
        ),
        ownership=ownership,
        policies=policies,
    )


@router.post("/role-assumption", response_model=RoleAssumptionResponse)
async def post_role_assumption(
    body: StartRoleAssumptionRequest,
    principal: Principal = Depends(_assumption_actor_only),
    db: AsyncSession = Depends(get_db),
):
    # The real actor's identity never changes now — even mid-assumption, principal.user_id
    # IS the actor (see resolve_principal), so there is no separate actor_user_id to fall
    # back to any more.
    try:
        role, expires_at = await start_role_assumption(db, principal.user_id, body.role)
    except CannotAssumeRole as exc:
        raise HTTPException(
            status_code=400,
            detail={"code": "INVALID_ROLE", "message": str(exc)},
        )

    await db.commit()
    _audit(
        "assume_role_started",
        actor=principal.email,
        role=role,
        expires_at=expires_at.isoformat(),
        result="success",
    )
    return RoleAssumptionResponse(
        active=True,
        role=role,
        expiresAt=expires_at,
    )


@router.delete("/role-assumption", status_code=204)
async def delete_role_assumption(
    principal: Principal = Depends(_assumption_actor_only),
    db: AsyncSession = Depends(get_db),
):
    revoked = await stop_role_assumption(db, principal.user_id)
    await db.commit()
    _audit(
        "assume_role_ended",
        actor=principal.email,
        role=principal.assumed_role,
        result="success" if revoked else "already_reverted",
    )


@router.get("/owned-skills")
async def get_owned_skill_names(
    principal: Principal = Depends(_authenticated_only),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    """skill_name for every Expert Agent the caller owns, resolved against this Studio
    instance's own `agent` database. Deliberately separate from GET /access, whose
    `ownership` map covers every entity type and returns ids, not names — the Feedback tab
    needs skill *names* because that is what the BFF's feedback rows are tagged with.

    Super admins get `isSuperAdmin: true` and an empty list — they aren't scoped to particular
    skills, so there is nothing to enumerate. An assumed skill_sme / any_user simulates a caller
    with no grants and gets an empty list; everyone else, including an assumed owner, gets their
    real, live owner grants.
    """
    if principal.is_super_admin:
        return {"isSuperAdmin": True, "skills": []}
    if not principal.uses_real_entity_grants:
        # Strict simulation (assumed skill_sme / any_user): real grants are ignored, matching
        # GET /access, which reports no ownership for these roles.
        return {"isSuperAdmin": False, "skills": []}
    return {
        "isSuperAdmin": False,
        "skills": await owned_skill_names_by_email(db, principal.email),
    }


@router.get("/super-admins", response_model=List[SuperAdminEntry])
async def get_super_admins(
    principal: Principal = Depends(_admin_only), db: AsyncSession = Depends(get_db)
):
    """List every live Super Admin."""
    rows = await list_super_admins(db)
    return [
        SuperAdminEntry(
            userId=str(r.user_id),
            email=r.email,
            displayName=r.display_name,
            status=r.status,
            grantedAt=r.granted_at.isoformat() if r.granted_at else None,
            grantedByEmail=r.granted_by_email,
            isSelf=r.user_id == principal.user_id,
        )
        for r in rows
    ]


@router.post("/super-admins", response_model=GrantSuperAdminResponse)
async def post_super_admin(
    body: GrantSuperAdminRequest,
    principal: Principal = Depends(_admin_only),
    db: AsyncSession = Depends(get_db),
):
    """Promote someone to Super Admin by email. Idempotent.

    Takes an email rather than a user_id so anyone in Okta can be promoted, including someone
    who has never opened Studio — their studio_user row is created here. That is what the
    surrogate user_id in studio_user is for: a grant needs an FK target that can exist before
    the person has ever presented a token.
    """
    email = body.email.strip().lower()
    if "@" not in email:
        raise HTTPException(
            status_code=400,
            detail={"code": "INVALID_EMAIL", "message": f"Not an email address: {body.email!r}"},
        )

    target_id, _status, user_created = await provision_user_by_email(db, email)
    try:
        granted = await grant_super_admin(db, target_id, principal.user_id)
    except TargetDeactivated as exc:
        # Roll back the provisioning too — committing a bare identity row for a rejected grant
        # leaves a confusing artifact behind.
        await db.rollback()
        raise HTTPException(
            status_code=400,
            detail={
                "code": "TARGET_DEACTIVATED",
                "message": f"Cannot grant Super Admin to {email}: {exc}.",
            },
        )
    await db.commit()

    _audit(
        "super_admin.grant",
        actor=principal.email,
        target_type="user",
        target_id=str(target_id),
        target_email=email,
        newly_granted=granted,
        user_created=user_created,
    )
    return GrantSuperAdminResponse(
        userId=str(target_id), email=email, granted=granted, userCreated=user_created
    )


@router.delete("/super-admins/{user_id}")
async def delete_super_admin(
    user_id: str,
    principal: Principal = Depends(_admin_only),
    db: AsyncSession = Depends(get_db),
):
    """Demote a Super Admin. Soft revoke — the row stays, with revoked_at / revoked_by set.

    Refused for yourself, and refused for the last remaining admin: with no
    STUDIO_BOOTSTRAP_ADMINS floor, zero admins means admin is unreachable until someone runs SQL
    against the database. Both guards live in middleware/rbac.py.
    """
    try:
        target_id = UUID(user_id)
    except (ValueError, AttributeError):
        # A non-UUID path param cannot name a row; 404 rather than a 500 from a failed cast.
        raise HTTPException(
            status_code=404,
            detail={"code": "NO_SUCH_USER", "message": f"No such user: {user_id}"},
        )

    try:
        await revoke_super_admin(db, target_id, principal.user_id)
    except CannotRevokeSelf:
        raise HTTPException(
            status_code=409,
            detail={
                "code": "CANNOT_REVOKE_SELF",
                "message": (
                    "You cannot remove your own Super Admin role. Ask another Super Admin to do it."
                ),
            },
        )
    except LastSuperAdmin:
        raise HTTPException(
            status_code=409,
            detail={
                "code": "LAST_SUPER_ADMIN",
                "message": (
                    "This is the only Super Admin. Removing it would leave nobody able to "
                    "administer Studio, and the only way back is a direct database insert. "
                    "Grant a second Super Admin first."
                ),
            },
        )
    except NotASuperAdmin:
        raise HTTPException(
            status_code=404,
            detail={
                "code": "NOT_A_SUPER_ADMIN",
                "message": "That user does not currently hold the Super Admin role.",
            },
        )
    except NoSuchUser:
        raise HTTPException(
            status_code=404,
            detail={"code": "NO_SUCH_USER", "message": f"No such user: {user_id}"},
        )
    await db.commit()

    _audit(
        "super_admin.revoke",
        actor=principal.email,
        target_type="user",
        target_id=str(target_id),
    )
    return {"userId": str(target_id), "revoked": True}


async def _lookup_okta_employee(email: str) -> Optional[str]:
    """Return the active Okta employee's display name, or reject the grant."""
    try:
        directory = get_okta_directory_client()
        matches = await directory.search_users(q=email, search=None, limit=20)
    except OktaDirectoryNotConfigured:
        raise HTTPException(
            status_code=503,
            detail={
                "code": "DIRECTORY_UNAVAILABLE",
                "message": "Okta employee validation is not configured.",
            },
        )
    except httpx.TimeoutException:
        raise HTTPException(
            status_code=504,
            detail={
                "code": "DIRECTORY_TIMEOUT",
                "message": "Okta employee validation timed out.",
            },
        )
    except (httpx.ConnectError, httpx.HTTPStatusError):
        raise HTTPException(
            status_code=502,
            detail={
                "code": "DIRECTORY_UNAVAILABLE",
                "message": "Okta employee validation is temporarily unavailable.",
            },
        )

    for match in matches:
        profile = match.get("profile") or {}
        candidate = str(profile.get("email") or "").strip().lower()
        if candidate != email:
            continue
        name = " ".join(
            str(profile.get(field) or "").strip() for field in ("firstName", "lastName")
        ).strip()
        return name or None

    raise HTTPException(
        status_code=400,
        detail={
            "code": "NOT_OKTA_EMPLOYEE",
            "message": "Enter the email address of an active Okta employee.",
        },
    )


@router.get(
    "/reviewers",
    response_model=List[ReviewerEntry],
    responses=_REVIEWER_ERROR_RESPONSES,
)
async def get_reviewers(
    principal: Principal = Depends(_reviewer_manager),
    db: AsyncSession = Depends(get_db),
):
    """List all active global reviewer grants."""
    rows = await list_reviewers(db)
    return [
        ReviewerEntry(
            userId=str(row.user_id),
            email=row.email,
            displayName=row.display_name,
            status=row.status,
            grantedAt=row.granted_at.isoformat() if row.granted_at else None,
            grantedByEmail=row.granted_by_email,
            isSelf=row.user_id == principal.user_id,
            canRemove=(principal.is_super_admin or row.granted_by == principal.user_id),
        )
        for row in rows
    ]


def _normalise_reviewer_emails(emails: List[str]) -> List[str]:
    normalised = list(dict.fromkeys(email.strip().lower() for email in emails))
    if any("@" not in email for email in normalised):
        raise HTTPException(
            status_code=400,
            detail={
                "code": "INVALID_EMAIL",
                "message": "Enter valid Okta employee email addresses.",
            },
        )
    return normalised


async def _validate_reviewer_emails(emails: List[str]) -> Dict[str, Optional[str]]:
    return {email: await _lookup_okta_employee(email) for email in emails}


async def _grant_reviewers(
    db: AsyncSession,
    emails: List[str],
    display_names: Dict[str, Optional[str]],
    principal: Principal,
) -> List[GrantReviewerResult]:
    results: List[GrantReviewerResult] = []
    for email in emails:
        display_name = display_names[email]
        target_id, _status, user_created = await provision_user_by_email(db, email)
        if display_name:
            await db.execute(
                update(StudioUser)
                .where(
                    StudioUser.user_id == target_id,
                    StudioUser.display_name.is_(None),
                )
                .values(display_name=display_name)
            )
        granted = await grant_reviewer(db, target_id, principal.user_id)
        results.append(
            GrantReviewerResult(
                userId=str(target_id),
                email=email,
                displayName=display_name,
                granted=granted,
                userCreated=user_created,
            )
        )
    return results


def _audit_reviewer_grants(results: List[GrantReviewerResult], principal: Principal) -> None:
    for result in results:
        _audit(
            "reviewer.grant",
            actor=principal.email,
            target_type="user",
            target_id=result.userId,
            target_email=result.email,
            newly_granted=result.granted,
            user_created=result.userCreated,
        )


def _audit_reviewer_revokes(results: List[RevokeReviewerResult], principal: Principal) -> None:
    for result in results:
        _audit(
            "reviewer.revoke",
            actor=principal.email,
            target_type="user",
            target_id=result.userId,
        )


@router.post(
    "/reviewers",
    response_model=GrantReviewerResponse,
    responses=_REVIEWER_ERROR_RESPONSES,
)
async def post_reviewer(
    body: GrantReviewerRequest,
    principal: Principal = Depends(_reviewer_manager),
    db: AsyncSession = Depends(get_db),
):
    """Grant reviewer access to verified active Okta employees in one transaction."""
    emails = _normalise_reviewer_emails(body.emails)
    display_names = await _validate_reviewer_emails(emails)
    try:
        results = await _grant_reviewers(db, emails, display_names, principal)
        await db.commit()
    except TargetDeactivated as exc:
        await db.rollback()
        raise HTTPException(
            status_code=400,
            detail={
                "code": "TARGET_DEACTIVATED",
                "message": f"Cannot add reviewers: {exc}.",
            },
        )
    except Exception:
        await db.rollback()
        raise

    _audit_reviewer_grants(results, principal)
    return GrantReviewerResponse(reviewers=results)


def _reviewer_revoke_error(exc: Exception, user_id: str) -> HTTPException:
    if isinstance(exc, CannotRevokeReviewer):
        return HTTPException(
            status_code=403,
            detail={
                "code": "REVIEWER_REMOVE_FORBIDDEN",
                "message": "Only a Super Admin or the user who added this reviewer can remove them.",
            },
        )
    if isinstance(exc, NotAReviewer):
        return HTTPException(
            status_code=404,
            detail={
                "code": "NOT_A_REVIEWER",
                "message": "That user is not currently a reviewer.",
            },
        )
    return HTTPException(
        status_code=404,
        detail={"code": "NO_SUCH_USER", "message": f"No such user: {user_id}"},
    )


@router.patch(
    "/reviewers",
    response_model=UpdateReviewersResponse,
    responses=_REVIEWER_ERROR_RESPONSES,
)
async def update_reviewers(
    body: UpdateReviewersRequest,
    principal: Principal = Depends(_reviewer_manager),
    db: AsyncSession = Depends(get_db),
):
    """Atomically grant and revoke reviewers, committing the complete draft once."""
    emails = _normalise_reviewer_emails(body.addEmails)
    target_ids = list(dict.fromkeys(body.removeUserIds))
    display_names = await _validate_reviewer_emails(emails)

    added: List[GrantReviewerResult] = []
    removed: List[RevokeReviewerResult] = []
    try:
        added = await _grant_reviewers(db, emails, display_names, principal)
        for target_id in target_ids:
            await revoke_reviewer(
                db,
                target_id,
                principal.user_id,
                allow_any=principal.is_super_admin,
            )
            removed.append(RevokeReviewerResult(userId=str(target_id), revoked=True))
        await db.commit()
    except TargetDeactivated as exc:
        await db.rollback()
        raise HTTPException(
            status_code=400,
            detail={
                "code": "TARGET_DEACTIVATED",
                "message": f"Cannot add reviewers: {exc}.",
            },
        )
    except (CannotRevokeReviewer, NotAReviewer, NoSuchUser) as exc:
        await db.rollback()
        raise _reviewer_revoke_error(exc, str(target_id))
    except Exception:
        await db.rollback()
        raise

    _audit_reviewer_grants(added, principal)
    _audit_reviewer_revokes(removed, principal)
    return UpdateReviewersResponse(added=added, removed=removed)


@router.delete(
    "/reviewers",
    response_model=RevokeReviewersResponse,
    responses=_REVIEWER_ERROR_RESPONSES,
)
async def delete_reviewers(
    body: RevokeReviewersRequest,
    principal: Principal = Depends(_reviewer_manager),
    db: AsyncSession = Depends(get_db),
):
    """Soft-revoke multiple global reviewer grants in one transaction."""
    target_ids = list(dict.fromkeys(body.userIds))

    try:
        for target_id in target_ids:
            await revoke_reviewer(
                db,
                target_id,
                principal.user_id,
                allow_any=principal.is_super_admin,
            )
        await db.commit()
    except (CannotRevokeReviewer, NotAReviewer, NoSuchUser) as exc:
        await db.rollback()
        raise _reviewer_revoke_error(exc, str(target_id))
    except Exception:
        await db.rollback()
        raise
    results = [
        RevokeReviewerResult(userId=str(target_id), revoked=True) for target_id in target_ids
    ]
    _audit_reviewer_revokes(results, principal)
    return RevokeReviewersResponse(reviewers=results)


@router.delete(
    "/reviewers/{user_id}",
    response_model=RevokeReviewerResult,
    responses=_REVIEWER_ERROR_RESPONSES,
)
async def delete_reviewer(
    user_id: UUID,
    principal: Principal = Depends(_reviewer_manager),
    db: AsyncSession = Depends(get_db),
):
    """Soft-revoke a global reviewer grant."""
    try:
        await revoke_reviewer(
            db,
            user_id,
            principal.user_id,
            allow_any=principal.is_super_admin,
        )
        await db.commit()
    except (CannotRevokeReviewer, NotAReviewer, NoSuchUser) as exc:
        await db.rollback()
        raise _reviewer_revoke_error(exc, str(user_id))
    except Exception:
        await db.rollback()
        raise

    _audit(
        "reviewer.revoke",
        actor=principal.email,
        target_type="user",
        target_id=str(user_id),
    )
    return RevokeReviewerResult(userId=str(user_id), revoked=True)


@router.put("/policies/{resource}/{action}", response_model=RbacPolicyResponse)
async def put_rbac_policy(
    resource: StudioRbacResource,
    action: StudioRbacAction,
    body: PutRbacPolicyRequest,
    principal: Principal = Depends(_admin_only),
    db: AsyncSession = Depends(get_db),
):
    """Create or overwrite the studio_rbac_policy row for (resource, action) in THIS
    deploy tier's database (BTGAI-3248). Super Admin only.

    `resource`/`action` are path params typed as the enum mirrors, so FastAPI rejects an
    unregistered value with a 422 before this handler runs — the same protection
    require_policy()/get_policy() get at their own call sites (see enums.py).

    Idempotent: a second call with the same body is a no-op write (ON CONFLICT DO
    UPDATE), and a call with a different body simply replaces the row — there is no
    separate POST-vs-PUT split here because a policy floor has no meaningful "already
    exists, refuse" state the way a role grant does.

    Deliberately NOT wired behind require_policy() itself: an admin editing the floor
    that gates OTHER routes should never be gated by whatever floor happens to be
    configured for a resource/action pair that has nothing to do with this one. Super
    Admin — the same unconditional guard every other route in this module uses — is the
    right and sufficient bar.
    """
    before = await get_policy(db, resource, action)
    await set_policy(db, resource, action, body.minRole, body.filterByOwner)
    await db.commit()

    _audit(
        "rbac_policy.set",
        actor=principal.email,
        target_type="rbac_policy",
        target_id=f"{resource.value}:{action.value}",
        before=(
            {"min_role": before.min_role, "filter_by_owner": before.filter_by_owner}
            if before is not None
            else None
        ),
        after={"min_role": body.minRole, "filter_by_owner": body.filterByOwner},
    )
    return RbacPolicyResponse(
        resource=resource.value,
        action=action.value,
        minRole=body.minRole,
        filterByOwner=body.filterByOwner,
    )


# Guard in `dependencies=` rather than as a parameter: this is the one route that never reads the
# principal, and binding a value it ignores invites someone to "clean up the unused variable" and
# delete the guard with it.
@router.get(
    "/users",
    response_model=List[UserSearchEntry],
    dependencies=[Depends(_admin_only)],
)
async def get_users(
    q: str = Query("", min_length=0, description="Match against email or display name."),
    limit: int = Query(20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
):
    """Typeahead for the promote picker.

    Only finds people who already have a studio_user row — signed in at least once, or granted a
    role before. It is a convenience, not a directory, so the UI must keep free-text email entry
    alongside it: POST /super-admins works for anyone in Okta.
    """
    rows = await search_users(db, q, limit)
    return [
        UserSearchEntry(
            userId=str(r.user_id),
            email=r.email,
            displayName=r.display_name,
            status=r.status,
            isSuperAdmin=r.is_super_admin,
        )
        for r in rows
    ]


# ── co-ownership ─────────────────────────────────────────────────────────────
#
# Generic over entity type on purpose: `_entity_owner_only` resolves {entity_type} against
# middleware.rbac.owner_managed_entity_types() per request, so `tool` and `kendra_collection`
# start working the day they get an _ENTITY_EXISTS entry — no route, model or test here
# changes. An unsupported type (including `eval`, which derives its permissions instead of
# holding owner rows) is refused 400 by the guard before any handler below runs.
#
# All three are owner-gated, the list included. It is the management surface, not the read
# surface — §3.1 opens *entity* reads to everyone, which is not the same as opening the
# who-has-access graph.
#
# `role` is an optional query/body param on all three, default "owner" so every existing
# caller is unaffected. "skill_sme" is the only other accepted value, and only when
# entity_type == "skill" (_validate_entity_role) — skill_sme is a skill-specific concept
# (it exists to gate Feedback reads), not a generic second tier for every owner-managed
# entity type. Still guarded by `_entity_owner_only` (an OWNER of the entity, or Super
# Admin) regardless of which role is being listed/granted/revoked — a skill_sme grant is
# weaker than owner, so anyone who could grant owner could always grant the weaker role too.


def _validate_entity_role(entity_type: str, role: str) -> None:
    """400s a skill_sme request against a non-skill entity_type, before any DB round trip.

    skill_sme only exists on skills (studio_role_assignment's scope_shape CHECK constraint
    would accept it for any entity_type — that constraint only cares about the role/NULL
    shape, not which entity_type — so this is an application-level restriction, not a DB
    one, same as `eval` being absent from owner_managed_entity_types for a different reason).
    """
    if role == "skill_sme" and entity_type != "skill":
        raise HTTPException(
            status_code=400,
            detail={
                "code": "INVALID_ROLE",
                "message": f"role=skill_sme is only valid for entity_type=skill, not {entity_type!r}.",
            },
        )


@router.get(
    "/entities/{entity_type}/{entity_id}/owners",
    response_model=List[EntityOwnerEntry],
)
async def get_entity_owners(
    entity_type: str,
    entity_id: str,
    role: Literal["owner", "skill_sme"] = Query("owner"),
    principal: Principal = Depends(_entity_owner_only),
    db: AsyncSession = Depends(get_db),
):
    """Everyone who currently holds `role` on this entity. Defaults to "owner".

    A Super Admin sees the same list as an owner does — real grants only, never a synthetic row
    for themselves. Their override is already reported by /access as `isSuperAdmin`, and
    inventing an owner row here would make the table disagree with what a revoke can act on.
    """
    _validate_entity_role(entity_type, role)
    rows = await list_entity_owners(db, entity_type, entity_id, role=role)
    return [
        EntityOwnerEntry(
            userId=str(r.user_id),
            email=r.email,
            displayName=r.display_name,
            status=r.status,
            grantedAt=r.granted_at.isoformat() if r.granted_at else None,
            grantedByEmail=r.granted_by_email,
            isSelf=r.user_id == principal.user_id,
        )
        for r in rows
    ]


def _record_skill_owner_change(
    db: AsyncSession,
    entity_type: str,
    entity_id: str,
    actor: str,
    role: str,
    *,
    added: Optional[str] = None,
    removed: Optional[str] = None,
) -> None:
    """Stage a skill_audit_log row for an owner/SME grant or revoke. Other entity types have no
    audit table, so they are skipped. The caller commits."""
    if entity_type != StudioEntityType.Skill:
        return
    try:
        skill_id = UUID(entity_id)
    except (ValueError, AttributeError):
        return
    key = "smes" if role == "skill_sme" else "owners"
    record_skill_change(
        db,
        skill_id,
        "entity_owner.grant" if added else "entity_owner.revoke",
        actor,
        {key: {"added": [added] if added else [], "removed": [removed] if removed else []}},
    )


async def _refuse_if_deactivated_skill(db: AsyncSession, entity_type: str, entity_id: str) -> None:
    """409 when an ownership change targets a Deactivated Expert Agent (BTGAI-3776).

    Its owner list is part of the audit record a deactivated agent is kept for, so it is frozen
    along with the rest of the agent. Other entity types have no deactivated state.

    The row is locked FOR UPDATE and the lock lasts until the caller commits. Without it an
    owner change could read "active", then commit after a concurrent deactivation or replacement
    retired the agent: that would alter a frozen audit record, and a grant racing a replacement
    could miss the owner carry-over to the new active agent. Skill lifecycle routes take the
    skill row first and the grant rows after, and this does the same, so the order cannot
    deadlock.
    """
    if entity_type != StudioEntityType.Skill:
        return
    try:
        skill_id = UUID(entity_id)
    except (ValueError, AttributeError):
        return
    status = (
        await db.execute(
            select(Skill.status)
            .where(Skill.skill_id == skill_id, Skill.deleted_at.is_(None))
            .with_for_update()
        )
    ).scalar_one_or_none()
    if (status or "").strip().lower() == SKILL_STATUS_DEACTIVATED:
        raise HTTPException(
            status_code=409,
            detail={
                "code": "SKILL_DEACTIVATED",
                "message": "This Expert Agent is deactivated and read-only.",
            },
        )


@router.post(
    "/entities/{entity_type}/{entity_id}/owners",
    response_model=GrantEntityOwnerResponse,
)
async def post_entity_owner(
    entity_type: str,
    entity_id: str,
    body: GrantEntityOwnerRequest,
    principal: Principal = Depends(_entity_owner_only),
    db: AsyncSession = Depends(get_db),
):
    """Add a co-owner (or, with role="skill_sme", an SME) to this entity, by email. Idempotent.

    Takes an email rather than a user_id for the same reason POST /super-admins does: the person
    being added may never have opened Studio, and their studio_user row is created here so the
    grant has an FK target.

    The new co-owner's access is live on their **next request** — no re-login, no TTL. That is
    what middleware/rbac.py's identity-only cache buys (see the note on `_user_cache`), and it is
    the reason this endpoint is usable at all: a role cache would mean telling people to sign out
    and back in after every grant.
    """
    _validate_entity_role(entity_type, body.role)
    await _refuse_if_deactivated_skill(db, entity_type, entity_id)
    email = body.email.strip().lower()
    if "@" not in email:
        raise HTTPException(
            status_code=400,
            detail={"code": "INVALID_EMAIL", "message": f"Not an email address: {body.email!r}"},
        )

    # §5.3 puts the super_admin bypass (step 2) ahead of the existence check (step 3), so for an
    # admin the guard never looked at whether this entity is real. Harmless on the routes that
    # bypass into a handler with its own 404 — but this handler WRITES, and an owner grant against
    # an id that names nothing is a row no revoke will ever be aimed at and no inventory will ever
    # report. Checked here rather than by reordering the shared ladder, which would change the
    # decision order for every route using require_owner.
    #
    # Conditional on is_super_admin, and NOT because the query is expensive: for any other caller
    # require_entity_owner has already run this exact lookup — and had to, since the 404-before-403
    # ordering is what stops a non-owner learning that an id is real. Repeating it unconditionally
    # would be a second round trip that can only ever confirm what the guard just established.
    # DELETE needs no equivalent: a nonexistent entity has no grants, so revoke_entity_owner
    # already raises NotAnOwner.
    if principal.is_super_admin and not await entity_exists(db, entity_type, entity_id):
        raise HTTPException(
            status_code=404,
            detail={"code": "NOT_FOUND", "message": f"No such {entity_type}: {entity_id}"},
        )

    target_id, _status, user_created = await provision_user_by_email(db, email)
    try:
        granted = await grant_entity_owner(
            db, target_id, entity_type, entity_id, principal.user_id, role=body.role
        )
    except TargetDeactivated as exc:
        # Roll back the provisioning too — committing a bare identity row for a rejected grant
        # leaves a confusing artifact behind.
        await db.rollback()
        raise HTTPException(
            status_code=400,
            detail={
                "code": "TARGET_DEACTIVATED",
                "message": f"Cannot make {email} an owner: {exc}.",
            },
        )
    except NoSuchUser:
        # provision_user_by_email just returned this id, so reaching here means the row vanished
        # between the two statements. Not reachable in practice; mapped rather than left to 500.
        await db.rollback()
        raise HTTPException(
            status_code=404,
            detail={"code": "NO_SUCH_USER", "message": f"No such user: {email}"},
        )
    if granted:
        _record_skill_owner_change(db, entity_type, entity_id, principal.email, body.role, added=email)
    await db.commit()

    _audit(
        "entity_owner.grant",
        actor=principal.email,
        target_type=entity_type,
        target_id=entity_id,
        grantee_user_id=str(target_id),
        grantee_email=email,
        role=body.role,
        newly_granted=granted,
        user_created=user_created,
    )
    return GrantEntityOwnerResponse(
        userId=str(target_id), email=email, granted=granted, userCreated=user_created
    )


@router.delete("/entities/{entity_type}/{entity_id}/owners/{user_id}")
async def delete_entity_owner(
    entity_type: str,
    entity_id: str,
    user_id: str,
    role: Literal["owner", "skill_sme"] = Query("owner"),
    principal: Principal = Depends(_entity_owner_only),
    db: AsyncSession = Depends(get_db),
):
    """Remove a co-owner (or, with role="skill_sme", an SME). Soft revoke — the row stays,
    with revoked_at / revoked_by set.

    Removing **yourself** is allowed: renouncing one entity is a legitimate act, and unlike a
    global Super Admin demotion it strands nothing (any remaining owner, or any Super Admin, can
    add you back). The last active owner cannot be removed, whoever asks — that guard lives in
    middleware/rbac.py, so it catches the self-revoke case too. There is no equivalent floor for
    role="skill_sme" — see revoke_entity_owner's docstring for why losing every SME is not the
    same kind of lockout as losing every owner.
    """
    _validate_entity_role(entity_type, role)
    await _refuse_if_deactivated_skill(db, entity_type, entity_id)
    try:
        target_id = UUID(user_id)
    except (ValueError, AttributeError):
        # A non-UUID path param cannot name a row; 404 rather than a 500 from a failed cast.
        raise HTTPException(
            status_code=404,
            detail={"code": "NO_SUCH_USER", "message": f"No such user: {user_id}"},
        )

    try:
        await revoke_entity_owner(
            db, target_id, entity_type, entity_id, principal.user_id, role=role
        )
    except LastOwner:
        raise HTTPException(
            status_code=409,
            detail={
                "code": "LAST_OWNER",
                "message": (
                    f"This is the only active owner of the {entity_type}. Removing it would "
                    "leave nobody able to edit it — only a Super Admin could act on it, and "
                    "only a Super Admin could hand it back. Add another owner first."
                ),
            },
        )
    except NotAnOwner:
        raise HTTPException(
            status_code=404,
            detail={
                "code": "NOT_AN_OWNER",
                "message": f"That user does not currently own this {entity_type}.",
            },
        )
    except NoSuchUser:
        raise HTTPException(
            status_code=404,
            detail={"code": "NO_SUCH_USER", "message": f"No such user: {user_id}"},
        )
    if entity_type == StudioEntityType.Skill:
        revoked_email = (
            await db.execute(select(StudioUser.email).where(StudioUser.user_id == target_id))
        ).scalar_one_or_none()
        _record_skill_owner_change(
            db, entity_type, entity_id, principal.email, role, removed=revoked_email or str(target_id)
        )
    await db.commit()

    _audit(
        "entity_owner.revoke",
        actor=principal.email,
        target_type=entity_type,
        target_id=entity_id,
        grantee_user_id=str(target_id),
        role=role,
    )
    return {"userId": str(target_id), "revoked": True}
