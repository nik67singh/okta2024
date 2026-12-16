"""Opt-in MCP-only SSE drain and terminal framing for the pinned transport SDK."""

import inspect
import json
import logging
import os
import textwrap
import time

import anyio
from sse_starlette.sse import EventSourceResponse

log = logging.getLogger(__name__)
REQUEST_BUDGET = 1800
_applied = False


class DrainState:
    def __init__(self):
        self.pending = {}
        self.completed_id = None


def request_state(transport, request_id):
    now = time.monotonic()
    deadlines = getattr(transport, "_okta_request_deadlines", {})
    # State lives only as long as its transport session and original request budget.
    deadlines = {key: value for key, value in deadlines.items() if value > now}
    if len(deadlines) >= 10000:
        raise RuntimeError("MCP drain request tracking capacity exceeded")
    deadlines[str(request_id)] = now + REQUEST_BUDGET
    transport._okta_request_deadlines = deadlines
    state = DrainState()
    state.pending[str(request_id)] = deadlines[str(request_id)]
    return state


def replay_state():
    state = DrainState()
    state.pending["lookup"] = time.monotonic() + 5
    return state


def select_replay_stream(state, transport, stream_id):
    from mcp.server.streamable_http import GET_STREAM_KEY

    state.pending.clear()
    if (
        stream_id
        and stream_id != GET_STREAM_KEY
        and str(stream_id) != state.completed_id
    ):
        # Reconnects never renew a tool's original execution budget. A restarted
        # worker with no original deadline cannot infer that work is still live.
        deadline = getattr(transport, "_okta_request_deadlines", {}).get(
            str(stream_id), time.monotonic()
        )
        state.pending[str(stream_id)] = deadline


class TrackingWriter:
    def __init__(self, writer, state):
        self.writer, self.state = writer, state

    def __getattr__(self, name):
        return getattr(self.writer, name)

    async def send(self, message):
        from mcp.types import JSONRPCRequest

        if isinstance(message.message, JSONRPCRequest):
            self.state.pending[str(message.message.id)] = (
                time.monotonic() + REQUEST_BUDGET
            )
        await self.writer.send(message)


