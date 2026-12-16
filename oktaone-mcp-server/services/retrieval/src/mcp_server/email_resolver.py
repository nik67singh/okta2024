"""Resolve email → Okta UUID for the LiteLLM gateway path.

When the LiteLLM MCP gateway forwards a request, an `X-Litellm-User-Email`
header is always present. For callers authenticated with an Okta JWT that
header rides alongside `X-Litellm-User-Token` (the renamed bearer); for
callers authenticated with a LiteLLM virtual key only the email is set.
The email-only path resolves through this module so FGA gates can run
against the canonical Okta UUID.

The map is loaded from `okta_users` once and refreshed every TTL seconds.

Fallback symmetry with the connectors: when an email is NOT in `okta_users`,
the rag-connectors identity resolver (base/identity_resolver.py
EmailToOktaResolver.resolve) writes FGA membership tuples keyed by
`_safe_id(email)` (e.g. `user:alex-kirchner-at-okta-com`), not the okta UUID.
If retrieval returned None here, those callers would never match their own
group memberships. So on a miss we mirror the connector's `_safe_id(email)`
fallback, keeping both sides on the same key whether or not `okta_users` is
fully populated. Disable via EMAIL_RESOLVER_SAFE_ID_FALLBACK=false.
"""
import logging
import os
import re
import threading
import time

from ..db import get_conn

log = logging.getLogger(__name__)

_TTL = int(os.environ.get("EMAIL_RESOLVER_TTL", "600"))
_SAFE_ID_FALLBACK = os.environ.get("EMAIL_RESOLVER_SAFE_ID_FALLBACK", "true").lower() != "false"


def _safe_id(value: str, max_len: int = 36) -> str:
    """Sanitize a string to a valid FGA id (alphanumeric + hyphens/underscores).

    MUST stay identical to rag-connectors base_fga_sync._safe_id so the id we
    derive from an email here matches the membership tuples the connectors wrote.
    """
    safe = re.sub(r"@", "-at-", value)
    safe = re.sub(r"[^a-zA-Z0-9_-]", "-", safe)
    return safe[:max_len]

_lock = threading.Lock()
_map: dict[str, str] = {}
_loaded_at: float = 0.0


def _load() -> dict[str, str]:
    out: dict[str, str] = {}
    try:
        with get_conn() as conn:
            with conn.cursor() as cur:
                cur.execute("""
                    SELECT email, okta_user_id
                    FROM   okta_users
                    WHERE  email IS NOT NULL
                      AND  okta_user_id IS NOT NULL
                """)
                out = {email.lower(): okta_id for email, okta_id in cur.fetchall()}
        log.info("EmailResolver: loaded %d entries", len(out))
    except Exception as exc:
        log.warning("EmailResolver: load failed: %s", exc)
    return out


def resolve(email: str) -> str | None:
    """Return the canonical FGA user id for `email`.

    Okta UUID if the email is in `okta_users`; otherwise `_safe_id(email)` to
    match the connector's fallback (see module docstring), or None when the
    fallback is disabled / email is empty.
    """
    if not email:
        return None
    # Normalize once: email is case-insensitive, so the same caller must map to
    # the same FGA id regardless of header casing — used for BOTH the okta_users
    # lookup and the _safe_id fallback (connector tuples are lower-cased emails).
    email = email.lower()
    global _map, _loaded_at
    now = time.monotonic()
    with _lock:
        if not _map or (now - _loaded_at) > _TTL:
            _map = _load()
            _loaded_at = now
    okta_id = _map.get(email)
    if okta_id:
        return okta_id
    return _safe_id(email) if _SAFE_ID_FALLBACK else None
