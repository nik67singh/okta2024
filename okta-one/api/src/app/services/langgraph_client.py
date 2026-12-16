"""Async HTTP client for the hosted LangGraph Platform deployment.

Thin httpx wrapper — we talk to LGP's REST API directly rather than using
langgraph-sdk because:
  - The SDK's auth model is a static api_key at client init time. Our Okta
    access tokens rotate every hour, so per-request Bearer headers are a
    more natural fit.
  - The endpoint surface we need (6 calls) is small and well-defined.
  - Streaming pass-through is simpler when we own the httpx stream.

URL shape (assembled per request):

    {settings.langgraph_api_url}/lgp/{settings.langgraph_deployment_id}/...

Every outbound call carries:
  - ``Authorization: Bearer <okta_access_token>``
  - ``Content-Type: application/json`` (``Accept: text/event-stream`` on stream)

The Okta access_token is passed in by the caller; this module does not know
about OktaTokenStore or token refresh. Callers are responsible for calling
``OktaTokenStore.ensure_fresh()`` before each request.
"""

from __future__ import annotations

import asyncio
import json
import uuid
from datetime import datetime, timezone
from typing import TYPE_CHECKING, Any, AsyncGenerator, Mapping, Optional

import httpx
from observability import bind_context, get_context_value, get_logger
from observability.client_context import normalize_client, normalize_traffic

from app.api.v1.schemas import A2uiComponent, Source

if TYPE_CHECKING:
    from app.core.config import Settings

logger = get_logger(__name__)

# Default timeouts chosen to match typical LGP latency ranges. Stream
# requests deliberately have a long read timeout since the server holds the
# connection open for the duration of the run.
_DEFAULT_TIMEOUT = httpx.Timeout(connect=10.0, read=30.0, write=10.0, pool=10.0)
_STREAM_TIMEOUT = httpx.Timeout(connect=10.0, read=300.0, write=10.0, pool=10.0)

# An SSE comment line (starts with ':'). Per the SSE spec, clients ignore comment
# lines, so this keeps a long, quiet stream's socket warm without injecting a
# spurious message event the frontend parser would have to handle. We send it
# during idle gaps so the ALB in front of the API doesn't hit its idle timeout
# (default 60s) and tear the connection down while the agent is still working.
SSE_HEARTBEAT = b": keepalive\n\n"

# Emit a heartbeat after this many seconds of upstream silence. Must stay
# comfortably below the ALB idle timeout.
HEARTBEAT_INTERVAL = 15.0


def run_id_from_headers(headers: Mapping[str, str]) -> str:
    """Pull the run id LGP reports for a freshly created run, or "" if absent.

    Every run-creating LGP endpoint (``/runs/stream``, ``/runs/wait``) answers
    with the run's own location, so the id is available the moment the run
    exists — no SSE parsing needed:

        Content-Location: /threads/{thread_id}/runs/{run_id}
        Location:         /threads/{thread_id}/runs/{run_id}/stream   (or /join)

    ``Content-Location`` is the run resource itself, so it is preferred;
    ``Location`` is the fallback and carries a trailing verb segment.
    """
    for header, strip_suffix in (("content-location", False), ("location", True)):
        value = headers.get(header) or ""
        if "/runs/" not in value:
            continue
        tail = value.rsplit("/runs/", 1)[1].strip("/")
        if strip_suffix:
            tail = tail.split("/", 1)[0]
        if tail:
            return tail
    return ""


def log_thread_created(
    *,
    thread: Any,
    metadata: Optional[Mapping[str, Any]] = None,
) -> str:
    """Emit the ``thread_created`` business event for a thread LGP just created.

    A thread is one conversation and is created once; each turn within it is a
    separate run (see ``log_run_created``). ``metadata`` is the block the caller
    sent to LGP — ``channel`` and ``user_sub`` are lifted from it so thread
    counts can be sliced the same way ``user_authenticated`` is, and ``client``
    records where the conversation started (later runs are tagged with the
    client that sent them, so this is the only log line that keeps it). ``title`` is
    deliberately left out: it can be the user's first prompt.

    Silent no-op when the id is missing, for the same reason as
    ``log_run_created`` — telemetry must not break thread creation.
    """
    thread_id = str(thread.get("thread_id", "") or "") if isinstance(thread, dict) else ""
    if not thread_id:
        logger.debug("thread_created not logged — no thread id in LGP response")
        return ""
    meta = metadata or {}
    logger.info(
        "thread_created",
        event_id=str(uuid.uuid4()),
        event_type="thread_created",
        event_timestamp=datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        tags="business",
        payload={
            "thread_id": thread_id,
            "channel": str(meta.get("channel", "") or ""),
            "client": normalize_client(meta.get("client")),
            "user_sub": str(meta.get("user_sub", "") or ""),
        },
    )
    return thread_id