class MCPEventSourceResponse(EventSourceResponse):
    def __init__(self, *args, drain_state=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.drain_state = drain_state
        self.shutdown = False
        self.deadline = 0
        self.rpc_complete = False
        self.work_stream = False
        self.incomplete = False
        original_iterator = self.body_iterator

        async def observe():
            async for event in original_iterator:
                yield event
                # Resuming after yield means the actual SSE send succeeded.
                if isinstance(event, dict) and event.get("event") == "message":
                    try:
                        message = json.loads(event["data"])
                    except (KeyError, TypeError, ValueError):
                        continue
                    if (
                        isinstance(message, dict)
                        and "id" in message
                        and ("result" in message or "error" in message)
                    ):
                        self.rpc_complete = True
                        if self.drain_state is not None:
                            self.drain_state.completed_id = str(message["id"])
                            self.drain_state.pending.pop(str(message["id"]), None)

        self.body_iterator = observe()

    async def _listen_for_exit_signal_with_grace(self):
        await self._listen_for_exit_signal()
        self.shutdown = True
        while self.active:
            deadlines = (
                list(self.drain_state.pending.values())
                if self.drain_state is not None
                else [self.deadline]
                if self.work_stream and not self.rpc_complete
                else []
            )
            if not deadlines:
                return
            remaining = max(deadlines) - time.monotonic()
            if remaining <= 0:
                self.incomplete = True
                return
            await anyio.sleep(min(0.1, remaining))

    async def __call__(self, scope, receive, send):
        started = ended = disconnected = send_failed = False
        self.deadline = time.monotonic() + REQUEST_BUDGET
        self.work_stream = scope.get("method") == "POST" or any(
            key.lower() == b"last-event-id" for key, _ in scope.get("headers", [])
        )

        async def observed_receive():
            nonlocal disconnected
            message = await receive()
            if message["type"] == "http.disconnect":
                disconnected = True
            return message

        async def observed_send(message):
            nonlocal started, ended, send_failed
            if message["type"] == "http.response.body" and ended:
                raise RuntimeError("Duplicate MCP terminal frame")
            try:
                await send(message)
            except OSError:
                send_failed = True
                log.warning(
                    "MCP_TRANSPORT_CLOSED reason=send_failed rpc_complete=%s",
                    self.rpc_complete,
                )
                raise
            if message["type"] == "http.response.start":
                started = True
            if message["type"] == "http.response.body" and not message.get(
                "more_body", False
            ):
                ended = True

        await super().__call__(scope, observed_receive, observed_send)
        # Only deliberate library shutdown is repaired; application failures propagate.
        if (
            self.shutdown
            and started
            and not ended
            and not disconnected
            and not send_failed
        ):
            with anyio.move_on_after(5, shield=True) as terminal_scope:
                await observed_send(
                    {"type": "http.response.body", "body": b"", "more_body": False}
                )
            if terminal_scope.cancel_called:
                log.warning(
                    "MCP_TRANSPORT_CLOSED reason=terminal_timeout rpc_complete=%s",
                    self.rpc_complete,
                )
                raise TimeoutError("MCP terminal frame send timed out")
        if self.shutdown:
            if self.drain_state is not None and self.drain_state.pending:
                self.incomplete = True
            log.warning(
                "MCP_TRANSPORT_CLOSED reason=shutdown terminal=%s rpc_complete=%s incomplete=%s",
                ended,
                self.rpc_complete,
                self.incomplete,
            )


def apply():
    global _applied
    if (
        _applied
        or os.getenv("LITELLM_MCP_STREAM_DRAIN_ENABLED", "false").lower() != "true"
    ):
        return
    from litellm.proxy import proxy_server
    from mcp.server import sse, streamable_http
    from mcp_asgi_bridge import stream_response

    bridge = proxy_server._stream_mcp_asgi_response
    if hasattr(bridge, "__wrapped__"):
        raise RuntimeError("Install MCP drain before OAuth diagnostic wrappers")
    if tuple(inspect.signature(bridge).parameters) != ("handle_fn", "scope", "receive"):
        raise RuntimeError("MCP bridge signature changed")
    bridge_source = inspect.getsource(bridge)
    if (
        "body_queue.put_nowait(None)" not in bridge_source
        or "headers_ready" not in bridge_source
    ):
        raise RuntimeError("MCP bridge source changed; review before patching")
    if (
        sse.EventSourceResponse is not EventSourceResponse
        or streamable_http.EventSourceResponse is not EventSourceResponse
    ):
        raise RuntimeError("MCP response factory changed")
    for name in ("_handle_post_request", "_handle_get_request", "_replay_events"):
        if "EventSourceResponse(" not in inspect.getsource(
            getattr(streamable_http.StreamableHTTPServerTransport, name)
        ):
            raise RuntimeError("MCP transport source changed")
    if "self._listen_for_exit_signal_with_grace" not in inspect.getsource(
        EventSourceResponse.__call__
    ):
        raise RuntimeError("SSE shutdown source changed")
    original = sse.SseServerTransport.connect_sse
    source = textwrap.dedent(inspect.getsource(original))
    anchors = {
        "self._read_stream_writers[session_id] = read_stream_writer": "drain_state = DrainState()\n    read_stream_writer = TrackingWriter(read_stream_writer, drain_state)\n    self._read_stream_writers[session_id] = read_stream_writer",
        "EventSourceResponse(content=sse_stream_reader, data_sender_callable=sse_writer)": "EventSourceResponse(content=sse_stream_reader, data_sender_callable=sse_writer, drain_state=drain_state)",
    }
    for old, new in anchors.items():
        if source.count(old) != 1:
            raise RuntimeError("MCP legacy SSE source changed")
        source = source.replace(old, new)
    namespace = {
        **original.__wrapped__.__globals__,
        "DrainState": DrainState,
        "TrackingWriter": TrackingWriter,
        "EventSourceResponse": MCPEventSourceResponse,
    }
    exec(compile(source, original.__wrapped__.__code__.co_filename, "exec"), namespace)
    stream_replacements = {}
    for method_name in ("_handle_post_request", "_replay_events"):
        method = getattr(streamable_http.StreamableHTTPServerTransport, method_name)
        method_source = textwrap.dedent(inspect.getsource(method))
        if method_name == "_handle_post_request":
            old = "response = EventSourceResponse("
            new = "response = EventSourceResponse(drain_state=request_state(self, request_id),"
            replacements = {old: new}
        else:
            replacements = {
                "async def replay_sender():": "drain_state = replay_state()\n        async def replay_sender():",
                "stream_id = await event_store.replay_events_after(last_event_id, send_event)": "stream_id = await event_store.replay_events_after(last_event_id, send_event)\n                    select_replay_stream(drain_state, self, stream_id)",
                "response = EventSourceResponse(": "response = EventSourceResponse(drain_state=drain_state,",
            }
        for old, new in replacements.items():
            if method_source.count(old) != 1:
                raise RuntimeError("MCP request/replay drain source changed")
            method_source = method_source.replace(old, new)
        method_namespace = {
            **method.__globals__,
            "EventSourceResponse": MCPEventSourceResponse,
            "request_state": request_state,
            "replay_state": replay_state,
            "select_replay_stream": select_replay_stream,
        }
        exec(
            compile(method_source, method.__code__.co_filename, "exec"),
            method_namespace,
        )
        stream_replacements[method_name] = method_namespace[method_name]

    for name, replacement in stream_replacements.items():
        setattr(streamable_http.StreamableHTTPServerTransport, name, replacement)
    sse.SseServerTransport.connect_sse = namespace["connect_sse"]
    sse.EventSourceResponse = streamable_http.EventSourceResponse = (
        MCPEventSourceResponse
    )
    proxy_server._stream_mcp_asgi_response = stream_response
    _applied = True
    log.warning("Installed MCP transport draining and ASGI bridge")
