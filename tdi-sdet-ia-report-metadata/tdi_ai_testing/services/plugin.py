"""Pytest fixtures for the generic service-testing framework.

Registered via the ``pytest11`` entry point (see ``pyproject.toml``), so
installing the wheel gives consumers ``service_target``/``rest_client``/
``mcp_client`` with zero boilerplate, and consumers can still override any
fixture locally via ordinary pytest fixture shadowing.

No ``--service-env``/environment selector here yet: ``resolve_target`` has no
concept of environment (its precedence tiers are keyed on ``name`` alone), so
a flag would either no-op for most tiers or force a precedence redesign ahead
of any real consumer config. Deferred until a consumer's actual config shape
(e.g. per-env sections in ``SERVICE_TARGET_CONFIG``, or an env-suffixed
secret-naming convention) is known — see ``target.py``'s module docstring for
the current precedence.
"""

from __future__ import annotations

import os

import pytest
import pytest_asyncio

from tdi_ai_testing.services.errors import ServiceTargetNotConfigured
from tdi_ai_testing.services.rest_client import RestClient
from tdi_ai_testing.services.target import resolve_target


@pytest.fixture(scope="session")
def service_target(request):
    """Resolve the :class:`ServiceTarget` for this test session.

    Skips (rather than failing) when nothing is configured — this is the
    defence that keeps a consumer's PR gate green when no target is wired up
    yet. Consumers select which service by setting ``SERVICE_NAME`` or by
    overriding this fixture locally.
    """
    name = os.getenv("SERVICE_NAME", "default")
    secret_name = os.getenv("SERVICE_SECRET_NAME")
    try:
        return resolve_target(name, secret_name=secret_name)
    except ServiceTargetNotConfigured as exc:
        pytest.skip(str(exc))


@pytest.fixture
def rest_client(service_target):
    return RestClient(service_target)


@pytest_asyncio.fixture
async def mcp_client(service_target):
    """Async MCP test client, connected for the duration of one test.

    Skips clearly if the ``mcp`` package isn't installed (install the
    ``services`` extra) or if the resolved target has no ``mcp_url`` — this is
    the seam meant for "once specific config details are shared/added later".
    """
    try:
        # Guard on the submodule mcp_client.py actually imports, not just the
        # top-level package: an inert/partial "mcp" namespace-package install
        # can satisfy `import mcp` while still lacking real submodules, which
        # would otherwise surface as a confusing mid-test ModuleNotFoundError
        # instead of this clean skip.
        import mcp.client.streamable_http  # noqa: F401
    except ImportError:
        pytest.skip("mcp package not installed (or incomplete) — install with the 'services' extra")

    if not service_target.mcp_url:
        pytest.skip(f"Service target '{service_target.name}' has no mcp_url configured.")

    from tdi_ai_testing.services.mcp_client import McpTestClient

    async with McpTestClient(service_target) as client:
        yield client