def log_run_created(*, headers: Mapping[str, str], thread_id: str, run_kind: str) -> str:
    """Emit the ``run_created`` business event for a run LGP just created.

    ``run_kind`` distinguishes how the run was started — ``fresh`` (new user
    message), ``resume`` (HITL reply), ``eval``, or ``chat`` — since one thread
    accumulates many runs and a single user turn that pauses for HITL spans
    more than one. Returns the run id so callers can reuse it.

    Silent no-op when the id is missing: this is telemetry on the hot path of
    every turn, and an unexpected header shape must never fail a run.

    Also binds ``run_id`` into structlog's contextvars, the same mechanism
    routers use for ``thread_id`` (``bind_context(thread_id=...)``) — every
    subsequent log emitted in this request/task picks it up automatically
    from here on, with no explicit ``run_id=`` kwarg needed at each call site.
    """
    run_id = run_id_from_headers(headers)
    if not run_id:
        logger.debug("run_created not logged — no run id in LGP headers", thread_id=thread_id[:8])
        return ""
    bind_context(run_id=run_id)
    logger.info(
        "run_created",
        event_id=str(uuid.uuid4()),
        event_type="run_created",
        event_timestamp=datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        tags="business",
        payload={
            "run_id": run_id,
            "thread_id": thread_id,
            "run_kind": run_kind,
        },
    )
    return run_id


async def with_heartbeat(
    source: AsyncGenerator[bytes, None],
    *,
    interval: float = HEARTBEAT_INTERVAL,
    heartbeat: bytes = SSE_HEARTBEAT,
) -> AsyncGenerator[bytes, None]:
    """Forward an SSE byte stream, emitting ``heartbeat`` during quiet gaps.

    Races each upstream chunk against ``interval``. When the timer wins (no
    data for ``interval`` seconds) a single heartbeat is yielded and we keep
    waiting on the *same* pending chunk — so no upstream byte is ever dropped
    or duplicated. Exceptions raised by ``source`` (e.g. ``LangGraphApiError``)
    propagate unchanged so callers keep their existing error handling.

    Cleanup is best-effort: the in-flight read is cancelled and the source
    generator is closed in ``finally`` so the upstream httpx client is released
    even if the consumer stops iterating early.
    """
    aiter = source.__aiter__()

    async def _read_next() -> bytes:
        # Wrap __anext__ in a coroutine so create_task type-checks: __anext__ is
        # typed Awaitable[bytes], but create_task wants a Coroutine. StopAsync-
        # Iteration propagates unchanged (it is not StopIteration, so PEP 479
        # does not rewrite it) and surfaces via the task's result() below.
        return await aiter.__anext__()

    pending: asyncio.Task[bytes] = asyncio.create_task(_read_next())
    try:
        while True:
            done, _ = await asyncio.wait({pending}, timeout=interval)
            if not done:
                # Idle window elapsed with no upstream data → keep socket warm.
                yield heartbeat
                continue
            try:
                chunk = pending.result()
            except StopAsyncIteration:
                break
            yield chunk
            pending = asyncio.create_task(_read_next())
    finally:
        # Runs on normal completion, on an upstream error, and on GeneratorExit
        # when the consumer stops early (e.g. the browser disconnects mid-run),
        # so the in-flight read is cancelled and the upstream client released.
        if not pending.done():
            pending.cancel()
            try:
                await pending
            except BaseException:
                # Cancellation (or a late upstream error) during teardown is
                # expected and not actionable here.
                pass
        try:
            await source.aclose()
        except Exception:
            logger.debug("with_heartbeat: error closing upstream stream", exc_info=True)


class LangGraphApiError(Exception):
    """Raised when LangGraph Platform returns a non-2xx response.

    Carries the upstream status code + best-effort detail so the calling
    FastAPI handler can translate to an HTTP response.
    """

    def __init__(self, status: int, detail: str) -> None:
        super().__init__(f"LangGraph API error {status}: {detail}")
        self.status = status
        self.detail = detail


def _run_metadata() -> dict[str, str]:
    """Per-run metadata sent with every run-creating request.

    ``client`` / ``traffic_type`` are the current request's tags
    (``RequestContextMiddleware`` derives them from the headers, and forces
    ``eval_runs`` on ``/runs/eval``; Slack binds them per envelope). The
    thread's stored tags only record what the thread was created as, so the
    agent needs these to tag a run correctly when the two differ, e.g. an
    ``/eval`` call on a thread created as organic, or a web follow-up on a
    thread started in Slack. Advisory, never used for authorization. They ride
    in ``metadata`` rather than ``config.configurable`` because LGP rejects a
    request carrying both ``context`` and ``config.configurable``.
    """
    return {
        "client": normalize_client(get_context_value("client")),
        "traffic_type": normalize_traffic(get_context_value("traffic_type")),
    }


