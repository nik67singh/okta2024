"""Per-row execution: client/ref_id holders and the retry wrapper.

Domain-agnostic — no case's ``Row``/``RowResult``/``run_one_row`` is imported
here. Callers (a case's own ``offline/batch.py`` fan-out, or its
``langsmith/target.py`` per-example driver) inject their own conversation
driver (``run_one_row_fn``) and error-result constructor
(``make_error_result``).
"""
from __future__ import annotations

import threading
import time
from typing import Callable, TypeVar

from evals.mcp.servicenow.src.core.console import truncate

Row = TypeVar("Row")
RowResult = TypeVar("RowResult")

_RETRYABLE_ERROR_TOKENS = (
    "NodeCancelledError",
    "RemoteProtocolError",
    "LocalProtocolError",
    "ReadError",
    "ReadTimeout",
    "WriteError",
    "ConnectError",
    "ConnectTimeout",
    "PoolTimeout",
    "Server disconnected",
    "Connection reset",
)


def _is_auth_error(msg: str) -> bool:
    return any(tok in msg for tok in ("401", "403", "Unauthorized", "Forbidden"))


def _is_retryable_error(msg: str) -> bool:
    return any(tok in msg for tok in _RETRYABLE_ERROR_TOKENS)


def build_client_factory(server_url: str, token: str | None):
    """Return a ``get_client_fn(new_token=None)`` that mints a LangGraph SDK client.

    The returned callable doubles as the token setter used by
    ``run_one_row_with_retry``'s auth-refresh path: passing ``new_token`` updates
    the shared holder so every later call uses the refreshed token.

    The client is built fresh on every call rather than cached. Its underlying
    ``httpx.AsyncClient`` binds to whichever event loop is running at
    construction time, so a cached client can't be reused across the per-row
    ``asyncio.run`` loops (or across worker threads).
    """
    _current_token: list[str | None] = [token]

    def _build_client(new_token: str | None = None):
        import httpx  # noqa: PLC0415
        from langgraph_sdk import get_client  # noqa: PLC0415
        if new_token is not None:
            _current_token[0] = new_token
        hdrs = {"Authorization": f"Bearer {_current_token[0]}"} if _current_token[0] else {}
        return get_client(
            url=server_url,
            headers=hdrs,
            timeout=httpx.Timeout(connect=10, read=600, write=60, pool=60),
        )

    return _build_client


def build_ref_id_holder(
    ref_id: str,
    refresh_ref_id_fn=None,
    refresh_interval: float = 600.0,
):
    """Return a thread-safe ``current_ref_id()`` that refreshes at most once per
    ``refresh_interval`` seconds.

    Call it right before starting a row. Individual rows finish well under the
    ~15 min IDGW ref_id TTL, so only the shared value needs staying fresh
    *between* rows, not mid-row — no background thread needed. With
    ``refresh_ref_id_fn=None`` the ref_id is static for the whole run.
    """
    _current: list[str] = [ref_id]
    _last_refresh: list[float] = [time.monotonic()]
    _lock = threading.Lock()

    def _current_ref_id() -> str:
        if refresh_ref_id_fn is None:
            return _current[0]
        if time.monotonic() - _last_refresh[0] < refresh_interval:
            return _current[0]
        with _lock:
            # Another worker may have refreshed while we waited on the lock.
            if time.monotonic() - _last_refresh[0] < refresh_interval:
                return _current[0]
            new_ref_id = refresh_ref_id_fn()
            _last_refresh[0] = time.monotonic()
            if new_ref_id:
                _current[0] = new_ref_id
                print("  [REF_ID] Refreshed ref_id")
            else:
                print("  [REF_ID] Refresh failed — keeping last-known ref_id")
        return _current[0]

    return _current_ref_id


def run_one_row_with_retry(
    row: Row,
    get_client_fn,
    user_id: str,
    ref_id: str,
    assistant_id: str,
    filling_agent,
    max_turns: int,
    run_one_row_fn: Callable[..., RowResult],
    make_error_result: Callable[[Row, str], RowResult],
    ensure_auth_token_fn=None,
    max_retries: int = 1,
    user_meta: dict | None = None,
    **driver_kwargs,
) -> RowResult:
    """Run one row, retrying transient server/transport failures and
    refreshing the auth token once on 401/403.

    ``run_one_row_fn`` is the case's own conversation driver (e.g.
    ``core.conversation.run_one_row``); ``make_error_result(row, error_text)``
    builds that case's ``RowResult`` with ``status="ERROR"`` when the driver
    raises instead of returning a graceful ERROR result itself.

    ``user_meta`` is the employee identity (email, department, manager …) that
    rides in the run context alongside ``user_id``/``ref_id``.

    ``**driver_kwargs`` is forwarded verbatim to ``run_one_row_fn``. This module
    is meant to hold no domain knowledge, so the judges a case happens to use
    (``claim_judge``, ``refusal_judge``, …) are its business, not this wrapper's
    — naming them here would mean editing shared code every time one case adds
    one.

    ``run_one_row_fn`` records failures on the returned RowResult
    (status="ERROR") rather than raising, so retry decisions read
    rr.status/rr.error instead of catching exceptions."""
    auth_refreshed = False

    for attempt in range(max_retries + 1):
        client = get_client_fn()
        try:
            rr = run_one_row_fn(
                row, client, user_id, ref_id, assistant_id, filling_agent, max_turns,
                user_meta=user_meta,
                **driver_kwargs,
            )
        except Exception as exc:  # noqa: BLE001
            rr = make_error_result(row, f"{type(exc).__name__}: {exc}")

        if rr.status != "ERROR":
            return rr

        if _is_auth_error(rr.error) and not auth_refreshed and ensure_auth_token_fn is not None:
            auth_refreshed = True
            print(f"  [AUTH] Detected auth error — refreshing token (attempt {attempt + 1})")
            try:
                new_token = ensure_auth_token_fn(force_login=True)
                get_client_fn(new_token)
                print("  [AUTH] Token refreshed — retrying")
                continue
            except Exception as auth_exc:  # noqa: BLE001
                print(f"  [AUTH] Token refresh failed: {auth_exc}")
                break

        if attempt < max_retries and _is_retryable_error(rr.error):
            delay = 2 ** attempt
            print(f"  [RETRY] {truncate(rr.error, 60)} — retrying in {delay}s "
                  f"(attempt {attempt + 2}/{max_retries + 1})")
            time.sleep(delay)
            continue

        break

    return rr
