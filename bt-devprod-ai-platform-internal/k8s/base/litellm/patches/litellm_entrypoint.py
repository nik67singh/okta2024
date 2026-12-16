#!/usr/bin/env python3
"""LiteLLM proxy entrypoint that installs Okta's local runtime patches.

Replaces `litellm ...` with `python3 /app/patches/litellm_entrypoint.py ...`.
The ConfigMap is mounted as a directory so the sibling ``patch_*`` modules
resolve off ``sys.path[0]`` (this script's own directory).

See README.md beside this file for what each patch does and when it can go.

Two invariants:
* ``patch_ssl_trust`` runs FIRST, before litellm is imported, because it wraps
  ``ssl.create_default_context`` and any module that already built a context
  keeps the strict flags.
* every other patch defers its litellm imports into ``apply()``, so importing
  the modules up here does not pull litellm in early.

``apply_all()`` runs twice by design: once here, and again in every gunicorn
worker's ``post_fork``. Patches that installed are idempotent; patches whose
import failed at startup get a second chance in the worker.

Headroom, Okta STS, and direct ID-JAG are not installed here. Headroom was
left behind on purpose. STS / ID-JAG wait for MCP leave-behind + secrets.
Cold routing and MCP stream drain apply() no-op unless their env flags are set.
"""

import traceback

import patch_claude_observability
import patch_claude_transport
import patch_gunicorn_drain
import patch_jwt_email_fallback
import patch_jwt_team_sync
import patch_kb_resource_names
import patch_mcp_cold_routing
import patch_mcp_identity
import patch_mcp_oauth_discovery
import patch_mcp_oauth_limits
import patch_mcp_routing
import patch_mcp_stream_drain
import patch_router_config
import patch_ssl_trust
import patch_url_allowlist
from _patchlib import log

# Must precede the litellm import at the bottom of this file.
patch_ssl_trust.apply()
patch_router_config.apply()


def apply_all():
    patch_ssl_trust.apply()
    patch_url_allowlist.apply()
    patch_kb_resource_names.apply()
    patch_jwt_email_fallback.apply()
    patch_jwt_team_sync.apply()
    patch_mcp_oauth_discovery.apply()
    patch_mcp_identity.apply()
    patch_mcp_routing.apply()
    patch_mcp_cold_routing.apply()
    patch_mcp_stream_drain.apply()
    patch_mcp_oauth_limits.apply()
    patch_claude_observability.apply()
    patch_claude_transport.apply()


patch_gunicorn_drain.apply(apply_all)

try:
    apply_all()
except Exception:
    # Not fatal — post_fork retries every patch in each worker, and a raise here
    # CrashLoops the fleet. But each apply() already catches and logs its own
    # import failures, so anything reaching this handler is unexpected: print it,
    # or the only signal that a patch never installed is its missing log line.
    log("apply_all() raised before run_server(); patches may not be installed")
    traceback.print_exc()

from litellm.proxy.proxy_cli import run_server  # noqa: E402

run_server()
