"""
ECS Fargate worker for the Okta One agent.

API flow:
    1. POST /api/langgraph/threads                          → get thread_id (201)
    2. POST /api/langgraph/threads/{thread_id}/runs/stream  → SSE stream, parse final_answer

Environment variables (in addition to those in load_worker_base):
    TEST_USER_EMAIL     }
    TEST_USER_PASSWORD  } credentials for headless cookie auth
"""
import json
import os
import time

import aiohttp

os.environ.setdefault("AGENT_NAME", "okta_one")

from tdi_ai_testing.locust import auth
from tdi_ai_testing.performance.load_worker_base import CONFIG, ENDPOINT, RUN_ID, WORKER_ID, main

auth.auth_config = CONFIG["auth"]
_SESSION_COOKIE = auth._get_cached_cookie()
_COOKIE_NAME    = auth.auth_config["cookie_name"]

_HOST        = ENDPOINT.rstrip('/')
_THREADS_URL = f"{_HOST}{CONFIG['endpoints']['thread']}"
_STREAM_PATH = CONFIG["endpoints"]["stream"]


async def _parse_sse(response: aiohttp.ClientResponse) -> dict:
    last_data: dict = {}
    async for raw_line in response.content:
        line = raw_line.decode().strip()
        if line.startswith("event: done"):
            break
        if not line.startswith("data: "):
            continue
        try:
            data = json.loads(line[6:])
            if isinstance(data, dict):
                last_data = data
        except (json.JSONDecodeError, TypeError):
            continue
    return last_data


async def send_chat(session: aiohttp.ClientSession, query: str, query_id: int) -> dict:
    headers = {
        "accept": "application/json",
        "content-type": "application/json",
    }
    cookies = {
        _COOKIE_NAME: _SESSION_COOKIE
    }

    start = time.monotonic()

    try:
        async with session.post(_THREADS_URL, json={}, headers=headers, cookies=cookies) as create_resp:
            if create_resp.status != 201:
                return {
                    "endpoints":  [ _THREADS_URL ],
                    "query_id":  query_id,
                    "status":    create_resp.status,
                    "latency_s": round(time.monotonic() - start, 3),
                    "success":   False,
                }
            thread_id = (await create_resp.json()).get("thread_id")

        stream_url = f"{_HOST}{_STREAM_PATH.format(thread_id=thread_id)}"
        payload = {
            "message":  query,
            "metadata": {"worker_id": WORKER_ID, "query_id": query_id, "run_id": RUN_ID},
        }

        async with session.post(
            stream_url,
            json=payload,
            headers=headers,
            timeout=aiohttp.ClientTimeout(total=120),
            cookies=cookies,
        ) as msg_resp:
            if msg_resp.status != 200:
                return {
                    "endpoints":  [ stream_url ],
                    "query_id":  query_id,
                    "status":    msg_resp.status,
                    "latency_s": round(time.monotonic() - start, 3),
                    "success":   False,
                }

            last_data    = await _parse_sse(msg_resp)
            final_answer = last_data.get("final_answer", "")
            return {
                "endpoints":  [ _THREADS_URL, stream_url ],
                "query_id":  query_id,
                "status":    msg_resp.status,
                "latency_s": round(time.monotonic() - start, 3),
                "success":   bool(final_answer) and len(final_answer) >= 10,
            }

    except Exception as exc:
        return {
            "endpoints":  [ _THREADS_URL, f"{_HOST}{_STREAM_PATH}" ],
            "query_id":  query_id,
            "status":    0,
            "latency_s": round(time.monotonic() - start, 3),
            "success":   False,
            "error":     str(exc),
        }


if __name__ == "__main__":
    main(send_chat)
