"""Pydantic request/response models for the AI Studio API.

Extracted from ``main.py`` so the request/response contract lives in one place
and can be imported without pulling in the full FastAPI app. Behavior is
unchanged — these are the same models, moved verbatim.
"""

from datetime import datetime
from typing import Any, Dict, List, Literal, Optional
from uuid import UUID

from pydantic import BaseModel, Field, field_validator

from enums import CollectionSource, ToolStatus
from skills.status import SkillStatus
from validation import _reject_unsafe_url


# ---------------------------------------------------------------------------
# Collections
# ---------------------------------------------------------------------------
class CollectionResponse(BaseModel):
    id: str
    name: str
    description: Optional[str]
    status: Optional[str]
    details: Optional[List[Dict[str, Any]]] = Field(default_factory=list)


class CollectionDetailResponse(BaseModel):
    id: str
    datasource_type: Optional[str]
    datasource_url: Optional[str]
    datasource_name: Optional[str]
    status: Optional[str]


# Collection models that match your database schema
class CreateCollectionRequest(BaseModel):
    name: str
    description: Optional[str] = None
    status: Optional[str] = "ready"
    lastModifiedUser: Optional[str] = "system"


class UpdateCollectionRequest(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    status: Optional[str] = None


# ---------------------------------------------------------------------------
# Tools
# ---------------------------------------------------------------------------
class ToolListResponse(BaseModel):
    """Shape returned by GET /api/tools (any authenticated user).

    Deliberately omits awsSecretName — that's the Secrets Manager path backing a tool's
    auth credentials, and readers of the list have no ownership/admin relationship to the
    tool, unlike the Super-Admin-only create/update routes that return ToolResponse.
    """

    id: str
    name: str
    mcpServerName: Optional[str] = None
    toolNames: Optional[List[str]] = None
    description: Optional[str] = None
    inputSchema: Optional[Dict[str, Any]] = None
    mcpUrl: Optional[str] = None
    status: Optional[ToolStatus] = ToolStatus.Active
    authMethod: Optional[str] = "none"
    toolCount: Optional[int] = 0
    lastModifiedDate: Optional[str] = None
    lastModifiedUser: Optional[str] = None


class ToolResponse(ToolListResponse):
    awsSecretName: Optional[str] = None


class CreateToolRequest(BaseModel):
    mcpUrl: str
    mcpServerName: str
    toolNames: List[str] = Field(default_factory=list)
    toolDetails: List[Dict[str, Any]] = Field(default_factory=list)
    authMethod: str = "none"  # none | m2m_auth0 | okta_bearer | okta_workload | okta_agent_delegated | api_key
    # Auth0 M2M fields
    auth0ClientId: Optional[str] = None
    auth0ClientSecret: Optional[str] = None
    auth0Audience: Optional[str] = None
    auth0TokenUrl: Optional[str] = None
    # Okta workload (private key JWT) — secret name only, no inline credentials
    workloadTokenEndpoint: Optional[str] = None
    workloadAudience: Optional[str] = None
    workloadScope: Optional[str] = None
    # API key field
    apiKey: Optional[str] = None

    @field_validator("mcpUrl", "auth0TokenUrl", "workloadTokenEndpoint")
    @classmethod
    def _validate_urls(cls, v: Optional[str]) -> Optional[str]:
        return _reject_unsafe_url(v)


class UpdateToolRequest(BaseModel):
    mcpServerName: Optional[str] = None
    mcpUrl: Optional[str] = None
    toolNames: Optional[List[str]] = None
    toolDetails: Optional[List[Dict[str, Any]]] = None
    status: Optional[ToolStatus] = None
    authMethod: Optional[str] = None
    auth0ClientId: Optional[str] = None
    auth0ClientSecret: Optional[str] = None
    auth0Audience: Optional[str] = None
    auth0TokenUrl: Optional[str] = None
    apiKey: Optional[str] = None

    @field_validator("mcpUrl", "auth0TokenUrl")
    @classmethod
    def _validate_urls(cls, v: Optional[str]) -> Optional[str]:
        return _reject_unsafe_url(v)


class DiscoverToolsRequest(BaseModel):
    mcpUrl: str
    authMethod: str = "none"  # none | m2m_auth0 | okta_bearer | okta_workload | okta_agent_delegated | api_key
    auth0ClientId: Optional[str] = None
    auth0ClientSecret: Optional[str] = None
    auth0Audience: Optional[str] = None
    auth0TokenUrl: Optional[str] = None
    workloadTokenEndpoint: Optional[str] = None
    workloadAudience: Optional[str] = None
    workloadScope: Optional[str] = None
    apiKey: Optional[str] = None

    @field_validator("mcpUrl", "auth0TokenUrl", "workloadTokenEndpoint")
    @classmethod
    def _validate_urls(cls, v: Optional[str]) -> Optional[str]:
        return _reject_unsafe_url(v)


class DiscoveredTool(BaseModel):
    name: str
    description: Optional[str] = None
    requiredScope: Optional[str] = None
    inputSchema: Optional[Dict[str, Any]] = None


class DiscoverToolsResponse(BaseModel):
    tools: List[DiscoveredTool]
    serverName: Optional[str] = None


class DataTypeMappingResponse(BaseModel):
    datasource_type: str
    datasource_field_name: str
    description: Optional[str] = None


# ---------------------------------------------------------------------------
# Okta directory
# ---------------------------------------------------------------------------
class OktaUserSummary(BaseModel):
    fullName: Optional[str] = None
    email: Optional[str] = None


class OktaUserSearchResponse(BaseModel):
    users: List[OktaUserSummary]


# ---------------------------------------------------------------------------
# Skills
# ---------------------------------------------------------------------------
class SkillCategoryResponse(BaseModel):
    category_id: str
    category_name: str
    display_name: str
    category_description: Optional[str] = None


class SkillAuditLogEntry(BaseModel):
    audit_id: int
    skill_id: str
    # None once the skill row is gone; audit rows outlive a renamed or hard-deleted skill.
    skill_name: Optional[str] = None
    action: str
    changed_by: str
    changed_at: datetime
    changes: Dict[str, Any] = Field(default_factory=dict)
    request_id: Optional[str] = None


class SkillAuditLogPage(BaseModel):
    items: List[SkillAuditLogEntry]
    # Pass as `before` to fetch the next (older) page; None on the last page.
    next_cursor: Optional[int] = None


class DigitalCoworkerResponse(BaseModel):
    id: str
    category_name: str
    display_name: str
    slug: str
    subtitle: Optional[str] = None
    capabilities: List[str] = Field(default_factory=list)
    status: Literal["active", "pending", "inactive"]
    display_order: Optional[int] = None
    has_logo: bool
    skill_count: int
    created_at: datetime
    updated_at: datetime


class DigitalCoworkerListResponse(BaseModel):
    items: List[DigitalCoworkerResponse]
    total: int


class DigitalCoworkerWriteBase(BaseModel):
    display_name: str = Field(min_length=1, max_length=100)
    slug: Optional[str] = Field(
        default=None,
        min_length=1,
        max_length=100,
        pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$",
    )
    subtitle: Optional[str] = Field(default=None, max_length=200)
    capabilities: List[str] = Field(default_factory=list, max_length=5)
    status: Literal["active", "pending", "inactive"] = "active"
    display_order: Optional[int] = Field(default=None, ge=0)
    logo_svg: Optional[str] = Field(default=None, max_length=100 * 1024)

    @field_validator("display_name")
    @classmethod
    def _strip_display_name(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("display_name must not be blank")
        return stripped

    @field_validator("subtitle")
    @classmethod
    def _strip_subtitle(cls, value: Optional[str]) -> Optional[str]:
        return value.strip() or None if value is not None else None

    @field_validator("capabilities")
    @classmethod
    def _validate_capabilities(cls, values: List[str]) -> List[str]:
        normalized: List[str] = []
        seen = set()
        for value in values:
            item = value.strip()
            if not item:
                raise ValueError("capabilities must not contain blank values")
            if len(item) > 200:
                raise ValueError("each capability must be at most 200 characters")
            key = item.casefold()
            if key in seen:
                raise ValueError("capabilities must be unique")
            seen.add(key)
            normalized.append(item)
        return normalized


class CreateDigitalCoworkerRequest(DigitalCoworkerWriteBase):
    category_name: str = Field(min_length=1, max_length=100)

    @field_validator("category_name")
    @classmethod
    def _strip_category_name(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("category_name must not be blank")
        return value


class UpdateDigitalCoworkerRequest(BaseModel):
    display_name: Optional[str] = Field(default=None, min_length=1, max_length=100)
    slug: Optional[str] = Field(
        default=None,
        min_length=1,
        max_length=100,
        pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$",
    )
    subtitle: Optional[str] = Field(default=None, max_length=200)
    capabilities: Optional[List[str]] = Field(default=None, max_length=5)
    status: Optional[Literal["active", "pending", "inactive"]] = None
    display_order: Optional[int] = Field(default=None, ge=0)
    logo_svg: Optional[str] = Field(default=None, max_length=100 * 1024)

    @field_validator("display_name")
    @classmethod
    def _strip_display_name(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        value = value.strip()
        if not value:
            raise ValueError("display_name must not be blank")
        return value

    @field_validator("subtitle")
    @classmethod
    def _strip_subtitle(cls, value: Optional[str]) -> Optional[str]:
        return value.strip() or None if value is not None else None

    @field_validator("capabilities")
    @classmethod
    def _validate_capabilities(cls, values: Optional[List[str]]) -> Optional[List[str]]:
        if values is None:
            return None
        return DigitalCoworkerWriteBase._validate_capabilities(values)


class DigitalCoworkerOrderItem(BaseModel):
    id: UUID
    display_order: int = Field(ge=0)


class ReorderDigitalCoworkersRequest(BaseModel):
    items: List[DigitalCoworkerOrderItem] = Field(min_length=1)

    @field_validator("items")
    @classmethod
    def _validate_unique_items(
        cls, values: List[DigitalCoworkerOrderItem]
    ) -> List[DigitalCoworkerOrderItem]:
        ids = [item.id for item in values]
        display_orders = [item.display_order for item in values]
        if len(ids) != len(set(ids)):
            raise ValueError("digital coworker IDs must be unique")
        if len(display_orders) != len(set(display_orders)):
            raise ValueError("display orders must be unique")
        return values


class DigitalCoworkerLogoResponse(BaseModel):
    id: str
    has_logo: bool
    message: str


class UtteranceResponse(BaseModel):
    utterance_id: str
    utterance_text: str
    last_updated_by: Optional[str] = Field(
        default=None,
        description="Last updater stored on the utterance row, typically an email or system identifier.",
    )
    created_by: Optional[str] = Field(
        default=None,
        description="Creator stored on the utterance row, typically an email or system identifier.",
    )
    created_at: Optional[datetime] = Field(
        default=None, description="Creation timestamp of the persisted utterance row."
    )
    updated_at: Optional[datetime] = Field(
        default=None,
        description="Last-modified timestamp of the persisted utterance row (BTGAI-3405).",
    )


class EditUtteranceRequest(BaseModel):
    utterance_text: str


class DeleteUtteranceResponse(UtteranceResponse):
    success: bool


class BulkDeleteUtterancesRequest(BaseModel):
    utterance_ids: List[UUID] = Field(min_length=1, max_length=500)


class BulkDeleteUtterancesResponse(BaseModel):
    """Success acknowledges the whole request; absent/out-of-scope IDs are no-ops."""

    success: bool
    deleted_utterance_ids: List[UUID]


class SkillOwnerResponse(BaseModel):
    """One active holder of an `owner` grant on the skill.

    Display only — every write is still decided by require_owner. Deactivated holders are absent
    (see middleware.rbac.active_owners_by_entity); the owner-gated
    /api/rbac/entities/skill/{id}/owners route remains the surface that lists them, because it is
    the one you revoke from.

    `status` is therefore always "active" today. Kept explicit rather than implied so the field
    means the same thing here as it does on EntityOwnerEntry, and so widening the filter later
    does not change the shape.
    """

    user_id: str
    email: str
    display_name: Optional[str] = None
    status: str


class SkillToolResponse(BaseModel):
    tool_id: str
    tool_name: Optional[str] = None
    injected_params: Optional[Dict[str, Any]] = Field(default_factory=dict)


class SkillResponse(BaseModel):
    skill_id: str
    skill_name: str
    skill_description: str
    status: SkillStatus = SkillStatus.Draft
    system_prompt_name: Optional[str] = None
    guardrail_config: Optional[Dict[str, Any]] = None
    escalation_rule: Optional[Dict[str, Any]] = None
    created_at: str
    updated_at: str
    category_id: Optional[str] = None
    category_name: Optional[str] = None
    category_display_name: Optional[str] = None
    collection_id: Optional[str] = None
    collection_source: Optional[str] = None
    collection_name: Optional[str] = None
    created_by: Optional[str] = None
    last_updated_by: Optional[str] = None
    tools: Optional[List[SkillToolResponse]] = Field(default_factory=list)
    utterances: Optional[List[UtteranceResponse]] = Field(default_factory=list)
    # Active owners of this skill. Empty rather than absent when nobody holds a live grant —
    # "no owners" and "owners not loaded" would otherwise be the same value to the UI.
    owners: List[SkillOwnerResponse] = Field(default_factory=list)
    # Clone provenance: the skill this one was cloned from, or None if authored directly.
    # source_skill_name is denormalized alongside the id so the UI can render "Cloned from X"
    # and the inherited-RAG-binding notice without a second round trip per skill.
    source_skill_id: Optional[str] = None
    source_skill_name: Optional[str] = None


class CloneSkillRequest(BaseModel):
    """Body for POST /api/skills/{skill_id}/clone.

    Everything the clone needs is read from the source skill — including, per BTGAI-3311,
    its owners — so this is empty by design. The one field exists only so an API caller
    can pick the new name up front. The UI does not send it: it relies on the server's
    generated "<name>-clone" and lets the user rename afterwards in the edit form.
    """

    skill_name: Optional[str] = None


class CreateSkillRequest(BaseModel):
    skill_name: str
    skill_description: str
    # NOT NULL FK in the DB (skill.category_id references skill_category, ON DELETE CASCADE) —
    # every skill must belong to a category from creation, there is no "uncategorized" state.
    category_id: str
    collection_id: Optional[str] = None
    collection_source: Optional[CollectionSource] = None
    status: Optional[SkillStatus] = SkillStatus.Draft
    system_prompt_name: Optional[str] = None
    system_prompt_content: Optional[str] = None
    utterances: Optional[List[str]] = Field(default_factory=list)
    tool_ids: Optional[List[str]] = Field(default_factory=list)
    guardrail_config: Optional[Dict[str, Any]] = None
    escalation_rule: Optional[Dict[str, Any]] = None
    # Co-owners to grant alongside the creator, who is always an owner of what they create
    # (design §5.3 step 3). Additive, so a typo'd list cannot produce a skill its creator
    # cannot edit. See the note on UpdateSkillRequest.owners for why these are emails.
    owners: Optional[List[str]] = None


class AdminUpsertSkillRequest(CreateSkillRequest):
    """Body for PUT /api/skills/admin/{skill_id}: CreateSkillRequest plus caller-set attribution."""

    created_by: str
    last_updated_by: Optional[str] = None
    primary_owner: str


class UpdateSkillRequest(BaseModel):
    skill_name: Optional[str] = None
    skill_description: Optional[str] = None
    category_id: Optional[str] = None
    collection_id: Optional[str] = None
    collection_source: Optional[CollectionSource] = None
    status: Optional[SkillStatus] = None
    system_prompt_content: Optional[str] = None
    utterances: Optional[List[str]] = None
    guardrail_config: Optional[Dict[str, Any]] = None
    escalation_rule: Optional[Dict[str, Any]] = None
    # The desired ACTIVE owner set, declaratively: whoever is listed ends up an owner, whoever
    # is currently an active owner and is not listed is revoked.
    #
    # Emails, not user_ids, and asymmetric with the SkillOwnerResponse objects this returns —
    # the same trade POST /api/rbac/entities/{type}/{id}/owners makes. A colleague who has never
    # opened Studio has no user_id to name yet; their row is created on grant.
    #
    # Omitted OR empty means "leave owners alone". Empty is not "remove everyone": the only
    # request that could empty the set is one the last-active-owner floor would refuse anyway,
    # and reading a blank field as "revoke every owner" makes an unrelated save destructive.
    #
    # Only ACTIVE owners are reconciled. A deactivated holder is invisible here — it is absent
    # from the owners this returns, so a UI round-tripping GET -> PUT would otherwise revoke it
    # by omission. Removing one is DELETE /api/rbac/entities/{type}/{id}/owners/{user_id}, which
    # lists deactivated holders precisely so it can.
    owners: Optional[List[str]] = None


class GenerateSkillPromptRequest(BaseModel):
    skill_name: str
    skill_description: str


class GenerateUtterancesRequest(BaseModel):
    skill_name: str
    skill_description: str
    existing_utterances: Optional[List[str]] = Field(default_factory=list)
    document_context: Optional[str] = None


class GenerateSkillsRequest(BaseModel):
    requirements_text: str


class CompareSkillsRequest(BaseModel):
    generated_skills: List[Dict[str, Any]]  # [{skill_name, skill_description}]
    existing_skills: List[Dict[str, Any]]  # [{skill_name, skill_description}]


class ExtractPdfRequest(BaseModel):
    pdf_base64: str


class ParseDocumentRequest(BaseModel):
    file_base64: str
    file_type: str  # "pdf", "docx", or "doc"


class CreateCategoryRequest(BaseModel):
    category_name: str
    category_description: Optional[str] = None


class AddSkillToolRequest(BaseModel):
    tool_id: str
    injected_params: Optional[Dict[str, Any]] = Field(default_factory=dict)


class ConvertEscalationRulesRequest(BaseModel):
    blocked_topics: List[str] = Field(default_factory=list)
    description: str = ""


class ConvertEscalationRulesFromDescriptionRequest(BaseModel):
    description: str


# ---------------------------------------------------------------------------
# RAG
# ---------------------------------------------------------------------------
class RagQueryBody(BaseModel):
    query: str
    k: int = 5
    collection_ids: Optional[List[str]] = None


class RagSourcesBody(BaseModel):
    query_id: str


class RagFgaCheckBody(BaseModel):
    subject: str
    object: str
    relation: str = "can_read"


class RagFgaTuplesBody(BaseModel):
    object: Optional[str] = ""
    user: Optional[str] = ""
    relation: Optional[str] = ""
    max_tuples: int = 500


class RagStreamBody(BaseModel):
    query: str
    k: int = 5
    collection_ids: Optional[List[str]] = None
    system_prompt: Optional[str] = None
    prompt_name: Optional[str] = None


class RagPromptSaveBody(BaseModel):
    name: str
    body: str


# ---------------------------------------------------------------------------
# Utterance / description collision check (design-time)
# ---------------------------------------------------------------------------
class CollisionOwnerResponse(BaseModel):
    name: Optional[str]
    email: str


class UtteranceCollisionMatch(BaseModel):
    utterance_text: str
    utterance_id: Optional[str] = Field(
        default=None,
        description="Persisted source utterance ID belonging to the requested skill; null for unsaved or ambiguous text.",
    )
    matched_skill_id: str
    matched_skill_name: str
    matched_utterance_text: str
    matched_utterance_id: Optional[str] = Field(
        default=None,
        description="Utterance ID belonging to the matched skill, not the source skill.",
    )
    similarity: float
    owners: List[CollisionOwnerResponse] = Field(default_factory=list)


class DescriptionCollisionMatch(BaseModel):
    matched_skill_id: str
    matched_skill_name: str
    similarity: float
    owners: List[CollisionOwnerResponse] = Field(default_factory=list)


class CheckCollisionsRequest(BaseModel):
    # None on the create flow (skill doesn't exist yet, so there's nothing to
    # exclude from the comparison). Set on the edit flow so a skill's own
    # rows never show up as a "collision" against itself.
    skill_id: Optional[str] = None
    skill_name: Optional[str] = None
    skill_description: Optional[str] = None
    utterances: List[str] = Field(default_factory=list)
    # Restricts utterance matches to skills in these statuses. None keeps the
    # edit-flow behaviour of checking every non-deactivated skill; the
    # move-to-staging gate only blocks on active, pending, and staging skills.
    statuses: Optional[List[SkillStatus]] = None


class CheckCollisionsResponse(BaseModel):
    utterance_collisions: List[UtteranceCollisionMatch]
    description_collisions: List[DescriptionCollisionMatch]
    # Whether each check actually ran — distinguishes "checked, found
    # nothing" from "skipped because there was nothing to check" (e.g. an
    # empty description). Without this the client can't tell the two apart.
    description_checked: bool
    utterances_checked: bool
