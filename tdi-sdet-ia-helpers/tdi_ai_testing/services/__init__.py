"""Generic, product-agnostic HTTP + MCP test-client framework.

No product URLs, endpoint paths, field names, or index names live here — see
each module's docstring for what stays out of scope.

``McpTestClient`` is deliberately NOT re-exported here so that importing this
package never forces the ``mcp`` extra to be installed. Import it directly:

    from tdi_ai_testing.services.mcp_client import McpTestClient
"""

from tdi_ai_testing.services.assertions import (
    assert_json_has_keys,
    assert_latency_within,
    assert_status_ok,
    assert_tool_available,
    assert_tool_call_ok,
)
from tdi_ai_testing.services.errors import ServiceTargetNotConfigured
from tdi_ai_testing.services.rest_client import (
    RestClient,
    ServiceResponseError,
    ServiceUnreachableError,
)
from tdi_ai_testing.services.target import ServiceTarget, resolve_target

__all__ = [
    "ServiceTarget",
    "resolve_target",
    "ServiceTargetNotConfigured",
    "RestClient",
    "ServiceUnreachableError",
    "ServiceResponseError",
    "assert_status_ok",
    "assert_json_has_keys",
    "assert_latency_within",
    "assert_tool_call_ok",
    "assert_tool_available",
]