class LangGraphClient:
    """Async client for the LangGraph Platform deployment.

    One instance per FastAPI app (attached to ``app.state.langgraph``).
    Thread-safe under asyncio: each method opens its own httpx client.
    """

    def __init__(self, settings: "Settings") -> None:
        self._settings = settings
        self._warned_root_fallback = False

    # ── URL + header helpers ──────────────────────────────────────────────

    @property
    def _api_url(self) -> str:
        return self._settings.langgraph_api_url.rstrip("/")

    @property
    def _deployment_id(self) -> str:
        return self._settings.langgraph_deployment_id.strip("/")

    @property
    def _assistant_id(self) -> str:
        return self._settings.langgraph_graph_id

    def _url(self, path: str) -> str:
        """Build a full URL for a deployment-relative path like '/threads'.

        Two deployment models are supported:
        - Self-hosted (no deployment ID): LangGraph is accessed directly at the
          root. Works for local ``langgraph dev`` and self-hosted k8s pods alike.
        - LangSmith-hosted (deployment ID set): requests are routed through the
          LangSmith proxy under ``/lgp/{deployment_id}``.
        """
        if not self._deployment_id:
            if not self._warned_root_fallback:
                logger.warning(
                    "langgraph_client.deployment_id_unset_using_root",
                    api_url=self._api_url,
                )
                self._warned_root_fallback = True
            return f"{self._api_url}{path}"
        return f"{self._api_url}/lgp/{self._deployment_id}{path}"

    def _auth_headers(self, access_token: str, *, accept_sse: bool = False) -> dict[str, str]:
        headers = {
            "Authorization": f"Bearer {access_token}",
            "Content-Type": "application/json",
        }
        if accept_sse:
            headers["Accept"] = "text/event-stream"
        if self._settings.langgraph_api_key:
            headers["X-Api-Key"] = self._settings.langgraph_api_key
        return headers

    @staticmethod
    def _raise_for_status(resp: httpx.Response) -> None:
        """Uniform error translation for non-2xx responses."""
        if 200 <= resp.status_code < 300:
            return
        detail = resp.text[:500] or resp.reason_phrase or "unknown error"
        # Try to surface a JSON 'detail' / 'error' / 'message' if present
        try:
            body = resp.json()
            for key in ("detail", "error", "message"):
                value = body.get(key)
                if isinstance(value, str):
                    detail = value
                    break
        except Exception:
            # Response wasn't JSON; keep the raw text snippet.
            pass
        raise LangGraphApiError(resp.status_code, detail)

    # ── Threads ───────────────────────────────────────────────────────────

    async def create_thread(
        self,
        access_token: str,
        *,
        metadata: Optional[dict[str, Any]] = None,
    ) -> dict[str, Any]:
        """POST /threads — create a new thread.

        ``client`` / ``traffic_type`` are stamped into the thread metadata from
        the request's log context (set by ``RequestContextMiddleware``), so the
        agent can tag its own logs. Caller-supplied values take precedence over
        the context but are normalized against the registry, so a stored thread
        never carries a value outside it. Both are advisory tags, never used
        for authorization.
        """
        metadata = dict(metadata) if metadata else {}
        metadata["client"] = normalize_client(
            metadata["client"] if "client" in metadata else get_context_value("client")
        )
        metadata["traffic_type"] = normalize_traffic(
            metadata["traffic_type"]
            if "traffic_type" in metadata
            else get_context_value("traffic_type")
        )
        body: dict[str, Any] = {"metadata": metadata}
        try:
            async with httpx.AsyncClient(timeout=_DEFAULT_TIMEOUT) as client:
                resp = await client.post(
                    self._url("/threads"),
                    json=body,
                    headers=self._auth_headers(access_token),
                )
        except httpx.RequestError as exc:
            raise LangGraphApiError(502, f"Network error contacting LangGraph: {exc}") from exc
        self._raise_for_status(resp)
        thread = resp.json()
        # Every thread the product creates is born here — the routers' three
        # create paths (new conversation, /chat with no thread_id, /eval with no
        # thread_id) all call this method, and nothing talks to LGP's stateless
        # endpoints, which are the only other way a thread comes into existence.
        log_thread_created(thread=thread, metadata=metadata)
        return thread

    async def get_thread(self, thread_id: str, access_token: str) -> dict[str, Any]:
        """GET /threads/{id} — fetch a thread's metadata."""
        try:
            async with httpx.AsyncClient(timeout=_DEFAULT_TIMEOUT) as client:
                resp = await client.get(
                    self._url(f"/threads/{thread_id}"),
                    headers=self._auth_headers(access_token),
                )
        except httpx.RequestError as exc:
            raise LangGraphApiError(502, f"Network error contacting LangGraph: {exc}") from exc
        self._raise_for_status(resp)
        return resp.json()

    async def get_thread_state(
        self,
        thread_id: str,
        access_token: str,
    ) -> dict[str, Any]:
        """GET /threads/{id}/state — fetch the latest checkpointed state.

        The state's ``values.messages`` array is what we map to our
        ``MessageHistory`` schema for the history endpoint.
        """
        try:
            async with httpx.AsyncClient(timeout=_DEFAULT_TIMEOUT) as client:
                resp = await client.get(
                    self._url(f"/threads/{thread_id}/state"),
                    headers=self._auth_headers(access_token),
                )
        except httpx.RequestError as exc:
            raise LangGraphApiError(502, f"Network error contacting LangGraph: {exc}") from exc
        self._raise_for_status(resp)
        return resp.json()

    async def search_threads(
        self,
        access_token: str,
        *,
        metadata: Optional[dict[str, Any]] = None,
        limit: int = 10,
        offset: int = 0,
        sort_by: Optional[str] = None,
        sort_order: Optional[str] = None,
        select: Optional[list[str]] = None,
    ) -> list[dict[str, Any]]:
        """POST /threads/search — list threads, optionally filtered by metadata.

        LangGraph Platform's list endpoint is POST with a JSON body rather
        than GET with query params. Metadata filter semantics are "all keys
        must match" on the server side.
        """
        body: dict[str, Any] = {"limit": limit, "offset": offset}
        if metadata:
            body["metadata"] = metadata
        if sort_by:
            body["sort_by"] = sort_by
        if sort_order:
            body["sort_order"] = sort_order
        if select:
            body["select"] = select
        try:
            async with httpx.AsyncClient(timeout=_DEFAULT_TIMEOUT) as client:
                resp = await client.post(
                    self._url("/threads/search"),
                    json=body,
                    headers=self._auth_headers(access_token),
                )
        except httpx.RequestError as exc:
            raise LangGraphApiError(502, f"Network error contacting LangGraph: {exc}") from exc
        self._raise_for_status(resp)
        result = resp.json()
        # Platform may return either a bare list or an object wrapping the
        # list — tolerate both to simplify the caller.
        if isinstance(result, dict):
            return result.get("threads", []) or result.get("results", []) or []
        return result if isinstance(result, list) else []

    async def patch_thread(
        self,
        thread_id: str,
        access_token: str,
        *,
        metadata: dict[str, Any],
    ) -> dict[str, Any]:
        """PATCH /threads/{id} — update thread metadata."""
        try:
            async with httpx.AsyncClient(timeout=_DEFAULT_TIMEOUT) as client:
                resp = await client.patch(
                    self._url(f"/threads/{thread_id}"),
                    json={"metadata": metadata},
                    headers=self._auth_headers(access_token),
                )
        except httpx.RequestError as exc:
            raise LangGraphApiError(502, f"Network error contacting LangGraph: {exc}") from exc
        self._raise_for_status(resp)
        return resp.json()

    async def delete_thread(
        self,
        thread_id: str,
        access_token: str,
    ) -> None:
        """DELETE /threads/{id}."""
        try:
            async with httpx.AsyncClient(timeout=_DEFAULT_TIMEOUT) as client:
                resp = await client.delete(
                    self._url(f"/threads/{thread_id}"),
                    headers=self._auth_headers(access_token),
                )
        except httpx.RequestError as exc:
            raise LangGraphApiError(502, f"Network error contacting LangGraph: {exc}") from exc
        self._raise_for_status(resp)

    # ── Runs (wait + stream) ──────────────────────────────────────────────

    async def create_background_run(
        self,
        thread_id: str,
        *,
        context: dict[str, Any],
        access_token: str,
        user_message: str | None = None,
        resume_value: dict[str, Any] | None = None,
        run_kind: str,
    ) -> dict[str, Any]:
        """POST /threads/{id}/runs — start a run and return it without waiting.

        The run executes on the queue workers and is not tied to this HTTP
        request, so it finishes even when the caller goes away. ``reject``
        makes a second run on a busy thread fail with 409 instead of queueing.

        Exactly one of ``user_message`` / ``resume_value`` must be provided.
        A fresh turn clears pins left in the thread checkpoint by an earlier turn.
        """
        if (user_message is None) == (resume_value is None):
            raise ValueError("Exactly one of user_message or resume_value must be provided")

        body: dict[str, Any] = {
            "assistant_id": self._assistant_id,
            "context": context,
            "metadata": _run_metadata(),
            "multitask_strategy": "reject",
        }
        if user_message is not None:
            body["input"] = {
                "messages": [{"role": "user", "content": user_message}],
                "_pinned_skill_ids": [],
                "_pinned_category_ids": [],
            }
        else:
            body["command"] = {"resume": resume_value}

        try:
            async with httpx.AsyncClient(timeout=_DEFAULT_TIMEOUT) as client:
                resp = await client.post(
                    self._url(f"/threads/{thread_id}/runs"),
                    json=body,
                    headers=self._auth_headers(access_token),
                )
        except httpx.RequestError as exc:
            raise LangGraphApiError(502, f"Failed to start LangGraph run: {exc}") from exc
        self._raise_for_status(resp)
        run: dict[str, Any] = resp.json()
        log_run_created(headers=resp.headers, thread_id=thread_id, run_kind=run_kind)
        return run

    async def get_run(self, thread_id: str, run_id: str, access_token: str) -> dict[str, Any]:
        """GET /threads/{id}/runs/{run_id} — the run's current status."""
        try:
            async with httpx.AsyncClient(timeout=_DEFAULT_TIMEOUT) as client:
                resp = await client.get(
                    self._url(f"/threads/{thread_id}/runs/{run_id}"),
                    headers=self._auth_headers(access_token),
                )
        except httpx.RequestError as exc:
            raise LangGraphApiError(502, f"Network error contacting LangGraph: {exc}") from exc
        self._raise_for_status(resp)
        run: dict[str, Any] = resp.json()
        return run

    async def list_runs(
        self, thread_id: str, access_token: str, *, limit: int = 10
    ) -> list[dict[str, Any]]:
        """GET /threads/{id}/runs — the thread's runs, newest first."""
        try:
            async with httpx.AsyncClient(timeout=_DEFAULT_TIMEOUT) as client:
                resp = await client.get(
                    self._url(f"/threads/{thread_id}/runs"),
                    params={"limit": limit},
                    headers=self._auth_headers(access_token),
                )
        except httpx.RequestError as exc:
            raise LangGraphApiError(502, f"Network error contacting LangGraph: {exc}") from exc
        self._raise_for_status(resp)
        runs = resp.json()
        return runs if isinstance(runs, list) else []

    async def wait_run(
        self,
        thread_id: str,
        *,
        user_message: str,
        context: dict[str, Any],
        access_token: str,
        pinned_skill_ids: list[str] | None = None,
        pinned_category_ids: list[str] | None = None,
    ) -> dict[str, Any]:
        """POST /threads/{id}/runs/wait — return the completed run payload.

        The token forwarded to agent MCP tools is injected server-side by the
        agent's @auth.on.runs.create hook (reads the Authorization header into
        config.configurable.__access_token). We deliberately do NOT also set
        config.configurable here — LGP 0.6+ rejects requests that carry both
        ``context`` and ``config.configurable`` ("Cannot specify both").

        Skill and category pins apply to this fresh turn. Empty lists clear
        pins left in the thread checkpoint by an earlier turn.
        """
        input_state: dict[str, Any] = {
            "messages": [{"role": "user", "content": user_message}],
        }
        input_state["_pinned_skill_ids"] = pinned_skill_ids or []
        input_state["_pinned_category_ids"] = pinned_category_ids or []

        body: dict[str, Any] = {
            "assistant_id": self._assistant_id,
            "input": input_state,
            "context": context,
            "metadata": _run_metadata(),
            "on_disconnect": "cancel",
        }
        try:
            async with httpx.AsyncClient(timeout=_STREAM_TIMEOUT) as client:
                resp = await client.post(
                    self._url(f"/threads/{thread_id}/runs/wait"),
                    json=body,
                    headers=self._auth_headers(access_token),
                )
        except httpx.RequestError as exc:
            raise LangGraphApiError(502, f"Failed to wait for LangGraph run: {exc}") from exc
        self._raise_for_status(resp)
        log_run_created(headers=resp.headers, thread_id=thread_id, run_kind="chat")
        return resp.json()

    async def _post_run_stream(
        self,
        thread_id: str,
        body: dict[str, Any],
        access_token: str,
        *,
        log_event: str,
        run_kind: str,
    ) -> AsyncGenerator[bytes, None]:
        """Shared SSE-streaming POST to /threads/{id}/runs/stream.

        Both fresh runs (``stream_run``) and resumes (``resume_run``) hit
        the same endpoint with different bodies — ``input`` vs ``command``.
        ``run_kind`` only labels the ``run_created`` business event.
        """
        url = self._url(f"/threads/{thread_id}/runs/stream")

        client = httpx.AsyncClient(timeout=_STREAM_TIMEOUT)
        try:
            try:
                async with client.stream(
                    "POST",
                    url,
                    json=body,
                    headers=self._auth_headers(access_token, accept_sse=True),
                ) as resp:
                    if resp.status_code >= 400:
                        err_text = (await resp.aread()).decode("utf-8", errors="replace")
                        raise LangGraphApiError(resp.status_code, err_text[:500])
                    # Headers are available as soon as the stream opens, which is
                    # after LGP created the run — so this fires once per run, at
                    # creation, before any graph node executes. log_run_created
                    # binds run_id into context, so the log right after (and
                    # everything downstream in this task, e.g. the router's
                    # time_to_first_token / stream-error logs) picks it up for
                    # free — same mechanism routers use for thread_id.
                    log_run_created(
                        headers=resp.headers,
                        thread_id=thread_id,
                        run_kind=run_kind,
                    )
                    logger.info(
                        log_event,
                        thread_id=thread_id[:8],
                        status=resp.status_code,
                    )
                    async for chunk in resp.aiter_raw():
                        if chunk:
                            yield chunk
            except httpx.RequestError as exc:
                raise LangGraphApiError(502, f"Failed to stream from LangGraph API: {exc}") from exc
        finally:
            await client.aclose()

    async def stream_run(
        self,
        thread_id: str,
        *,
        user_message: str,
        context: dict[str, Any],
        access_token: str,
        pinned_skill_ids: list[str] | None = None,
        pinned_category_ids: list[str] | None = None,
    ) -> AsyncGenerator[bytes, None]:
        """POST /threads/{id}/runs/stream — yield raw SSE bytes for a fresh turn.

        Starts a new graph run with the user's message as ``input``. The
        caller is expected to forward these bytes directly to the browser
        via ``StreamingResponse``. No parsing happens here; LGP's SSE framing
        is the same shape the frontend parser already handles.

        See ``wait_run`` for why we do not send ``config.configurable`` even
        though the agent reads the access token from there at runtime.

        Args:
            thread_id: LGP thread id, from a prior create_thread call.
            user_message: The user's message content.
            context: Dict with ``user_id``, ``ref_id``, ``user_meta``.
            access_token: Fresh Okta access token for the Authorization header.
        """
        input_state: dict[str, Any] = {
            "messages": [{"role": "user", "content": user_message}],
            # Always sent, [] when unpinned: the agent's _keep_latest reducer
            # keeps an omitted field, so a pin set for one turn (e.g. an A2UI
            # component submission pinned to its skill) would otherwise restrict
            # routing for every later turn on the thread.
            "_pinned_skill_ids": pinned_skill_ids or [],
            "_pinned_category_ids": pinned_category_ids or [],
        }

        body: dict[str, Any] = {
            "assistant_id": self._assistant_id,
            "input": input_state,
            "context": context,
            "metadata": _run_metadata(),
            # values  — full state snapshot at each node checkpoint (existing)
            # custom  — realtime push_ui_message events so adaptive-thinking
            #           sentences reach the browser as the reasoner produces
            #           them, instead of being batched into the reasoner's
            #           checkpoint frame at node exit.
            "stream_mode": ["values", "custom"],
        }
        async for chunk in self._post_run_stream(
            thread_id,
            body,
            access_token,
            log_event="LangGraph stream opened",
            run_kind="fresh",
        ):
            yield chunk

    async def stream_thinking_steps(
        self,
        thread_id: str,
        *,
        user_message: str,
        context: dict[str, Any],
        access_token: str,
    ) -> AsyncGenerator[str, None]:
        """Run a turn and yield each new thinking step as it is produced.

        The server-side equivalent of what the browser does in
        ``frontend/src/lib/agentStream.ts``: drives ``stream_run`` and surfaces the
        agent's progress for channels that cannot parse SSE themselves (Slack).

        Does NOT yield the final answer. ``postprocess`` personalizes it after the
        stream emits ``final_answer``, so the canonical answer must be read from
        ``get_thread_state`` once this generator completes — the same reason the
        web UI re-fetches the thread.

        Raises:
            LangGraphApiError: the stream carried an ``event: error`` frame, or the
                upstream request failed.
        """
        # push_thinking_step re-sends the FULL accumulated list on every push, and
        # postprocess later reorders it when consolidating parallel branches. So
        # de-dupe is by (node, text) fingerprint across the whole run — a positional
        # watermark would drop steps that consolidation moved earlier in the list.
        seen: set[tuple[str, str]] = set()
        buf = b""

        async for chunk in self.stream_run(
            thread_id,
            user_message=user_message,
            context=context,
            access_token=access_token,
        ):
            buf += chunk
            while True:
                frame, buf, found = _split_sse_frame(buf)
                if not found:
                    break
                event_type, data_str = _parse_sse_frame(frame)
                if not data_str:
                    continue
                if event_type == "error":
                    raise LangGraphApiError(502, f"Agent stream error: {data_str[:500]}")
                try:
                    payload = json.loads(data_str)
                except json.JSONDecodeError:
                    continue
                for step in _new_thinking_steps(event_type, payload, seen=seen):
                    yield step

    async def wait_run_streamed(
        self,
        thread_id: str,
        *,
        user_message: Optional[str] = None,
        resume_value: Optional[dict[str, Any]] = None,
        context: dict[str, Any],
        access_token: str,
        pinned_skill_ids: list[str] | None = None,
        pinned_category_ids: list[str] | None = None,
    ) -> tuple[dict[str, Any], dict[str, Any]]:
        """Drive ``/runs/stream`` server-side but expose a wait-style result.

        Used by ``/eval`` to recover the Kendra retrieval payload that
        ``postprocess`` clears off the terminal checkpoint (``skill_messages =
        []``). Subscribing to ``stream_mode=values`` makes LGP emit a full
        state snapshot after every node, so the SystemMessage produced by
        ``retrieval_executor`` — which carries ``## PRE-FETCHED CONTEXT`` plus
        ``response_metadata.source_docs`` — is observable in flight even though
        ``postprocess`` wipes it from the final state.

        Returns ``(final_state_values, kendra_context)``:
          * ``final_state_values`` — the latest values snapshot (post-
            postprocess), matching the shape ``wait_run`` would have returned.
          * ``kendra_context`` — the most recent non-empty
            ``{context_text, source_docs}`` we observed; both fields default
            to empty when retrieval did not run.

        Exactly one of ``user_message`` / ``resume_value`` must be provided —
        ``user_message`` starts a fresh turn (``input``), ``resume_value``
        feeds the agent's ``interrupt()`` on a paused thread (``command``).
        """
        if (user_message is None) == (resume_value is None):
            raise ValueError("Exactly one of user_message or resume_value must be provided")

        body: dict[str, Any] = {
            "assistant_id": self._assistant_id,
            # `values` mode emits a full state snapshot after each node. We
            # only need the terminal one to read kendra_context (a dedicated
            # AgentState field) and any other final state fields the caller
            # expects (final_answer, messages, etc.).
            "stream_mode": ["values"],
            "context": context,
            "metadata": _run_metadata(),
        }
        if user_message is not None:
            input_state: dict[str, Any] = {
                "messages": [{"role": "user", "content": user_message}],
            }
            input_state["_pinned_skill_ids"] = pinned_skill_ids or []
            input_state["_pinned_category_ids"] = pinned_category_ids or []
            body["input"] = input_state
        else:
            body["command"] = {"resume": resume_value}

        final_values: dict[str, Any] = {}
        buf = b""

        async for chunk in self._post_run_stream(
            thread_id,
            body,
            access_token,
            log_event="eval stream opened",
            run_kind="eval",
        ):
            buf += chunk
            while True:
                frame, buf, found = _split_sse_frame(buf)
                if not found:
                    break
                event_type, data_str = _parse_sse_frame(frame)
                # A node failure (e.g. an invalid pin scope) must fail the eval
                # turn rather than return the last pre-error snapshot as success.
                if event_type == "error":
                    raise LangGraphApiError(502, f"Agent stream error: {(data_str or '')[:500]}")
                if event_type != "values" or not data_str:
                    continue
                try:
                    payload = json.loads(data_str)
                except json.JSONDecodeError:
                    continue
                if isinstance(payload, dict):
                    # Keep last values snapshot — that's the terminal state.
                    final_values = payload

        # Fall back: if the stream gave us nothing (e.g. stream_mode not
        # honored), fetch the terminal checkpoint directly.
        if not final_values:
            try:
                state = await self.get_thread_state(thread_id, access_token)
                if isinstance(state, dict):
                    values_field = state.get("values")
                    if isinstance(values_field, dict):
                        final_values = values_field
            except LangGraphApiError as exc:
                # run_id is already bound into context by log_run_created
                # (called inside _post_run_stream above, same task) — no
                # explicit kwarg needed here.
                logger.warning(
                    "eval final-state fallback failed",
                    thread_id=thread_id[:8],
                    status=exc.status,
                    detail=exc.detail[:200],
                )

        # Kendra context is now a dedicated AgentState field populated by
        # retrieval_executor — survives postprocess, no skill_messages parsing
        # needed. Normalize the shape so callers always get the two fields.
        raw_kc = final_values.get("kendra_context") if isinstance(final_values, dict) else None
        if isinstance(raw_kc, dict):
            ctx = raw_kc.get("context_text")
            docs = raw_kc.get("source_docs")
            kendra_context = {
                "context_text": ctx if isinstance(ctx, str) else "",
                "source_docs": docs if isinstance(docs, list) else [],
            }
        else:
            kendra_context = {"context_text": "", "source_docs": []}

        return final_values, kendra_context

    async def resume_run(
        self,
        thread_id: str,
        *,
        resume_value: dict[str, Any],
        context: dict[str, Any],
        access_token: str,
    ) -> AsyncGenerator[bytes, None]:
        """POST /threads/{id}/runs/stream — resume a paused (interrupted) run.

        Sends ``command: {resume: <resume_value>}`` instead of ``input``.
        ``resume_value`` is the dict that the agent's ``interrupt()`` call
        will return — the agreed contract is ``{"message": "<raw user text>"}``;
        the agent classifies the text into approve/reject/feedback internally.

        ``input`` and ``command`` are mutually exclusive on the LGP REST API
        — sending both would be rejected. See ``wait_run`` for why we also
        omit ``config.configurable``.

        Args:
            thread_id: LGP thread id of the *paused* run. Must match the
                thread that emitted the interrupt; a different thread starts
                a fresh run and loses the paused state.
            resume_value: Value passed back to ``interrupt()`` in the agent.
            context: Dict with ``user_id``, ``ref_id``, ``user_meta``.
            access_token: Fresh Okta access token for the Authorization header.
                The token MUST be fresh — the original turn's token may have
                expired while the human was deciding.
        """
        body: dict[str, Any] = {
            "assistant_id": self._assistant_id,
            "command": {"resume": resume_value},
            "context": context,
            "metadata": _run_metadata(),
            # Match stream_run — subscribe to custom events for realtime UI.
            "stream_mode": ["values", "custom"],
        }
        async for chunk in self._post_run_stream(
            thread_id,
            body,
            access_token,
            log_event="LangGraph resume stream opened",
            run_kind="resume",
        ):
            yield chunk


