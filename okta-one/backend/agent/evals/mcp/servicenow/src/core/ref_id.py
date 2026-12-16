"""
Programmatic IDGW ref_id refresh for long-running evals.

`POST /api/v1/auth/resolve-token` refuses to re-mint a ref_id over the
bearer channel (410 "must re-login") but *will* re-run the STS exchange
over the web channel — selected purely by sending the `okta1_session`
cookie, no header/body flag needed (api/src/app/middleware/auth_adapters/
web_ui.py). That session is Redis-backed and sliding (every authenticated
request resets its TTL), so polling this endpoint with the same cookie
keeps minting fresh ref_ids indefinitely — no browser needed after the
cookie is captured once (same devtools copy as scripts/local/refresh_ref_id.py).

Known unknown: the STS re-exchange resends the same id_token bytes
captured at the cookie's login as `subject_token`. Whether Okta's
authorization server keeps accepting that over many hours is an Okta-org
policy setting invisible from this codebase — if it eventually stops,
resolve_ref_id returns None and callers should log a warning and keep
using the last-known ref_id rather than fail the run.

Usage:
    from evals.mcp.servicenow.src.core.ref_id import resolve_ref_id

    new_ref_id = resolve_ref_id(api_base_url, session_cookie, ref_id)
    if new_ref_id is None:
        ...  # keep using the old ref_id, log a warning
"""
import httpx

_COOKIE_NAME = "okta1_session"


def resolve_ref_id(
    api_base_url: str,
    session_cookie: str,
    ref_id: str,
    connector_id: str | None = None,
) -> str | None:
    """Call POST /api/v1/auth/resolve-token over the web channel and return
    the (possibly refreshed) ref_id, or None on any failure.

    On failure, prints the actual status/body so callers aren't left
    guessing why — a bare None here used to hide a 403 ("ref_id mismatch",
    the body's ref_id must equal the session's stored token_ref_id) versus
    a 502 ("Token re-exchange produced no tokens", the Okta id_token reuse
    caveat) versus a plain connection failure. Those need different fixes.
    """
    # Strip quotes an `.env` value may carry; a quoted host resolves to a
    # nonexistent nodename, so the refresh fails silently and the run keeps a
    # ref_id that expires after ~15 min.
    api_base_url = (api_base_url or "").strip().strip('"').strip("'")
    session_cookie = (session_cookie or "").strip().strip('"').strip("'")

    try:
        resp = httpx.post(
            f"{api_base_url.rstrip('/')}/api/v1/auth/resolve-token",
            cookies={_COOKIE_NAME: session_cookie},
            json={"ref_id": ref_id, "connector_id": connector_id},
            timeout=15.0,
        )
    except httpx.HTTPError as exc:
        print(f"  [REF_ID] resolve-token request failed: {type(exc).__name__}: {exc}")
        return None
    if resp.status_code != 200:
        print(f"  [REF_ID] resolve-token returned {resp.status_code}: {resp.text[:300]}")
        return None
    try:
        body = resp.json()
    except ValueError:
        print(f"  [REF_ID] resolve-token returned non-JSON body: {resp.text[:300]}")
        return None
    new_ref_id = body.get("ref_id")
    if not isinstance(new_ref_id, str) or not new_ref_id:
        print(f"  [REF_ID] resolve-token response missing ref_id: {body}")
        return None
    return new_ref_id
