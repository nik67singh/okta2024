"""Socket Mode transport.

A persistent outbound WebSocket, so it lives as a lifespan-managed connection
rather than a FastAPI route. Chosen over the request-URL transport because the
cluster sits behind the corporate VPN and Slack cannot reach in.

⚠️ Slack allows **10 concurrent connections per app token** and each api replica
opens one, so `maxReplicas` must stay under that with headroom for Argo Rollouts
canary pods (old + canary run simultaneously). A pod that cannot get a connection
is blind to Slack while still serving web traffic, so `too_many_websockets` is
logged distinctly — see `_log_connect_failure`.

Data classification: Okta Restricted — holds the app-level token and carries
Slack event payloads.
"""

from __future__ import annotations

import asyncio
import contextlib
import os
import socket
from typing import TYPE_CHECKING, Any

from observability import bind_context, get_logger
from observability.client_context import CLIENT_SLACK, DEFAULT_TRAFFIC
from slack_sdk.socket_mode.response import SocketModeResponse
from slack_sdk.socket_mode.websockets import SocketModeClient

from app.services.hitl_render import ASK_USER_OPEN_MODAL_ACTION_ID
from app.services.slack_events import handle_event, handle_interactive
from app.services.slack_feedback_render import FEEDBACK_DOWN_OPEN_MODAL_ACTION_ID

if TYPE_CHECKING:
    import redis as _redis
    from slack_sdk.socket_mode.request import SocketModeRequest

    from app.services.slack_agent import SlackAgentRunner
    from app.services.slack_client import SlackClient
    from app.services.slack_feedback import SlackFeedbackHandler
    from app.services.slack_hitl import SlackHitlHandler
    from app.services.slack_home import SlackHomeHandler

logger = get_logger(__name__)

# Cap on agent runs in flight per pod. slack_sdk dispatches every envelope with
# `asyncio.ensure_future`, so without this a burst of DMs starts an unbounded
# number of concurrent runs on one pod. Over the limit, events queue rather than
# pile on — Slack has already been acked, so queueing costs nothing but latency.
_MAX_CONCURRENT_RUNS = 10

# Grace period for in-flight runs to finish on shutdown, kept under the typical
# Kubernetes terminationGracePeriodSeconds (30s) so we are not SIGKILLed mid-drain.
_DRAIN_TIMEOUT_SECONDS = 25

# Waits between attempts when the FIRST connect fails, the last one repeating.
# slack_sdk only reconnects a session it already established, so without this a
# pod refused at startup — e.g. by the 10-connection cap while a canary overlaps
# the old pods — would stay off Slack until restarted, long after a slot frees.
_CONNECT_RETRY_DELAYS_SECONDS = (5, 10, 30, 60)


def _pod_identity() -> dict[str, str]:
    """Identify this replica in logs — the pod name when in Kubernetes."""
    return {
        "pod": os.environ.get("HOSTNAME") or socket.gethostname(),
        "pod_ip": os.environ.get("POD_IP", ""),
    }


_OPEN_MODAL_ACTION_IDS = frozenset({ASK_USER_OPEN_MODAL_ACTION_ID, FEEDBACK_DOWN_OPEN_MODAL_ACTION_ID})


def _bind_slack_tags() -> None:
    """Tag this envelope's logs and agent runs as Slack traffic.

    Socket Mode bypasses ``RequestContextMiddleware``, so nothing reads the
    client/traffic headers here. Each ``asyncio.create_task`` runs in its own
    copy of the contextvars, so this binding is scoped to the envelope's task
    and does not leak to other envelopes or the caller.
    """
    bind_context(client=CLIENT_SLACK, traffic_type=DEFAULT_TRAFFIC)


def _is_open_modal_click(payload: dict[str, Any]) -> bool:
    """True for a block_actions click whose only job is to open a modal (the
    HITL "Fill out form" button, or the feedback thumbs-down button) — the
    interactivity payloads that must never queue behind the agent-run
    semaphore. ``views.open``'s ``trigger_id`` expires ~3s after Slack
    issues it; everything else routed through ``_process_interactive``
    (``handle_decision``, feedback thumbs-up, modal
    ``view_submission``/``view_closed``) either genuinely starts/continues
    an agent run or has no such timing constraint, so it belongs under the cap.
    """
    if payload.get("type") != "block_actions":
        return False
    actions = payload.get("actions") or []
    if not actions or not isinstance(actions[0], dict):
        return False
    return str(actions[0].get("action_id", "")) in _OPEN_MODAL_ACTION_IDS


