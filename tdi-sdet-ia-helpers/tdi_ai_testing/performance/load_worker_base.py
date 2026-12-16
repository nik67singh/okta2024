"""
Common ECS Fargate worker logic shared across all agents.

Handles env variable loading, query fetching, the run loop, and S3 result upload.
Each agent's load_worker.py defines a send_fn coroutine and calls main(send_fn).

send_fn signature: async (session: aiohttp.ClientSession, query: str, query_id: int) -> dict
    Returned dict must include: endpoints, query_id, status (int), latency_s (float), success (bool).

See load_distributed.py's module docstring for why this system is kept alongside
Locust (genuine per-client source IPs, one per ECS task) and its current status:
FROZEN, and a near-term deprecation candidate if that rationale
doesn't prove valuable given how rarely these runs are used.
"""
import asyncio
import json
import os
import time

import aiohttp
import boto3

from tdi_ai_testing.locust.config_loader import get_queries, load_profile
from tdi_ai_testing.locust.s3 import load_queries

ENDPOINT         = os.environ.get("ENDPOINT", "v1/chat/wait")
WORKER_ID        = int(os.environ.get("WORKER_ID", "0"))
RUN_ID           = os.environ.get("RUN_ID", "unknown")
PHASE_DURATION   = int(os.environ.get("PHASE_DURATION", "300"))
S3_BUCKET        = os.environ.get("S3_REPORT_BUCKET", "tdi-ai-test-report-sample")
REQUEST_INTERVAL = float(os.environ.get("REQUEST_INTERVAL_S", "3"))
AGENT_NAME       = os.environ.get("AGENT_NAME", "external_cs")

_locust_base_dir = os.environ.get("LOCUST_BASE_DIR", f"bot_tests/{AGENT_NAME}/locust")
_config_path = os.environ.get("LOCUST_CONFIG_PATH", f"{_locust_base_dir}/load_profile.yml")
CONFIG = load_profile(_config_path)


def _load_queries() -> list[str]:
    queries = load_queries(
        CONFIG["reporting"]["bucket"],
        get_queries(CONFIG["queries_source"], AGENT_NAME),
    )
    return [item["query"] if isinstance(item, dict) else item for item in queries]


TEST_QUERIES = _load_queries()


async def run_worker(send_fn) -> list[dict]:
    results = []
    deadline = time.monotonic() + PHASE_DURATION
    query_idx = 0

    async with aiohttp.ClientSession() as session:
        while time.monotonic() < deadline:
            query = TEST_QUERIES[query_idx % len(TEST_QUERIES)]
            result = await send_fn(session, query, query_idx)
            results.append(result)
            print(
                f"worker={WORKER_ID:03d} endpoints={result['endpoints']} q={query_idx} "
                f"status={result['status']} latency={result['latency_s']}s ",
                flush=True,
            )
            query_idx += 1
            await asyncio.sleep(REQUEST_INTERVAL)

    return results


def upload_results(results: list[dict]) -> None:
    total = len(results)
    successful = sum(1 for r in results if r["success"])
    avg_latency = round(sum(r["latency_s"] for r in results) / max(total, 1), 3)

    payload = {
        "worker_id":       WORKER_ID,
        "run_id":          RUN_ID,
        "phase_duration_s": PHASE_DURATION,
        "total_requests":  total,
        "successful":      successful,
        "failed":          total - successful,
        "success_rate":    round(successful / max(total, 1), 4),
        "avg_latency_s":   avg_latency,
        "results":         results,
    }

    s3 = boto3.client("s3", region_name=os.environ.get("AWS_REGION", "us-west-2"))
    key = f"{CONFIG['ecs_distributed_only']['prefix']}/{RUN_ID}/worker_{WORKER_ID:03d}.json"
    s3.put_object(Bucket=S3_BUCKET, Key=key, Body=json.dumps(payload), ContentType="application/json")
    print(f"worker={WORKER_ID:03d} uploaded → s3://{S3_BUCKET}/{key}", flush=True)


def main(send_fn) -> None:
    print(f"worker={WORKER_ID:03d} starting | duration={PHASE_DURATION}s", flush=True)
    results = asyncio.run(run_worker(send_fn))
    upload_results(results)
    print(f"worker={WORKER_ID:03d} done | total={len(results)}", flush=True)
