"""Request-scoped context for passing inbound auth data to outbound auth."""

from contextvars import ContextVar
from dataclasses import dataclass


@dataclass
class RequestAuth:
    app_token: str
    okta_token: str


request_auth: ContextVar[RequestAuth | None] = ContextVar("request_auth", default=None)
