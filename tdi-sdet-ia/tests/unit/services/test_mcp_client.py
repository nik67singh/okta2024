"""Unit tests for tdi_ai_testing.services.mcp_client.

Guarded by pytest.importorskip("mcp") — only runs if the `services` extra
(mcp>=1.28,<2) is installed.

Two groups of tests:

1. Protocol-level tests (list_tools/call_tool/structured_payload) use the mcp
   SDK's own in-memory transport helper
   (mcp.shared.memory.create_connected_server_and_client_session) against a
   tiny inline FastMCP server — real protocol implementation, no network, no
   mocking of the SDK itself. These construct McpTestClient directly and
   attach a session obtained via the in-memory helper, since that helper has
   no streamable-HTTP equivalent.

2. __aenter__/__aexit__ tests exercise the real streamable-HTTP transport
   against a genuine local server (a FastMCP streamable_http_app run in a
   subprocess) for the happy path, and a connection to a closed local port for
   the failure path. This is deliberate: __aenter__ previously used an
   AsyncExitStack to enter three nested async-context-managers, which — when
   the connection failed partway through — unwound anyio cancel scopes across
   a task boundary and raised RuntimeError: "Attempted to exit cancel scope in
   a different task than it was entered in" instead of the real connection
   error; in the reproduction that surfaced this, the failure didn't even
   reach the caller's `except Exception` — an uncaught CancelledError escaped
   asyncio.run() itself. The in-memory-transport tests above cannot catch this
   because they bypass __aenter__ by injecting `_session` directly. Only a
   real transport connection attempt exercises the nested-context-manager
   unwind path where the bug lived.
"""

import socket
import subprocess
import sys
import time
from pathlib import Path

import pytest

# Guard on the submodule, not just top-level "mcp": an inert/partial mcp
# namespace-package install can satisfy `import mcp` while still lacking
# real submodules, which would otherwise surface as a hard failure here
# instead of a clean skip.
pytest.importorskip("mcp.shared.memory")

from tdi_ai_testing.services.mcp_client import McpTestClient  # noqa: E402
from tdi_ai_testing.services.target import ServiceTarget  # noqa: E402


def _make_server():
    from typing import Any

    from mcp.server.fastmcp import FastMCP

    server = FastMCP("test-server")

    # NOTE: the return annotation must be the parameterized dict[str, Any],
    # not a bare `dict` — FastMCP's func_metadata only builds a structured
    # output model (and thus populates CallToolResult.structuredContent) for
    # the parameterized form. A bare `dict` return silently produces only
    # unstructured TextContent, which looks like a client-side bug otherwise.
    @server.tool()
    def echo(text: str) -> dict[str, Any]:
        return {"echo": text}

    @server.tool()
    def fail() -> dict[str, Any]:
        raise RuntimeError("deliberate failure")

    return server


def _target():
    return ServiceTarget(name="widget", mcp_url="https://widget.example.com/mcp")


def test_constructor_requires_mcp_url():
    with pytest.raises(ValueError, match="mcp_url"):
        McpTestClient(ServiceTarget(name="widget"))


# ─────────────────── __aenter__/__aexit__ against a real transport ──────────────────── #
#
# A free-standing script (not a fixture-embedded string) so the subprocess's
# traceback, if the server fails to start, points at a real file/line instead
# of "<string>". ws="none" avoids this environment's unrelated broken/absent
# `websockets` package — these tests only need streamable-HTTP, never
# websockets, so pinning the server to the transport actually under test is
# correct regardless of environment, not just a workaround here.
_SERVER_SCRIPT = """
from typing import Any
from mcp.server.fastmcp import FastMCP
import uvicorn

server = FastMCP("test-server")

@server.tool()
def echo(text: str) -> dict[str, Any]:
    return {"echo": text}

app = server.streamable_http_app()
uvicorn.run(app, host="127.0.0.1", port=__PORT__, log_level="error", ws="none")
"""


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _wait_until_listening(port: int, timeout_s: float = 10.0) -> None:
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.5):
                return
        except OSError:
            time.sleep(0.1)
    raise RuntimeError(f"Test MCP server never started listening on port {port}")


