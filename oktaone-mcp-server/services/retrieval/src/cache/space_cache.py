"""
SpaceCache — Gate 2 user space membership cache backed by Valkey.

Stores which spaces each user can access so query_handler can pre-filter
OpenSearch results to only search within accessible spaces, eliminating
~90% of unauthorized docs before they reach Gate 3 FGA BatchCheck.

Cache key:   user:{fga_safe_user_id}:allowed_spaces
Value type:  SET of "space:X" strings
TTL:         600s (10 min) — configurable via SPACE_CACHE_TTL env var

Population (lazy warm, default):
  On cache miss, SpaceCache calls FGA ListObjects to get all spaces the
  user can access via the can_access relation, then stores in Valkey.
  Every query in the session after the first is served from Valkey (~1ms).

Population (eager warm, Phase 2):
  Connectors will write user→spaces directly to Valkey at FGA sync time,
  so session start is instant with no FGA call needed.

Graceful degradation:
  If Valkey is unavailable (VALKEY_ENDPOINT not set, connection refused,
  or timeout), get_allowed_spaces() returns an empty list and the caller
  skips the space filter — Gate 3 FGA BatchCheck runs as before.
  No exception is raised; degradation is logged at WARNING level.
"""
import asyncio
import logging
import os

log = logging.getLogger(__name__)

_TTL    = int(os.environ.get("SPACE_CACHE_TTL", "600"))
_PREFIX = "user"
_SUFFIX = "allowed_spaces"
# Reverse-index TTL is slightly longer than the user-key TTL so the
# reverse set never expires before the keys it points at — otherwise
# space-ACL invalidations could miss users whose user-key was warmed
# right at the boundary.
_REVERSE_TTL = _TTL + 100


def _cache_key(user_id: str) -> str:
    return f"{_PREFIX}:{user_id}:{_SUFFIX}"


def _reverse_key(space_id: str) -> str:
    """Reverse index: `space:{space_id}:cached_for_users` — read by the
    rag-permission-worker on space-ACL change so it can DEL each user's
    allowed_spaces key. Format must stay in sync with the worker
    (rag-connectors/src/permission_worker/invalidator.py)."""
    sid = space_id.split(":", 1)[1] if space_id.startswith("space:") else space_id
    return f"space:{sid}:cached_for_users"


def _fga_config():
    from openfga_sdk import ClientConfiguration
    from openfga_sdk.credentials import Credentials, CredentialConfiguration
    return ClientConfiguration(
        api_url               = os.environ.get("AUTH0_FGA_API_URL", "https://api.us1.fga.dev"),
        store_id              = os.environ["AUTH0_FGA_STORE_ID"],
        authorization_model_id = os.environ.get("AUTH0_FGA_MODEL_ID", ""),
        credentials=Credentials(
            method="client_credentials",
            configuration=CredentialConfiguration(
                api_issuer    = os.environ.get("AUTH0_FGA_TOKEN_ISSUER", "auth.fga.dev"),
                api_audience  = os.environ.get("AUTH0_FGA_API_AUDIENCE", "https://api.us1.fga.dev/"),
                client_id     = os.environ["AUTH0_FGA_CLIENT_ID"],
                client_secret = os.environ["AUTH0_FGA_CLIENT_SECRET"],
            ),
        ),
    )


async def _fga_list_spaces(user_id: str) -> list[str]:
    """
    Call FGA ListObjects to get all spaces the user can access.
    Uses the can_access relation which traverses:
      viewer → editor → admin → owner
      group#member → any of the above
      parent space chain (GDrive subfolder hierarchy)
    """
    from openfga_sdk import OpenFgaClient
    from openfga_sdk.client.models import ClientListObjectsRequest
    try:
        async with OpenFgaClient(_fga_config()) as client:
            resp = await client.list_objects(ClientListObjectsRequest(
                user     = f"user:{user_id}",
                relation = "can_access",
                type     = "space",
            ))
            return resp.objects or []
    except Exception as e:
        log.warning(f"SpaceCache: FGA ListObjects failed for user {user_id}: {e}")
        return []


class SpaceCache:
    """
    Valkey-backed user space membership cache.

    Usage in query_handler.py:
        cache = SpaceCache()                          # once in __init__
        spaces = cache.get_allowed_spaces(user_id)   # per query
    """

    def __init__(self):
        from . import _valkey_conn
        self._client = _valkey_conn.connect("SpaceCache")
        if self._client is None and os.environ.get("VALKEY_ENDPOINT"):
            log.warning("SpaceCache: Gate 2 will degrade to FGA ListObjects per query")

    # ── public API ───────────────────────────────────────────────────

    def get_allowed_spaces(self, user_id: str) -> list[str]:
        """
        Return list of space IDs the user can access.

        When Valkey is available: read from cache, warm from FGA ListObjects on miss.
        When Valkey is unavailable: call FGA ListObjects directly (uncached, ~200ms).
          This ensures Gate 2 enforcement is always active — anonymous / unknown users
          will receive an empty list from FGA and see zero results, not everything.

        Do NOT return [] when Valkey is down — that would disable Gate 2 entirely
        and let any user (including anonymous) bypass space-level access control.
        """
        if not self._client:
            # Valkey unavailable — fall through to FGA ListObjects directly (no caching).
            # Slower (~200ms) but correct: anonymous users get [] → all docs filtered out.
            return self._run_fga_list(user_id)

        try:
            spaces = list(self._client.smembers(_cache_key(user_id)))
            if spaces:
                return spaces
        except Exception as e:
            log.warning(f"SpaceCache: Valkey read error: {e} — falling back to FGA")
            return self._run_fga_list(user_id)

        # Valkey connected but cache miss — warm from FGA
        spaces = self._run_fga_list(user_id)
        if spaces:
            self._warm(user_id, spaces)
        return spaces

    def warm(self, user_id: str, spaces: list[str]) -> None:
        """Explicitly warm the cache — called by connectors at FGA sync time (Phase 2)."""
        if self._client and spaces:
            self._warm(user_id, spaces)

    def invalidate(self, user_id: str) -> None:
        """Delete cached spaces — call on logout or permission revocation."""
        if self._client:
            try:
                self._client.delete(_cache_key(user_id))
            except Exception as e:
                log.warning(f"SpaceCache: invalidate error: {e}")

    def is_available(self) -> bool:
        """True if Valkey is reachable."""
        if not self._client:
            return False
        try:
            return self._client.ping()
        except Exception:
            return False

    # ── private ──────────────────────────────────────────────────────

    def _warm(self, user_id: str, spaces: list[str]) -> None:
        try:
            key = _cache_key(user_id)
            pipe = self._client.pipeline()
            pipe.delete(key)
            pipe.sadd(key, *spaces)
            pipe.expire(key, _TTL)
            for space in spaces:
                rkey = _reverse_key(space)
                pipe.sadd(rkey, user_id)
                pipe.expire(rkey, _REVERSE_TTL)
            pipe.execute()
        except Exception as e:
            log.warning(f"SpaceCache: warm error: {e}")

    def _run_fga_list(self, user_id: str) -> list[str]:
        try:
            asyncio.get_running_loop()
            import concurrent.futures
            with concurrent.futures.ThreadPoolExecutor() as pool:
                return pool.submit(asyncio.run, _fga_list_spaces(user_id)).result()
        except RuntimeError:
            return asyncio.run(_fga_list_spaces(user_id))