def _split_sse_frame(buf: bytes) -> tuple[bytes, bytes, bool]:
    """Peel one complete SSE frame off ``buf``.

    Returns ``(frame, remainder, found)``. Frames are blank-line separated;
    both LF and CRLF are tolerated since the separator varies by proxy.
    """
    idx_lf = buf.find(b"\n\n")
    idx_crlf = buf.find(b"\r\n\r\n")
    if idx_lf == -1 and idx_crlf == -1:
        return b"", buf, False
    if idx_crlf != -1 and (idx_lf == -1 or idx_crlf < idx_lf):
        return buf[:idx_crlf], buf[idx_crlf + 4 :], True
    return buf[:idx_lf], buf[idx_lf + 2 :], True


def _new_thinking_steps(
    event_type: str,
    payload: Any,
    *,
    seen: set[tuple[str, str]],
) -> list[str]:
    """Return the thinking-step texts in ``payload`` not already emitted.

    Mutates ``seen`` — it carries de-dupe state across the whole run.

    A ``custom`` payload IS the UI message. The event name may be namespaced
    (``custom|skill_execution``) when subgraphs stream, hence the prefix match.
    """
    # `custom` only. `values` snapshots carry state.ui, which uses LangGraph's
    # ui_message_reducer and therefore ACCUMULATES ACROSS TURNS — reading it would
    # replay every earlier turn's steps at the start of each new one. The custom
    # channel already delivers each step as it is produced, so nothing is lost.
    if not event_type.startswith("custom"):
        return []
    frames = [payload]

    fresh: list[str] = []
    for frame in frames:
        if not isinstance(frame, dict) or frame.get("name") != "thinking":
            continue
        props = frame.get("props")
        steps = props.get("steps", []) if isinstance(props, dict) else []
        if not isinstance(steps, list):
            continue

        # Scan every step, not steps[watermark:]: postprocess reorders on
        # consolidation, so a genuinely new step can appear BEFORE the watermark
        # and slicing would silently drop it. The (node, text) fingerprint set is
        # what suppresses the re-sent ones.
        for step in steps:
            if not isinstance(step, dict):
                continue
            text = str(step.get("text") or "").strip()
            if not text:
                continue
            fingerprint = (str(step.get("node") or ""), text)
            if fingerprint in seen:
                continue
            seen.add(fingerprint)
            fresh.append(text)
    return fresh


