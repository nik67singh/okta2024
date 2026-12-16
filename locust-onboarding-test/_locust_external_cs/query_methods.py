
import json
import logging

import requests

from tdi_ai_testing.locust.stage_stats import StageStatsCollector

logger = logging.getLogger(__name__)

def stress_send_query(client: requests.Session, config: dict, query: dict, endpoint: str, spoofed_ip: str, metadata: dict) -> None:
    payload = {
        "message": query["query"],
        "metadata": metadata,
    }
    headers = {
        "Content-Type": "application/json",
        **({"X-Forwarded-For": spoofed_ip} if spoofed_ip else {}),
    }

    ip_part = f"  X-Forwarded-For={spoofed_ip}" if spoofed_ip else ""
    logger.info("REQUEST  POST %s%s  body=%s", endpoint, ip_part, json.dumps(payload))

    with client.post(
        endpoint,
        json=payload,
        headers=headers,
        catch_response=True,
        name=endpoint,
    ) as response:
        if response.status_code != 200:
            logger.warning(
                "RESPONSE [%d] %.3fs%s  body=%s",
                response.status_code,
                response.elapsed.total_seconds(),
                ip_part,
                response.text[:500],
            )
            response.failure(f"HTTP {response.status_code}: {response.text[:200]}")
            return

        try:
            body = response.json()
        except Exception:
            response.failure(f"Non-JSON response: {response.text[:200]}")
            return

        logger.info(
            "RESPONSE [%d] %.3fs%s  body=%s",
            response.status_code,
            response.elapsed.total_seconds(),
            ip_part,
            json.dumps(body)[:500],
        )

        messages = body.get("messages", [])
        text = " ".join(
            m if isinstance(m, str) else m.get("content", "") or m.get("text", "")
            for m in messages
        )
        text = text or body.get("response", "")

        if any(phrase in text.lower() for phrase in config["rate_limit_phrases"]):
            ip = f"  ip={spoofed_ip}" if spoofed_ip else ""
            logger.warning("RATE_LIMIT%s  text=%s", ip, text[:200])
            response.failure(f"Rate limit detected: {text[:200]}")
        else:
            response.success()

def rps_simple_send_query(client: requests.Session, config: dict, query: dict, collector: StageStatsCollector, metadata: dict) -> None:
    payload = {
        "message": query["query"],
        "metadata": metadata,
    }
    
    with client.post(
        config["endpoints"]["chat"],
        json=payload,
        headers={"Content-Type": "application/json"},
        catch_response=True,
        name=config["endpoints"]["chat"],
    ) as response:
        success = response.status_code == 200
        if not success:
            response.failure(f"HTTP {response.status_code}")
        else:
            response.success()

        collector.record(response.elapsed.total_seconds() * 1000, success)

def combined_send_query(client: requests.Session, config: dict, query: dict, logged: int, spoofed_ip: str, metadata: dict) -> None:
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
