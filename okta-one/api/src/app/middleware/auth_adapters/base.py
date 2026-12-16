from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from fastapi.responses import JSONResponse

if TYPE_CHECKING:
    from starlette.types import Receive, Scope, Send


class AuthRejected(Exception):
    """Internal signal used to stop auth and send a JSON response."""

    def __init__(self, status_code: int, content: dict[str, Any]) -> None:
        super().__init__(content.get("error", "auth_rejected"))
        self.status_code = status_code
        self.content = content


@dataclass
class AuthContext:
    """Normalized authenticated caller state."""

    channel: str
    user_sub: str
    user_record: dict[str, Any]
    session_id: str | None = None
    bearer_claims: dict[str, Any] | None = None
    okta_access_token: str | None = None
    # Set for an MCP caller's agent token: Dex exchanges this token, and the
    # user record is built per request and must not be persisted.
    xaa_subject: str | None = None

    @property
    def session(self) -> dict[str, Any]:
        """Compatibility view for handlers that still expect session data."""
        return {
            "user": self.user_record.get("user", {}),
            "id_token": self.user_record.get("id_token"),
            "refresh_token": self.user_record.get("refresh_token"),
            "token_ref_id": self.user_record.get("token_ref_id", ""),
            "connector_statuses": self.user_record.get("connector_statuses", {}),
            "interaction_uris": self.user_record.get("interaction_uris", {}),
        }


class AuthAdapter(ABC):
    @abstractmethod
    def matches_request(self, scope: Scope) -> bool: ...

    @abstractmethod
    async def authenticate(self, scope: Scope, receive: Receive, send: Send) -> AuthContext | None: ...

    async def _authenticate(self, scope: Scope, receive: Receive, send: Send) -> AuthContext | None:
        """Run authenticate, send JSON error on AuthRejected, then touch the user record."""
        try:
            auth_context = await self.authenticate(scope, receive, send)
        except AuthRejected as exc:
            await JSONResponse(status_code=exc.status_code, content=exc.content)(scope, receive, send)
            return None

        if auth_context and auth_context.user_sub:
            app = scope.get("app")
            auth_store = getattr(getattr(app, "state", None), "auth_store", None)
            if auth_store:
                try:
                    await auth_store.users.touch(auth_context.user_sub)
                except Exception:
                    pass  # touch is best-effort; don't fail the request

        return auth_context