def _parse_sse_frame(frame: bytes) -> tuple[str, str]:
    """Parse a single SSE frame into ``(event_type, data_string)``.

    Returns ``("", "")`` when the frame carries no usable event/data. Multi-
    line ``data:`` payloads are joined with ``\\n`` per the SSE spec.
    Comment lines (``:``, our heartbeat) are skipped.
    """
    event_type = ""
    data_lines: list[str] = []
    for raw_line in frame.split(b"\n"):
        line = raw_line.decode("utf-8", errors="replace").rstrip("\r")
        if not line or line.startswith(":"):
            continue
        if line.startswith("event:"):
            event_type = line[6:].strip()
        elif line.startswith("data:"):
            data_lines.append(line[5:].lstrip())
    return event_type, "\n".join(data_lines)


def extract_answer_turn(response: dict[str, Any]) -> tuple[str, dict[str, Any] | None]:
    """The assistant's answer and the AI message it came from.

    The agent's normal shape is a flat top-level ``message`` string. The
    LangChain ``messages`` list is handled as a fallback for payloads that carry
    the raw state instead.

    The message dict is returned alongside the text because citation sources hang
    off its ``response_metadata`` — reading them from a separately-located message
    could pair an answer with another turn's sources. ``None`` when the answer came
    from the flat ``message`` field, which carries no metadata.
    """
    direct = response.get("message")
    if isinstance(direct, str) and direct.strip():
        return direct.strip(), None

    messages = response.get("messages")
    if not isinstance(messages, list):
        values = response.get("values")
        messages = values.get("messages") if isinstance(values, dict) else None
    if not isinstance(messages, list):
        return "", None

    for message in reversed(messages):
        if not isinstance(message, dict):
            continue
        if (message.get("type") or message.get("role")) != "ai":
            continue
        content = message.get("content")
        if isinstance(content, str) and content.strip():
            return content.strip(), message
        # Multi-part content (tool calls, images) — take the text parts only.
        if isinstance(content, list):
            parts = [
                str(part.get("text", ""))
                for part in content
                if isinstance(part, dict) and part.get("type") == "text"
            ]
            joined = "\n".join(p for p in parts if p).strip()
            if joined:
                return joined, message
    return "", None


