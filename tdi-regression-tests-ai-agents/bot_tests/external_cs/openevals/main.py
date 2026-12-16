"""Agent invocation for the External CS bot.

Provides two interfaces:
  - call_external_cs(question) → AgentResponse  (new, async, used by fixtures)
  - qa_assistant(inputs)       → dict           (legacy, sync, used by LangSmith evaluate())
"""

import asyncio
import os
import logging
import random

import aiohttp

from tdi_ai_testing.types import AgentResponse

logging.basicConfig(level=logging.INFO, format="%(levelname)s  %(message)s")
logger = logging.getLogger(__name__)

BASE_URL = os.getenv("SMOKE_TEST_BASE_URL", "https://ai-agents.dev.agents.okta.com/api")
_NO_ANSWER_PREFIX = "NO ANSWER RETURNED"

_AUTH_COOKIES: dict[str, str] = {}


def set_auth_cookies(cookies: dict[str, str]) -> None:
    """Set session cookies for authenticated agent calls (called once by conftest)."""
    global _AUTH_COOKIES
    _AUTH_COOKIES = cookies


# Transient gateway statuses worth retrying. The API Gateway fronting the agent
# has a ~29s integration timeout, so longer answers occasionally come back as
# `{"message":"Endpoint request timed out"}` (HTTP 504) or 503; a retry usually wins.
_RETRY_STATUSES = {502, 503, 504}
_MAX_ATTEMPTS = 3


async def call_external_cs(question: str) -> AgentResponse:
    """Call the External CS bot's /v1/chat/wait endpoint and return a typed AgentResponse.

    Retries on transient gateway errors (502/503/504 and connection/timeout errors)
    with a short backoff: the ~29s API Gateway timeout makes longer answers
    intermittently fail with HTTP 504, and a retry typically succeeds.
    """
    url = f"{BASE_URL}/v1/chat/wait"

    headers: dict[str, str] = {}
    if os.getenv("EVAL_SPOOF_IP", "").lower() == "true":
        headers["X-Forwarded-For"] = f"10.0.{random.randint(1, 254)}.{random.randint(1, 254)}"

    status = 0
    raw_text = ""
    body: dict = {}
    for attempt in range(1, _MAX_ATTEMPTS + 1):
        logger.info("POST %s (attempt %d/%d) | question: %s", url, attempt, _MAX_ATTEMPTS, question[:80])
        jar = aiohttp.CookieJar(unsafe=True)
        async with aiohttp.ClientSession(cookie_jar=jar, headers=headers) as session:
            if _AUTH_COOKIES:
                for name, value in _AUTH_COOKIES.items():
                    session.cookie_jar.update_cookies({name: value})
            try:
                async with session.post(
                    url,
                    json={"message": question},
                    timeout=aiohttp.ClientTimeout(total=300),
                ) as resp:
                    status = resp.status
                    raw_text = await resp.text()
                    try:
                        body = await resp.json(content_type=None)
                    except Exception:
                        logger.debug("Non-JSON response (status=%d): %s", status, raw_text[:200])
                        body = {}
            except (aiohttp.ClientError, asyncio.TimeoutError) as exc:
                logger.warning("Request error on attempt %d/%d: %s", attempt, _MAX_ATTEMPTS, exc)
                status, raw_text, body = 0, f"{type(exc).__name__}: {exc}", {}

        if status not in _RETRY_STATUSES and status != 0:
            break  # success or a non-retryable response
        if attempt < _MAX_ATTEMPTS:
            logger.warning("Transient response (status=%s); retrying after backoff", status)
            await asyncio.sleep(2 * attempt)

    messages = body.get("messages", [])
    text = messages[-1] if messages else ""

    if not text:
        body_preview = (raw_text or "(empty body)")[:300]
        text = f"{_NO_ANSWER_PREFIX} — HTTP {status}, no answer after {_MAX_ATTEMPTS} attempt(s). Body: {body_preview}"

    return AgentResponse(text=str(text), status=status, raw=body)


def qa_assistant(inputs: dict) -> dict:
    """Legacy sync wrapper for LangSmith evaluate() compatibility."""
    try:
        response = asyncio.run(call_external_cs(inputs["question"]))
        return {"answer": response.text}
    except Exception as exc:
        error_detail = f"{type(exc).__name__}: {exc}"
        logger.warning("Bot call failed: %s", error_detail)
        return {"answer": f"{_NO_ANSWER_PREFIX} — {error_detail}"}
