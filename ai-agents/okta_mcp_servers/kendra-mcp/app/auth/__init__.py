"""
Auth0 authentication module for MCP servers.
"""

from .middleware import (
    Auth0Config,
    Auth0Validator,
    require_auth,
    extract_token,
)

__all__ = [
    'Auth0Config',
    'Auth0Validator',
    'require_auth',
    'extract_token',
]