def extract_source_list(raw: Any) -> list[Source] | None:
    """Pull ``response_metadata.sources`` off an AI message dict.

    The agent's ``postprocess`` node persists citation sources here as a
    list of ``{uri, title}`` dicts. Returns ``None`` when none are present.

    Lives here rather than in the web router because both surfaces need it: the
    router maps it onto ``Message.source_list`` and the Slack runner renders it
    as a citation block. The router cannot own it — it already imports from
    ``slack_agent``, so importing back would close an import cycle.
    """
    if not isinstance(raw, dict):
        return None
    meta = raw.get("response_metadata") or {}
    if not isinstance(meta, dict):
        return None
    sources = meta.get("sources")
    if not isinstance(sources, list):
        return None
    result: list[Source] = []
    for entry in sources:
        if not isinstance(entry, dict):
            continue
        uri = entry.get("uri")
        title = entry.get("title", "")
        if not isinstance(uri, str) or not uri:
            continue
        result.append(Source(uri=uri, title=str(title)))
    return result or None


def extract_a2ui(raw: Any) -> list[A2uiComponent] | None:
    """Pull ``response_metadata.a2ui`` off an AI message dict.

    The agent's ``postprocess`` node persists A2UI components here (same
    channel as ``sources``) as ``{scope, component, parameters, skill_id}``
    dicts. Entries without a non-empty ``scope`` and ``component`` are dropped
    so the client never looks up an empty registry key. Returns ``None`` when
    none are present.
    """
    if not isinstance(raw, dict):
        return None
    meta = raw.get("response_metadata") or {}
    entries = meta.get("a2ui")
    if not isinstance(entries, list):
        return None
    result: list[A2uiComponent] = []
    for entry in entries:
        if not isinstance(entry, dict):
            continue
        scope = entry.get("scope")
        component = entry.get("component")
        if not isinstance(scope, str) or not scope or not isinstance(component, str) or not component:
            continue
        parameters = entry.get("parameters")
        skill_id = entry.get("skill_id")
        result.append(A2uiComponent(
            scope=scope,
            component=component,
            parameters=parameters if isinstance(parameters, dict) else {},
            skill_id=skill_id if isinstance(skill_id, str) and skill_id else None,
        ))
    return result or None


def extract_interrupts(state: dict[str, Any]) -> list[dict[str, Any]]:
    """Pull interrupt payloads from a LGP /threads/{id}/state response.

    LangGraph Platform exposes pending interrupts under
    ``state.tasks[i].interrupts[j].value`` — where ``value`` is the dict
    the agent passed to ``interrupt()``. Returns the flattened list of
    those values, ordered as the platform returned them.

    Returns an empty list when the run is not paused, or when the response
    shape is unexpected (defensive — avoids raising in the post-stream
    detection path).
    """
    if not isinstance(state, dict):
        return []
    tasks = state.get("tasks")
    if not isinstance(tasks, list):
        return []
    out: list[dict[str, Any]] = []
    for task in tasks:
        if not isinstance(task, dict):
            continue
        interrupts = task.get("interrupts")
        if not isinstance(interrupts, list):
            continue
        for itr in interrupts:
            if not isinstance(itr, dict):
                continue
            value = itr.get("value")
            if isinstance(value, dict):
                out.append(value)
    return out
