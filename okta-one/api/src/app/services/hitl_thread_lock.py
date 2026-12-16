"""Per-thread mutex for HITL stream processing.

When the agent calls ``interrupt()``, LangGraph Platform pauses the run
and the next user message on that thread must be sent as
``Command(resume={"message": "<text>"})``. LGP itself owns the paused
state — it lives on the thread checkpoint indefinitely, so the router
reads it directly via ``get_thread_state`` rather than mirroring it in
Redis (a mirror would expire and lose the pause if the user takes
longer than the TTL to reply, and would drift from LGP's truth on any
write that fails to land in both places).

What this class DOES own is the short-lived per-thread lock that
prevents two in-flight messages on the same thread from racing each
other through the streaming endpoint.

Architecture::

    Router  ──try_lock()/unlock()──▸  Redis (TTL 300s)  — concurrency guard
"""

from __future__ import annotations

import uuid
from typing import TYPE_CHECKING

from observability import get_logger
from redis.exceptions import WatchError

if TYPE_CHECKING:
    import redis

logger = get_logger(__name__)

# Data classification: Okta Internal — Okta Data Classification and Handling
# Standard. Unlike the auth/token stores this fronts only a thread-id mutex
# flag (no personal information, secrets, or proprietary content), so it is
# Internal rather than Restricted.
#
# Namespaced Redis key prefix — matches the project convention used by
# token_store / session / okta_token_store.
HITL_LOCK_PREFIX = "okta1:hitl:lock:"

# Lock TTL — matches the httpx stream read timeout (300s) so a crashed
# API process can't block the thread for longer than the stream itself
# would have.
HITL_LOCK_TTL = 300


class HitlThreadLock:
    """Redis-backed per-thread mutex for HITL stream processing."""

    def __init__(
        self,
        redis_client: redis.Redis,
        *,
        lock_ttl: int = HITL_LOCK_TTL,
    ) -> None:
        self._redis = redis_client
        self._lock_ttl = lock_ttl

    def try_lock(self, thread_id: str) -> str | None:
        """Acquire a short-lived lock for processing a message on this thread.

        Returns a per-acquisition fencing token on success, or ``None`` if
        another request is already in flight for the same thread. Uses
        ``SET NX EX`` so the check + write is atomic — no TOCTOU window.

        The returned token MUST be passed back to `unlock` so a lock is
        only ever released by the request that currently holds it.
        """
        key = f"{HITL_LOCK_PREFIX}{thread_id}"
        token = uuid.uuid4().hex
        # ``set`` with nx=True returns True on acquire, None on already-held.
        acquired = self._redis.set(key, token, nx=True, ex=self._lock_ttl)
        return token if acquired else None

    def unlock(self, thread_id: str, token: str) -> bool:
        """Release the per-thread lock iff this caller still holds it.

        Deletes the key only when its stored value matches ``token`` (the
        value returned by :meth:`try_lock`), via a WATCH/MULTI/EXEC compare-
        and-delete. If the lock already expired on TTL and was re-acquired by
        another request, its value no longer matches ``token`` and this call
        is a no-op — it never disturbs the new holder. Returns True when this
        call actually released the lock.
        """
        if not token:
            return False
        key = f"{HITL_LOCK_PREFIX}{thread_id}"
        with self._redis.pipeline() as pipe:
            try:
                pipe.watch(key)
                if pipe.get(key) != token:
                    # Not ours (expired, re-acquired, or already gone).
                    return False
                pipe.multi()
                pipe.delete(key)
                results = pipe.execute()
            except WatchError:
                # Key changed between WATCH and EXEC — another request won it;
                # the lock we were asked to release is no longer ours.
                return False
        return bool(results and results[0])
