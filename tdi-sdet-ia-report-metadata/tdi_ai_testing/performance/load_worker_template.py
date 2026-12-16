# Fill out send_chat to run ECS Fargate distributed load testing.

# send_chat must always return a dict of the following shape:
# {
#   "endpoints": [ <endpoints involved> ],
#   "query_id":  query_id,
#   "status":    <response name>.status,
#   "latency_s": round(time.monotonic() - start, 3),
#   "success":   True/False,
#   "error":     <optional: error description on failure>,
# }

# Example request:
# async with session.post(
#     url,
#     json=payload,
#     headers=headers,
#     timeout=aiohttp.ClientTimeout(total=120),
#     cookies=cookies,
# ) as msg_resp:
#     if msg_resp.status != 200:
#         return {
#             "endpoints": [ url ],
#             "query_id":  query_id,
#             "status":    msg_resp.status,
#             "latency_s": round(time.monotonic() - start, 3),
#             "success":   False,
#         }
#
#     return {
#         "endpoints":  [ url ],
#         "query_id":  query_id,
#         "status":    msg_resp.status,
#         "latency_s": round(time.monotonic() - start, 3),
#         "success":   True,
#     }

# REMINDER: The host, agent slug, etc. are determined by the LOCUST load profile.
# Run the following for more instructions:
#   tdi-load-distributed run help

# If anything is needed from the load profile, use the CONFIG variable.

# For authentication:
#
# from tdi_ai_testing.locust import auth
# from tdi_ai_testing.performance.load_worker_base import CONFIG, ENDPOINT, RUN_ID, WORKER_ID, main
#
# auth.auth_config = CONFIG["auth"]
# _SESSION_COOKIE = auth._get_cached_cookie()
# _COOKIE_NAME    = auth.auth_config["cookie_name"]
#
# Then add { _COOKIE_NAME: _SESSION_COOKIE } to the cookies for each request.


import os
import time

import aiohttp

os.environ.setdefault("AGENT_NAME", "agent name in snake_case, i.e. okta_one")

from tdi_ai_testing.performance.load_worker_base import CONFIG, ENDPOINT, RUN_ID, WORKER_ID, main

_HOST = ENDPOINT.rstrip('/')


async def send_chat(session: aiohttp.ClientSession, query: str, query_id: int) -> dict:
    start = time.monotonic()
    payload = {
        "message":  query,
        "metadata": {"worker_id": WORKER_ID, "query_id": query_id, "run_id": RUN_ID},
    }
    ...


if __name__ == "__main__":
    main(send_chat)