class SlackSocketRunner:
    """Owns the Socket Mode connection lifecycle."""

    def __init__(
        self,
        *,
        app_token: str,
        slack_client: SlackClient,
        redis_client: _redis.Redis,
        agent_runner: SlackAgentRunner | None = None,
        hitl_handler: SlackHitlHandler | None = None,
        home_handler: SlackHomeHandler | None = None,
        feedback_handler: SlackFeedbackHandler | None = None,
    ) -> None:
        self._app_token = app_token
        self._slack_client = slack_client
        self._redis = redis_client
        self._agent_runner = agent_runner
        self._hitl_handler = hitl_handler
        self._home_handler = home_handler
        self._feedback_handler = feedback_handler
        self._client: SocketModeClient | None = None
        self._semaphore = asyncio.Semaphore(_MAX_CONCURRENT_RUNS)
        # Strong refs to in-flight work. asyncio only weakly references running
        # tasks, so without this a run can be garbage-collected mid-flight, and
        # we would have nothing to await on shutdown.
        self._tasks: set[asyncio.Task[None]] = set()
        # Set before close() snapshots _tasks, so no envelope accepted after that
        # point can escape the drain.
        self._closing = False
        self._retry_task: asyncio.Task[None] | None = None

    async def _on_request(self, client: SocketModeClient, req: SocketModeRequest) -> None:
        """Ack the envelope, then process it out of band.

        Ack must come first and must not wait on the agent: Slack redelivers
        after 3s and a run takes far longer. The work is tracked so shutdown can
        drain it instead of dropping it.
        """
        await client.send_socket_mode_response(
            SocketModeResponse(envelope_id=req.envelope_id)
        )

        payload: dict[str, Any] = req.payload or {}
        if req.type == "events_api":
            coro = self._process(payload)
        elif req.type == "interactive" and _is_open_modal_click(payload):
            # Bypassed semaphore: queuing behind up to _MAX_CONCURRENT_RUNS
            # long-running agent turns would blow past Slack's ~3s
            # trigger_id expiry before views.open ever runs.
            coro = self._process_open_modal(payload)
        elif req.type == "interactive" and payload.get("type") in (
            "block_actions", "view_submission", "view_closed",
        ):
            coro = self._process_interactive(payload)
        else:
            logger.debug("Ignoring unhandled Socket Mode envelope", envelope_type=req.type)
            return

        # Shutting down: do not start work the drain will not wait for. The event
        # is acked but unprocessed — Slack's retry lands on a live pod.
        if self._closing:
            logger.info("Declining Slack envelope during shutdown", **_pod_identity())
            coro.close()
            return

        task = asyncio.create_task(coro)
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)

    async def _process(self, payload: dict[str, Any]) -> None:
        """Run one event under the concurrency cap."""
        _bind_slack_tags()
        async with self._semaphore:
            await handle_event(
                envelope=payload,
                slack_client=self._slack_client,
                redis_client=self._redis,
                agent_runner=self._agent_runner,
                home=self._home_handler,
            )

    async def _process_interactive(self, payload: dict[str, Any]) -> None:
        """Run one HITL / feedback / App Home button click under the same
        concurrency cap as messages — a HITL resume and an App Home prompt are
        both agent runs, and feedback thumbs-up/modal-submission have no
        trigger_id timing constraint."""
        _bind_slack_tags()
        async with self._semaphore:
            await handle_interactive(
                payload=payload,
                hitl=self._hitl_handler,
                home=self._home_handler,
                feedback_handler=self._feedback_handler,
            )

    async def _process_open_modal(self, payload: dict[str, Any]) -> None:
        """Open a modal (HITL ask_user form, or feedback thumbs-down),
        deliberately outside ``_semaphore`` — see ``_is_open_modal_click``.
        ``handle_interactive`` itself re-derives the ``block_actions`` branch
        from the payload, so this is the same dispatch as
        ``_process_interactive``, just without the concurrency gate.
        """
        _bind_slack_tags()
        await handle_interactive(
            payload=payload,
            hitl=self._hitl_handler,
            home=self._home_handler,
            feedback_handler=self._feedback_handler,
        )

    def _log_connect_failure(self, exc: Exception) -> None:
        """Distinguish hitting Slack's connection cap from any other failure."""
        detail = str(exc)
        if "too_many_websockets" in detail:
            # Expected briefly while a canary overlaps the old pods. Still refused
            # after a rollout settles means replicas exceed the cap at steady
            # state, so the remedy stays in the message.
            logger.error(
                "Slack Socket Mode REFUSED — app is at Slack's 10-connection limit. "
                "This pod will not receive Slack events until a slot frees; if this "
                "persists after a rollout, reduce maxReplicas.",
                **_pod_identity(),
                error=detail,
            )
        else:
            logger.error(
                "Slack Socket Mode failed to connect",
                **_pod_identity(),
                error=detail,
            )

    async def start(self) -> None:
        """Open the WebSocket and begin receiving events.

        Never raises. A failed first connect is retried in the background, so app
        startup does not wait on Slack and the pod serves web traffic meanwhile.
        """
        if await self._try_connect():
            return
        self._retry_task = asyncio.create_task(self._retry_connect())

    async def _try_connect(self) -> bool:
        """One connect attempt. True once connected; failures are logged, not raised."""
        client = SocketModeClient(app_token=self._app_token)
        client.socket_mode_request_listeners.append(self._on_request)  # type: ignore[arg-type]
        try:
            await client.connect()
        except asyncio.CancelledError:
            # Shutdown cancelled us mid-connect. self._client is not set yet, so
            # close() cannot reach this client; release it here, then let the
            # cancellation through.
            await self._discard(client)
            raise
        except Exception as exc:
            self._log_connect_failure(exc)
            await self._discard(client)
            return False
        self._client = client
        logger.info(
            "Slack Socket Mode connected",
            **_pod_identity(),
            max_concurrent_runs=_MAX_CONCURRENT_RUNS,
        )
        return True

    @staticmethod
    async def _discard(client: SocketModeClient) -> None:
        """Close a client that never connected — it may still hold an aiohttp
        session, and a retry loop would otherwise leak one per attempt.

        Shielded so a cancellation that is already in flight cannot interrupt the
        close it triggered.
        """
        try:
            await asyncio.shield(client.close())
        except (Exception, asyncio.CancelledError) as exc:
            # Best-effort: the connection is already lost, so this is diagnostic.
            logger.debug("Could not close unconnected Slack client", error=str(exc))

    async def _retry_connect(self) -> None:
        """Keep trying to connect until it succeeds or the pod shuts down."""
        attempt = 0
        while not self._closing:
            delay = _CONNECT_RETRY_DELAYS_SECONDS[
                min(attempt, len(_CONNECT_RETRY_DELAYS_SECONDS) - 1)
            ]
            logger.warning(
                "Retrying Slack Socket Mode connection",
                **_pod_identity(),
                delay_seconds=delay,
                attempt=attempt + 1,
            )
            await asyncio.sleep(delay)
            # Re-checked after the sleep: a drain that began meanwhile must not be
            # followed by a fresh connection Slack would route events to.
            if self._closing:
                return
            if await self._try_connect():
                return
            attempt += 1

    async def close(self) -> None:
        """Drain in-flight runs, then tear the WebSocket down.

        Best-effort — must not block app shutdown. Draining matters because a
        rollout would otherwise abandon runs whose Slack events are already
        acked, leaving users with no reply and no retry.
        """
        # Stop intake FIRST. Snapshotting while the socket still accepts envelopes
        # would leave tasks created during the wait unawaited despite being acked.
        self._closing = True
        if self._retry_task is not None and not self._retry_task.done():
            self._retry_task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._retry_task
        self._retry_task = None
        pending = [t for t in self._tasks if not t.done()]
        if pending:
            logger.info(
                "Draining in-flight Slack runs before shutdown",
                count=len(pending),
                **_pod_identity(),
            )
            _done, still_running = await asyncio.wait(
                pending, timeout=_DRAIN_TIMEOUT_SECONDS,
            )
            if still_running:
                logger.warning(
                    "Slack runs still in flight at drain timeout — abandoning",
                    count=len(still_running),
                    **_pod_identity(),
                )
                for task in still_running:
                    task.cancel()

        if self._client is None:
            return
        try:
            await self._client.close()
            logger.info("Slack Socket Mode disconnected", **_pod_identity())
        except Exception as exc:
            logger.warning(
                "Error closing Slack Socket Mode client",
                **_pod_identity(),
                error=str(exc),
            )
        finally:
            self._client = None
