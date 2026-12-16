"""Authentication module for MCP servers."""

from .config import (
    InboundAuthConfig,
    ServerConfig,
)
from .context import RequestAuth, request_auth
from .manager import AuthManager
from .middleware import (
    OktaJwtConfig,
    OktaJwtValidator,
    extract_token,
    require_auth,
)

__all__ = [
    "AuthManager",
    "InboundAuthConfig",
    "OktaJwtConfig",
    "OktaJwtValidator",
    "RequestAuth",
    "ServerConfig",
    "extract_token",
    "request_auth",
    "require_auth",
]
