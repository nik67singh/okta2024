"""
Authentication module for all agent types.

Provides authentication helpers for:
- Auth0 Bearer tokens (React Agent v3/v4)
- IDGW OAuth (External CS)

Usage
-----
For React Agent (Auth0):
    from tdi_ai_testing.auth import get_auth_headers
    headers = get_auth_headers(endpoint=url)
    client = get_client(url=url, headers=headers)

For External CS (IDGW OAuth):
    from tdi_ai_testing.auth import IdgwAuthHelper
    helper = IdgwAuthHelper()
    auth_ctx = helper.get_auth_context()  # {"ref_id": str, "cookies": dict}
"""

from .auth0_client import get_auth_headers, get_bearer_token, is_v4_endpoint
from .idgw_auth_helper import IdgwAuthHelper

__all__ = [
    # Auth0 (React Agent)
    "get_auth_headers",
    "get_bearer_token",
    "is_v4_endpoint",

    # IDGW OAuth (External CS)
    "IdgwAuthHelper",
]
