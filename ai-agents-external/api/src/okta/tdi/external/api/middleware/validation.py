import asyncio

import aiohttp
from fastapi import Request
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import Response

from okta.tdi.external.common.env import Env
from okta.tdi.external.common.http import AgentHeaders
from okta.tdi.external.common.utils import logger, safe_len

log = logger(__name__)

EXCLUDED_PATHS = {
    "/healthz",
    "/readyz",
    "/metrics",
    "/metrics/",
    "/v1/auth/start",
    "/v1/auth/start/callback",
    "/v1/auth/sf-session",
}


async def _call_validate(cookie_name: str, cookie_value: str) -> tuple[int, dict | None]:
    url = f"{Env.current().idgw_server_url}/v1/validate"
    async with aiohttp.ClientSession() as session:
        async with session.post(
            url,
            headers={"Cookie": f"{cookie_name}={cookie_value}"},
        ) as response:
            body = await response.json()
            return response.status, body


async def _validate_with_retry(
    cookie_name: str, cookie_value: str, max_retries: int = 3, delay: int = 1
) -> tuple[int, dict | None]:
    for attempt in range(1, max_retries + 1):
        try:
            status_code, body = await _call_validate(cookie_name, cookie_value)

            if status_code == 200:
                return status_code, body

            if status_code == 401:
                return status_code, body

            # 5xx — retry
            log.warning(
                "idgw /validate returned %d on attempt %d/%d: %s",
                status_code, attempt, max_retries, body,
            )
        except (aiohttp.ClientError, asyncio.TimeoutError) as e:
            log.warning(
                "idgw /validate connection error on attempt %d/%d: %s",
                attempt, max_retries, e,
            )

        if attempt < max_retries:
            await asyncio.sleep(delay)

    return 500, None


async def _inject_identity_ref_id(request: Request, ref_id: str | None) -> None:
    # all headers here must be bytes and lowercase
    is_authenticated = safe_len(ref_id) > 0
    excluded_headers = [AgentHeaders.IDENTITY_REF_ID.lower_encoded()]
    headers = dict([(k, v) for k, v in request.scope["headers"] if k not in excluded_headers])
    headers[AgentHeaders.IS_AUTHENTICATED.lower_encoded()] = b"true" if is_authenticated else b"false"
    if is_authenticated:
        headers[AgentHeaders.IDENTITY_REF_ID.lower_encoded()] = ref_id.encode("utf-8")
    request.scope["headers"] = [(k, v) for k, v in headers.items()]


class MockAuthenticatedUserMiddleware(BaseHTTPMiddleware):

    async def dispatch(self, request: Request, call_next) -> Response:
        await _inject_identity_ref_id(request, "mock-ref-id")
        return await call_next(request)


class SessionCookieMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next) -> Response:
        if request.url.path in EXCLUDED_PATHS:
            return await call_next(request)

        log.info("starting session cookie middleware")

        # If sf_session cookie is present but blank the Salesforce user has logged out.
        # Treat the request as unauthenticated regardless of the Okta session cookie.
        sf_session_cookie = request.cookies.get("sf_session")
        log.info("sf_session cookie: %r (present=%s)", sf_session_cookie, sf_session_cookie is not None)
        if sf_session_cookie is not None and not sf_session_cookie.strip():
            log.info("sf_session cookie is blank, forcing is_authenticated=False")
            await _inject_identity_ref_id(request, None)
            return await call_next(request)

        cookie_name = Env.current().session_cookie_name
        cookie_value = request.cookies.get(cookie_name)

        # unauthenticated user flow
        if not cookie_value:
            await _inject_identity_ref_id(request, None)
            return await call_next(request)

        # authenticated user flow
        status_code, body = await _validate_with_retry(cookie_name, cookie_value)

        if status_code == 200:
            ref_id = body.get("ref_id")
            log.info("Okta session valid, ref_id present=%s, sf_session=%r, injecting is_authenticated=%s",
                     ref_id is not None, sf_session_cookie, ref_id is not None)
            await _inject_identity_ref_id(request, ref_id)
            return await call_next(request)

        if status_code == 401:
            detail = body.get("detail", "unknown") if body else "unknown"
            log.warning("Session cookie validation returned 401 (%s), injecting is_authenticated=False", detail)
            await _inject_identity_ref_id(request, None)
            return await call_next(request)

        # 500 — idgw unreachable or returning server errors after retries
        log.warning("idgw /validate unavailable after retries, injecting is_authenticated=False")
        await _inject_identity_ref_id(request, None)
        return await call_next(request)
