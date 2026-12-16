"""
ECS Fargate worker for the External CS agent.
"""
import time

import aiohttp

from tdi_ai_testing.performance.load_worker_base import CONFIG, ENDPOINT, RUN_ID, WORKER_ID, main

CHAT_URL = f"{ENDPOINT.rstrip('/')}{CONFIG['endpoints']['chat']}"


async def send_chat(session: aiohttp.ClientSession, query: str, query_id: int) -> dict:
    payload = {
        "message": query,
        "metadata": {"worker_id": WORKER_ID, "query_id": query_id, "run_id": RUN_ID},
    }
    start = time.monotonic()
    try:
        async with session.post(
            CHAT_URL,
            json=payload,
            headers={"Content-Type": "application/json"},
            timeout=aiohttp.ClientTimeout(total=30),
        ) as resp:
            await resp.text()
            return {
                "endpoints": [ CHAT_URL ],
                "query_id": query_id,
                "status":   resp.status,
                "latency_s": round(time.monotonic() - start, 3),
                "success":  resp.status == 200,
            }
    except Exception as exc:
        return {
            "endpoints": [ CHAT_URL ],
            "query_id": query_id,
            "status":   0,
            "latency_s": round(time.monotonic() - start, 3),
            "success":  False,
            "error":    str(exc),
        }


if __name__ == "__main__":
    main(send_chat)
