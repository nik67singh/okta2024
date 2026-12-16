"""ASGI middleware that gives every request its own log context.

Binds ``request_id`` and ``client`` into structlog's contextvars so every log line emitted
while handling the request carries them, and returns the id to the caller as
``X-Request-ID`` so a user can quote it when reporting a problem. ``user_id`` is bound
later, once authentication has resolved who the caller is (``resolve_principal``).

Contextvars outlive the request that set them in a long-lived task, so the context is
cleared first; otherwise one request's ``user_id`` could be stamped on the next one's logs.
"""

import uuid

from observability import bind_context, clear_context
from observability.client_context import CLIENT_HEADER, normalize_client
from starlette.datastructures import Headers, MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

REQUEST_ID_HEADER = "X-Request-ID"


class RequestContextMiddleware:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        request_id = uuid.uuid4().hex
        # normalize_client collapses anything outside the registry (or absent) to "unknown",
        # so a caller-supplied value is never logged verbatim. It is an advisory tag only.
        client = normalize_client(Headers(scope=scope).get(CLIENT_HEADER))
        clear_context()
        bind_context(request_id=request_id, client=client)

        async def add_request_id(message: Message) -> None:
            if message["type"] == "http.response.start":
                MutableHeaders(scope=message)[REQUEST_ID_HEADER] = request_id
            await send(message)

        await self.app(scope, receive, add_request_id)
