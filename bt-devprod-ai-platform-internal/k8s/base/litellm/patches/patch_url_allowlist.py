"""Let a leading-dot ``user_url_allowed_hosts`` entry match a whole DNS suffix.

Upstream ``_is_host_allowlisted`` compares each configured entry to the request
host by exact string (hostname or hostname:port), so ``.svc.cluster.local``
never matches ``google-workspace-mcp-tasks.mcp.svc.cluster.local`` and the SSRF
guard keeps refusing MCP OAuth discovery against our internal hosts. Our MCP
servers are registered by cluster-local url but advertise OAuth metadata on
their public ``*.llm.atko.ai`` host, which resolves into 172.27.0.0/16, so that
refusal is what leaves authorization_url unresolved and 400s every /register.

The alternative was ~20 exact host entries, one per MCP server, where a
forgotten entry is a 400 on a new server's first sign-in rather than a config
error. See the general_settings comment beside the allowlist for the widened
blast radius: the same allowlist governs every user-supplied URL fetch.

Suffix matching is additive. Exact entries keep working through the original,
and any host not under a configured suffix still faces the blocked-network
check. A suffix entry may carry a port (``.llm.atko.ai:443``), matching upstream's
``host:port`` form; without a port it matches the suffix on any port.

Still required as of v1.99.1: ``litellm_core_utils/url_utils.py`` builds a set of
``{host, host:port}`` candidates and intersects it with the allowlist, which is
exact-match only.
"""

import functools

from _patchlib import log

_applied = False


def apply():
    global _applied
    if _applied:
        return

    try:
        import litellm
        from litellm.litellm_core_utils import url_utils
    except Exception as exc:
        log(f"Could not import SSRF allowlist patch targets: {exc}")
        return

    original = getattr(url_utils, "_is_host_allowlisted", None)
    if original is None:
        log("url_utils has no _is_host_allowlisted; skipping suffix allowlist patch")
        return
    if getattr(original, "_okta_user_url_allowlist_suffix_patch", False):
        _applied = True
        return

    @functools.wraps(original)
    def _is_host_allowlisted_with_suffixes(hostname, effective_port):
        if original(hostname, effective_port):
            return True
        normalized = str(hostname or "").lower().rstrip(".")
        if not normalized:
            return False
        for entry in getattr(litellm, "user_url_allowed_hosts", None) or []:
            if not isinstance(entry, str) or not entry.startswith("."):
                continue
            suffix = entry.lower().rstrip(".")
            # Honour the "host:port" form upstream accepts on exact entries. A
            # port-bearing suffix compared against a bare hostname can never match,
            # so without this an entry like ".llm.atko.ai:443" would read as
            # configured and silently allowlist nothing.
            head, sep, tail = suffix.rpartition(":")
            if sep and head and tail.isdigit():
                if str(effective_port) != tail:
                    continue
                suffix = head
            # A bare "." would allowlist every host; require at least one label.
            if len(suffix) > 1 and normalized.endswith(suffix):
                return True
        return False

    _is_host_allowlisted_with_suffixes._okta_user_url_allowlist_suffix_patch = True
    url_utils._is_host_allowlisted = _is_host_allowlisted_with_suffixes
    _applied = True
    log("Installed DNS-suffix matching for user_url_allowed_hosts entries")
