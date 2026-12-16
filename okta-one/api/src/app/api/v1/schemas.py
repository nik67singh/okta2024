"""Pydantic request / response schemas for the v1 API."""

from __future__ import annotations

from typing import Annotated, Any, Literal, Optional
from uuid import UUID

from pydantic import AfterValidator, BaseModel, Field


# ── Request models ────────────────────────────────────────────────────────


def _normalize_uuid(value: str) -> str:
    """Validate a UUID while keeping the JSON-facing value a string."""
    try:
        return str(UUID(value))
    except (AttributeError, TypeError, ValueError) as exc:
        raise ValueError("must be a valid UUID") from exc


PinnedId = Annotated[str, AfterValidator(_normalize_uuid)]
PinnedSkillIds = list[PinnedId]
PinnedCategoryIds = Annotated[list[PinnedId], Field(max_length=20)]


class CompleteLinkRequest(BaseModel):
    pass  # Body kept for future extensibility; no fields required for the STS retry


class ChatRequest(BaseModel):
    message: str
    thread_id: Optional[str] = None
    pinned_skill_ids: PinnedSkillIds | None = None
    pinned_category_ids: PinnedCategoryIds | None = None


class ExchangeCodeRequest(BaseModel):
    code: str
    state: str


class EvalRequest(ChatRequest):
    pass


# ── Response models ───────────────────────────────────────────────────────


class RedirectResponse(BaseModel):
    redirect_url: str
    browser_binding: Optional[str] = None


class UserInfo(BaseModel):
    sub: Optional[str] = None
    email: Optional[str] = None
    name: Optional[str] = None
    country: Optional[str] = None
    state: Optional[str] = None
    department: Optional[str] = None
    direct_report: Optional[bool] = None
    location: Optional[str] = None
    manager: Optional[str] = None
    worker_type: Optional[str] = None
    employee_number: Optional[str] = None


class CallbackResponse(BaseModel):
    redirect_url: str
    user: UserInfo
    external_redirect_url: Optional[str] = None
    browser_binding: Optional[str] = None


class ExchangeCodeResponse(BaseModel):
    access_token: str
    token_type: Literal["Bearer"] = "Bearer"
    expires_in: int
    user: UserInfo
    connectors: Optional[dict[str, ConnectorStatusResponse]] = None
    token_ref_id: Optional[str] = None
    interaction_uris: Optional[dict[str, str]] = None


class ResolveTokenRequest(BaseModel):
    ref_id: str
    connector_id: Optional[str] = None


class ResolveTokenResponse(BaseModel):
    ref_id: str
    refreshed: bool
    tokens: dict[str, str]


class ResolveAgentTokenRequest(BaseModel):
    category_name: str


class ResolveAgentTokenResponse(BaseModel):
    access_token: str
    token_type: Literal["Bearer"] = "Bearer"
    expires_in: int


class ConnectorStatusResponse(BaseModel):
    connected: bool
    error: Optional[str] = None
    user_info: Optional[dict] = None


class MeResponse(BaseModel):
    authenticated: bool
    user: Optional[UserInfo] = None
    connectors: Optional[dict[str, ConnectorStatusResponse]] = None
    token_ref_id: Optional[str] = None
    interaction_uris: Optional[dict[str, str]] = None
    # False when agent delegation is on and this user has no authorization for
    # the delegating agent (Dex today): the session works, but chat and eval
    # runs answer 401 until a new login. Named for the role, not the agent.
    agent_authorized: bool = True


class OkResponse(BaseModel):
    ok: bool


# Logout returns the same shape as any other ok response — kept as an alias
# so the endpoint keeps a semantically-named response_model in OpenAPI.
LogoutResponse = OkResponse


class LinkStartResponse(BaseModel):
    interaction_uri: Optional[str] = None
    data_handle: Optional[str] = None
    already_connected: bool = False


class LinkCompleteResponse(BaseModel):
    ok: bool
    status: ConnectorStatusResponse


class ChatResponse(BaseModel):
    thread_id: str
    message: str


class ServiceNowTicket(BaseModel):
    """A single ServiceNow ticket in the caller's ticket list."""

    number: str
    short_description: str
    description: str
    status: str
    created_at: str  # ServiceNow sys_created_on (display value)
    url: str  # Deep link to open the record in ServiceNow
    domain: str  # Ticket domain: "IT" (incident), "HR", or "T&E"


class ServiceNowTicketsResponse(BaseModel):
    tickets: list[ServiceNowTicket]


class ServiceNowNotLinkedDetail(BaseModel):
    """Body of the 409 returned when ServiceNow is not connected.

    ``error`` is the machine-readable code (``connector_not_linked``);
    ``interaction_uri`` is the consent URL the client can send the user to, when
    Okta has surfaced one (may be null).
    """

    error: str
    interaction_uri: Optional[str] = None


class ServiceNowNotLinkedResponse(BaseModel):
    """FastAPI wraps ``HTTPException.detail`` under a ``detail`` key — this models
    the actual 409 payload shape so the OpenAPI docs match the response."""

    detail: ServiceNowNotLinkedDetail


class ErrorResponse(BaseModel):
    error: str
    redirect_url: Optional[str] = None
    detail: Optional[str] = None


# ── LangGraph proxy (Phase 1 stubs) ───────────────────────────────────────
# These shapes are intentionally modelled on what LangGraph Server emits so
# the frontend parser built against the stubs continues to work in Phase 2
# when we wire the real SDK.


class ThreadMetadata(BaseModel):
    """Metadata attached to every thread for ownership + routing."""

    user_sub: str
    channel: str = "web"
    pinned_skill_ids: Optional[list[str]] = None
    pinned_category_ids: list[str] | None = None
    client: Optional[str] = None
    traffic_type: Optional[str] = None


