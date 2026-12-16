
import json
import logging

import requests

logger = logging.getLogger(__name__)

def send_query(client: requests.Session, config: dict, query: dict, logged: int, spoofed_ip: str, metadata: dict) -> None:
    payload = {
        "message": query["query"],
        "metadata": metadata,
    }
    headers = {
        "Content-Type": "application/json",
        **({"X-Forwarded-For": spoofed_ip} if spoofed_ip else {}),
    }
    ip_part = f"  X-Forwarded-For={spoofed_ip}" if spoofed_ip else ""

    with client.post(
        config["endpoints"]["chat"],
        json=payload,
        headers=headers,
        catch_response=True,
        name=config["endpoints"]["chat"],
    ) as response:
        is_error = response.status_code not in (200, 503, 504)
        if logged < 2 or is_error:
            logger.info("REQUEST  POST %s%s  body=%s", config["endpoints"]["chat"], ip_part, json.dumps(payload)[:200])
            logger.info(
                "RESPONSE [%d] %.0fms%s  body=%s",
                response.status_code,
                response.elapsed.total_seconds() * 1000,
                ip_part,
                response.text[:500],
            )

        if response.status_code == 200:
            response.success()
        else:
            response.failure(f"HTTP {response.status_code}")
            response.request_meta["name"] = f"{config["endpoints"]["chat"]} [{response.status_code}]"