@pytest.fixture
def live_mcp_server(tmp_path):
    """Start a real FastMCP streamable-HTTP server in a subprocess and yield its URL."""
    port = _free_port()
    script_path = tmp_path / "mcp_test_server.py"
    script_path.write_text(_SERVER_SCRIPT.replace("__PORT__", str(port)))

    proc = subprocess.Popen(
        [sys.executable, str(script_path)],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
    )
    try:
        _wait_until_listening(port)
        yield f"http://127.0.0.1:{port}/mcp"
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()


@pytest.mark.localhost
@pytest.mark.asyncio
async def test_aenter_happy_path_connects_and_calls_tool(live_mcp_server):
    target = ServiceTarget(name="widget", mcp_url=live_mcp_server, timeout_s=10.0)

    async with McpTestClient(target) as client:
        result = await client.call_tool("echo", {"text": "hi"})
        assert McpTestClient.structured_payload(result) == {"echo": "hi"}


@pytest.mark.localhost
@pytest.mark.asyncio
async def test_aenter_connection_failure_raises_catchable_error():
    """Regression test: __aenter__ previously used an AsyncExitStack to enter
    three nested async-context-managers across separate calls. When the
    connection failed partway through, anyio's cancel-scope unwind ran in a
    different task than it was entered in, raising an unrelated RuntimeError
    ("Attempted to exit cancel scope in a different task than it was entered
    in") that masked the real connection error — and in the original
    reproduction, didn't even reach this except block at all (an uncaught
    CancelledError escaped asyncio.run() itself instead). Connecting to a
    closed local port forces a real, deterministic connection failure through
    the actual transport stack.
    """
    import httpx

    target = ServiceTarget(name="widget", mcp_url="http://127.0.0.1:1/mcp", timeout_s=2.0)

    with pytest.raises(BaseException) as exc_info:
        async with McpTestClient(target):
            pass

    raised = exc_info.value
    assert not isinstance(raised, RuntimeError), (
        f"Got RuntimeError (likely the cancel-scope bug resurfacing): {raised}"
    )
    try:
        exception_group_type = ExceptionGroup
    except NameError:
        exception_group_type = ()
    if isinstance(raised, exception_group_type):
        assert any(isinstance(e, httpx.ConnectError) for e in raised.exceptions), (
            f"Expected httpx.ConnectError inside the group, got: {raised.exceptions}"
        )
    else:
        assert isinstance(raised, httpx.ConnectError)


@pytest.mark.asyncio
async def test_list_tools_returns_registered_tools():
    from mcp.shared.memory import create_connected_server_and_client_session

    server = _make_server()
    async with create_connected_server_and_client_session(server) as session:
        client = McpTestClient(_target())
        client._session = session

        result = await client.list_tools()

        names = [tool.name for tool in result.tools]
        assert "echo" in names
        assert "fail" in names


@pytest.mark.asyncio
async def test_call_tool_returns_structured_content():
    from mcp.shared.memory import create_connected_server_and_client_session

    server = _make_server()
    async with create_connected_server_and_client_session(server) as session:
        client = McpTestClient(_target())
        client._session = session

        result = await client.call_tool("echo", {"text": "hello"})

        assert result.isError is False
        assert McpTestClient.structured_payload(result) == {"echo": "hello"}


@pytest.mark.asyncio
async def test_call_tool_reports_tool_level_error():
    from mcp.shared.memory import create_connected_server_and_client_session

    server = _make_server()
    async with create_connected_server_and_client_session(server) as session:
        client = McpTestClient(_target())
        client._session = session

        result = await client.call_tool("fail", {})

        assert result.isError is True
