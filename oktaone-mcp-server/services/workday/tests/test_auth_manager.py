"""AuthManager is a thin reader of the per-request Workday access token.

The orchestrator owns OAuth STS Token Exchange and refresh; this MCP just
consumes the resulting `X-App-Token` parked on `request_auth` by
`InboundAuthMiddleware`.
"""

import pytest

from app.auth.context import RequestAuth, request_auth
from app.auth.manager import AuthManager


def test_uses_app_token_from_context_for_soap():
    token = request_auth.set(RequestAuth(app_token="wd-abc", okta_token="okta-xyz"))
    try:
        headers = AuthManager().get_headers(soap_action="Submit_Time_Off")
    finally:
        request_auth.reset(token)

    assert headers["Authorization"] == "Bearer wd-abc"
    assert headers["Content-Type"] == "text/xml; charset=utf-8"
    assert headers["SOAPAction"] == '"Submit_Time_Off"'


def test_no_auth_context_raises_clear_error():
    with pytest.raises(ValueError, match="No Workday auth context"):
        AuthManager().get_headers()