class Thread(BaseModel):
    """A LangGraph conversation thread.

    ``title_status`` tracks asynchronous title generation so the client can
    show a deterministic loading state instead of guessing from the title
    string:

    * ``ready``   — title is final (explicit title, or generation succeeded).
    * ``pending`` — a title is being generated in the background.
    * ``failed``  — generation failed; ``title`` holds a deterministic fallback.
    """

    thread_id: str
    created_at: str  # ISO 8601
    updated_at: str  # ISO 8601
    title: str
    title_status: Literal["ready", "pending", "failed"] = "ready"
    metadata: ThreadMetadata


class ThreadList(BaseModel):
    threads: list[Thread]


class ThinkingStep(BaseModel):
    """One entry in an AI turn's reasoning trail.

    Persisted by the agent on ``AIMessage.response_metadata.status_trail``.
    Human-facing text is carried in ``text``; ``node`` is the originating
    graph node name and is retained for diagnostics.
    """

    node: str
    text: str


class Source(BaseModel):
    """A citation source attached to an AI turn.

    Persisted by the agent on ``AIMessage.response_metadata.sources``.
    """

    uri: str
    title: str


class A2uiComponent(BaseModel):
    """A domain-owned UI component an AI turn asks the client to render (A2UI).

    Persisted by the agent on ``AIMessage.response_metadata.a2ui``. ``scope`` +
    ``component`` select it from the client's static registry (e.g. ``revai`` /
    ``pull_engagement_history``); ``parameters`` pass through untouched.
    ``skill_id`` is the skill that produced it — the client pins the
    component's submission (a new turn) back to it.
    """

    scope: str
    component: str
    parameters: dict[str, Any] = {}
    skill_id: Optional[str] = None


class HitlApproval(BaseModel):
    """Structured payload for rendering a HITL approval card on the client.

    Attached to AI messages (both the live interrupt-derived synthetic message
    and the persisted ``hitl_log`` entries) so the frontend renders a card
    instead of plain markdown. ``title`` and ``summary`` are LLM-generated
    (Bedrock Nova Micro) and cached in thread metadata so the card persists
    after the user has approved/rejected.
    """

    type: str
    title: str
    summary: str
    decisions: list[str] = []


class MessageFeedback(BaseModel):
    """Feedback submitted by the user for a single AI message."""

    helpful: bool
    reasons: Optional[list[str]] = None
    comment: Optional[str] = None


class Message(BaseModel):
    """A single message in a thread's history."""

    id: str
    role: Literal["human", "ai"]
    content: str
    timestamp: str  # ISO 8601
    thinking_steps: Optional[list[ThinkingStep]] = None
    source_list: Optional[list[Source]] = None
    a2ui: Optional[list[A2uiComponent]] = None
    routed_skill: Optional[str] = None
    routed_skills: Optional[list[str]] = None
    hitl: Optional[HitlApproval] = None
    feedback: Optional[MessageFeedback] = None
    # Set on an AI message that is a resolved HITL control prompt (an approval
    # ask, an ask_user question, a clarifying question) rather than an assistant
    # answer. The agent persists these into `messages` so the model remembers
    # them on later turns; clients use this to skip answer-only affordances such
    # as feedback and copy controls. One of "tool_approval" | "ask_user" |
    # "clarification" | "a2a_input".
    hitl_kind: Optional[str] = None


class MessageHistory(BaseModel):
    messages: list[Message]


class CreateThreadRequest(BaseModel):
    """Optional title or raw prompt when creating a new thread.

    Precedence: ``title`` > ``prompt`` > default "New conversation".
    When only ``prompt`` is supplied the API generates a concise title
    via Bedrock Nova Micro, with an extractive fallback when
    the model is unavailable.
    """

    title: Optional[str] = None
    prompt: Optional[str] = None
    # Persisted onto the thread's metadata so a client can show which agents
    # were selected even after reloading — see ChatRequest/StreamRunRequest's
    # pinned_skill_ids for the per-run counterpart used to route each turn.
    pinned_skill_ids: PinnedSkillIds | None = None
    pinned_category_ids: PinnedCategoryIds | None = None


class StreamRunRequest(BaseModel):
    """Body posted to /threads/{id}/runs/stream."""

    message: str
    pinned_skill_ids: PinnedSkillIds | None = None
    pinned_category_ids: PinnedCategoryIds | None = None


class FeedbackRequest(BaseModel):
    """Body posted to /threads/{id}/feedback."""

    message_id: str
    helpful: bool
    question: str
    answer: str
    reasons: Optional[list[str]] = None
    text: Optional[str] = None


class RunIdLookupResponse(BaseModel):
    """Response for GET /threads/{id}/messages/{id}/run-id.

    ``run_id`` is None when the message/thread doesn't resolve or carries no
    run id — a normal, expected outcome (see lookup_feedback_context's
    fail-soft behavior), not an error condition for this endpoint.
    """

    run_id: Optional[str] = None


class HitlInterrupt(BaseModel):
    """User-facing interrupt prompt for a paused thread.

    ``title`` and ``summary`` are populated for ``tool_approval`` interrupts so
    the client can render a structured approval card. They are generated by
    Bedrock Nova Micro from the agent's action summary plus the latest user
    message and remain ``None`` for other interrupt types (e.g. ``ask_user``).

    The structured ``form`` variant of this interrupt lives on the ``/api/v2``
    endpoint (see ``app.api.v2``); v1 is intentionally kept form-free.
    """

    type: str
    prompt: str
    decisions: list[str] = []
    tool_name: Optional[str] = None
    title: Optional[str] = None
    summary: Optional[str] = None
