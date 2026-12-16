"""__SERVICE__ MCP server.

Runs as streamable-http behind ALB at /udp/__SERVICE__/mcp (port 8080).
Identity resolution: x-user-id header (ALB OIDC) → Bearer JWT → DEV_USER_ID.
"""
import os
from mcp.server.fastmcp import FastMCP, Context
from dotenv import load_dotenv

load_dotenv()

mcp = FastMCP(
    "__SERVICE__",
    stateless_http=True,
)

_PATH_PREFIX = os.getenv("MCP_PATH_PREFIX", "/udp/__SERVICE__")
_PORT = int(os.getenv("MCP_PORT", "8080"))


def _user_id(ctx: Context) -> str:
    req = ctx.request_context.request
    uid = req.headers.get("x-user-id") or os.getenv("DEV_USER_ID", "")
    if not uid:
        raise ValueError("No user identity found")
    return uid


# ---------------------------------------------------------------------------
# Tools — add your MCP tools below
# ---------------------------------------------------------------------------

@mcp.tool()
async def hello(ctx: Context) -> str:
    """Example tool — replace with real implementation."""
    user = _user_id(ctx)
    return f"Hello from __SERVICE__, {user}"


# ---------------------------------------------------------------------------

if __name__ == "__main__":
    import uvicorn
    app = mcp.streamable_http_app()
    uvicorn.run(app, host="0.0.0.0", port=_PORT, root_path=_PATH_PREFIX)
