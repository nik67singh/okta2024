"""
Orchestrates a multi-phase distributed load test against an agent's public endpoint.
Each ECS Fargate task gets its own ENI = its own IP address.

Why this exists alongside Locust: a Locust worker's many virtual users all share
that worker's single network identity, so Locust can only validate "does one IP get
throttled once it exceeds its own quota" — not "does each of many independent
visitors get its own correct quota". This tool's one-ECS-task-per-simulated-client 
design is the only way in this repo to exercise that second behavior.

FROZEN: no further tooling/infra investment is being made here. If usage doesn't
pick up and the per-IP rationale above doesn't prove valuable in practice, this system
is a near-term deprecation candidate in favor of consolidating all load testing onto
Locust.

Phases are pulled from the agent's Locust load_profile.yml 
(bot_tests/<agent>/locust/load_profile.yml)

Default phases:
    1 →  10 concurrent workers  (10 unique IPs, 5 min)
    2 →  50 concurrent workers  (50 unique IPs, 5 min)
    3 → 100 concurrent workers (100 unique IPs, 5 min)

Usage:
    PERFORMANCE_BASE_DIR=bot_tests/my_agent/performance/ \
    python tdi_ai_testing/performance/load_distributed.py \
        --agent    my_agent \
        --subnet   subnet-aaa111 subnet-bbb222 \
        --sg       sg-xxxxxxxxxxxx

    # Run only phase 1 first to validate setup
    python tdi_ai_testing/performance/load_distributed.py ... --phases 1
"""
import argparse
import json
from pathlib import Path
import sys
import time
import uuid
from concurrent.futures import ThreadPoolExecutor, as_completed

import boto3
import botocore.exceptions
import os

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import tdi_ai_testing.locust.auth as auth
from tdi_ai_testing.locust.config_loader import get_queries, load_profile
from tdi_ai_testing.locust.s3 import S3_QUERIES_KEY, save_queries

DEFAULT_PHASES = [
    {"name": "phase_1", "workers": 10,  "duration_s": 300},
    {"name": "phase_2", "workers": 50,  "duration_s": 300},
    {"name": "phase_3", "workers": 100, "duration_s": 300},
]

S3_REGION = "us-west-2"

# ---------------------------------------------------------------------------
# Query management
# ---------------------------------------------------------------------------

def _ensure_queries(config, agent_name) -> None:
    bucket = config["reporting"]["bucket"]
    queries = get_queries(config["queries_source"], agent_name)

    s3 = boto3.client("s3", region_name=S3_REGION)

    try:
        s3.head_object(Bucket=bucket, Key=S3_QUERIES_KEY)
        print(f"Note: queries already exist at s3://{bucket}/{S3_QUERIES_KEY} — workers will pull from there.")
    except botocore.exceptions.ClientError as e:
        if e.response["Error"]["Code"] == "404":
            save_queries(bucket, queries)
            print(f"Seeded {len(queries)} queries from config profile → s3://{bucket}/{S3_QUERIES_KEY}")
        else:
            raise


# ---------------------------------------------------------------------------
# Auth
# ---------------------------------------------------------------------------

def _ensure_fresh_cookie(config) -> None:
    """If this agent uses cookie auth, publish a fresh SESSION_COOKIE to Secrets
    Manager before launching any workers — the same master-only push Locust does
    (see ensure_fresh_session_cookie in tdi_ai_testing/locust/auth.py). Workers
    never log in themselves; they just read this cookie back out of Secrets
    Manager (see e.g. bot_tests/okta_one/performance/load_worker.py)."""
    if config["auth"]["method"] != "cookie":
        return
    secret_name = config["auth"]["secret_name"]
    print(f"Refreshing SESSION_COOKIE in Secrets Manager ({secret_name}) for workers to pull...")
    auth.auth_config = config["auth"]
    auth.ensure_fresh_session_cookie()
    print("SESSION_COOKIE refreshed.")


# ---------------------------------------------------------------------------
# Task launch helpers
# ---------------------------------------------------------------------------

def _launch_one(ecs, cluster, task_def, subnets, sg, endpoint, worker_id, run_id, duration_s, agent_name, bucket, request_interval_s):
    resp = ecs.run_task(
        cluster=cluster,
        taskDefinition=task_def,
        launchType="FARGATE",
        networkConfiguration={
            "awsvpcConfiguration": {
                "subnets": [subnets[worker_id % len(subnets)]],
                "securityGroups": [sg],
                "assignPublicIp": "ENABLED",
            }
        },
        overrides={
            "containerOverrides": [{
                "name": "load-worker",
                "command": ["worker/load_worker.py"],
                "environment": [
                    {"name": "AGENT_NAME",         "value": agent_name},
                    {"name": "ENDPOINT",           "value": endpoint},
                    {"name": "WORKER_ID",          "value": str(worker_id)},
                    {"name": "RUN_ID",             "value": run_id},
                    {"name": "PHASE_DURATION",     "value": str(duration_s)},
                    {"name": "S3_REPORT_BUCKET",   "value": bucket},
                    {"name": "REQUEST_INTERVAL_S", "value": request_interval_s},
                ],
            }]
        },
    )
    failures = resp.get("failures", [])
    if failures:
        raise RuntimeError(f"ECS launch failure for worker {worker_id}: {failures}")
    return resp["tasks"][0]["taskArn"]


def launch_phase(ecs, phase, cluster, task_def, subnets, sg, endpoint, run_id, agent_name, bucket, request_interval_s):
    n = phase["workers"]
    duration = phase["duration_s"]
    print(f"\n{'='*60}")
    print(f"  {phase['name'].upper()} — launching {n} workers ({duration}s each)")
    print(f"{'='*60}")

    task_arns = []
    errors = []

    with ThreadPoolExecutor(max_workers=20) as pool:
        futures = {
            pool.submit(_launch_one, ecs, cluster, task_def, subnets, sg,
                        endpoint, i, run_id, duration, agent_name, 
                        bucket, request_interval_s): i
            for i in range(n)
        }
        for fut in as_completed(futures):
            worker_id = futures[fut]
            try:
                arn = fut.result()
                task_arns.append(arn)
                print(f"  + worker {worker_id:03d} launched: {arn.split('/')[-1]}")
            except Exception as exc:
                errors.append((worker_id, str(exc)))
                print(f"  ! worker {worker_id:03d} FAILED: {exc}", file=sys.stderr)

    if errors:
        print(f"\n  WARNING: {len(errors)}/{n} workers failed to launch", file=sys.stderr)

    print(f"\n  {len(task_arns)} tasks running — waiting for completion ...")
    return task_arns


def wait_for_tasks(ecs, cluster, task_arns, poll_interval=30):
    pending = set(task_arns)
    while pending:
        # ECS describe_tasks accepts max 100 per call
        batch = list(pending)[:100]
        resp = ecs.describe_tasks(cluster=cluster, tasks=batch)
        for task in resp.get("tasks", []):
            if task["lastStatus"] in ("STOPPED", "DEPROVISIONING"):
                pending.discard(task["taskArn"])
        if pending:
            print(f"  ... {len(pending)} tasks still running", flush=True)
            time.sleep(poll_interval)
    print("  All tasks completed.")


# ---------------------------------------------------------------------------
# Result aggregation
# ---------------------------------------------------------------------------

def aggregate_results(run_id, s3_bucket, config):
    print(f"\n{'='*60}")
    print(f"  AGGREGATING RESULTS (run_id={run_id})")
    print(f"{'='*60}")

    s3 = boto3.client("s3", region_name=S3_REGION)
    paginator = s3.get_paginator("list_objects_v2")
    prefix = f"{config['ecs_distributed_only']['prefix']}/{run_id}/"

    worker_results = []
    for page in paginator.paginate(Bucket=s3_bucket, Prefix=prefix):
        for obj in page.get("Contents", []):
            if obj["Key"].endswith("summary.json"):
                continue
            body = s3.get_object(Bucket=s3_bucket, Key=obj["Key"])["Body"].read()
            worker_results.append(json.loads(body))

    if not worker_results:
        print("  No worker results found in S3.", file=sys.stderr)
        return

    total_reqs = sum(r["total_requests"] for r in worker_results)
    total_ok   = sum(r["successful"] for r in worker_results)
    avg_lat    = round(sum(r["avg_latency_s"] for r in worker_results) / len(worker_results), 3)
    all_lats   = [res["latency_s"] for r in worker_results for res in r.get("results", [])]
    all_lats.sort()
    p95 = all_lats[int(len(all_lats) * 0.95)] if all_lats else 0

    summary = {
        "run_id":         run_id,
        "workers":        len(worker_results),
        "total_requests": total_reqs,
        "successful":     total_ok,
        "failed":         total_reqs - total_ok,
        "success_rate":   round(total_ok / max(total_reqs, 1), 4),
        "avg_latency_s":  avg_lat,
        "p95_latency_s":  p95,
    }

    summary_key = f"{config['ecs_distributed_only']['prefix']}/{run_id}/summary.json"
    s3.put_object(
        Bucket=s3_bucket,
        Key=summary_key,
        Body=json.dumps(summary, indent=2),
        ContentType="application/json",
    )

    print(f"  Workers reporting : {summary['workers']}")
    print(f"  Total requests    : {summary['total_requests']}")
    print(f"  Success rate      : {summary['success_rate']*100:.1f}%")
    print(f"  Avg latency       : {summary['avg_latency_s']}s")
    print(f"  P95 latency       : {summary['p95_latency_s']}s")
    print(f"  Summary → s3://{s3_bucket}/{summary_key}")


# ---------------------------------------------------------------------------
# Entrypoint
# ---------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(description="Distributed load test via ECS Fargate")
    parser.add_argument("--endpoint",       default=None, help="Endpoint base URL (deprecated; prefer endpoint from config file)")
    parser.add_argument("--subnet",         nargs="+", required=True, help="Subnet IDs (list multiple for distribution)")
    parser.add_argument("--sg",             required=True, help="Security group ID")
    parser.add_argument("--s3-bucket",      default=None, help="S3 bucket for results (default: from config profile)")
    parser.add_argument("--phases",         nargs="+", type=int, default=None, help="Phase numbers to run (default: all phases)")
    parser.add_argument("--agent",          default=None, help="Agent name (default: external_cs)")
    args = parser.parse_args()

    agent_name = os.environ.get("AGENT_NAME", args.agent) or "external_cs"
    locust_base_dir = os.environ.get("LOCUST_BASE_DIR", f"bot_tests/{agent_name}/locust")
    config_path = os.environ.get("LOCUST_CONFIG_PATH", f"{locust_base_dir}/load_profile.yml")
    config = load_profile(config_path)

    _ensure_queries(config, agent_name)
    _ensure_fresh_cookie(config)

    if args.agent:
        all_phases = config["ecs_distributed_only"]["distributed_phases"]
        bucket = args.s3_bucket or config["reporting"]["bucket"]
    else:
        print(
            "WARNING: --agent not specified; using hardcoded defaults. "
            "This behaviour is deprecated — pass --agent <agent_name> to load parameters from the profile.",
            file=sys.stderr,
        )
        all_phases = DEFAULT_PHASES
        if not args.endpoint:
            raise ValueError("Endpoint argument is required if config is not specified")
        bucket = args.s3_bucket or "tdi-ai-test-report-sample"

    selected = args.phases or list(range(1, len(all_phases) + 1))
    invalid = [i for i in selected if i < 1 or i > len(all_phases)]
    if invalid:
        parser.error(f"--phases values out of range {invalid}: config has {len(all_phases)} phase(s)")
    phases = [all_phases[i - 1] for i in selected]

    endpoint = args.endpoint or config['agent']['host']

    ecs = boto3.client("ecs", region_name=S3_REGION)
    slug = f"{config['agent']['slug']}-" if config else 'cs-'
    run_id = f"{slug}stress-{uuid.uuid4().hex[:8]}"
    print(f"Run ID   : {run_id}")
    print(f"Agent    : {agent_name}")
    print(f"Phases   : {selected} ({[p['name'] for p in phases]})")

    if args.endpoint:
        print(f"Endpoint : {endpoint}")
    else:
        print(f"Endpoints:")
        for name, path in config.get("endpoints", {}).items():
            print(f"   {name}: {endpoint}{path}")

    cluster = f"tdi-load-test-{config['agent']['slug']}"

    for phase in phases:
        request_interval_s = str(phase.get("request_interval_s", 3))
        task_arns = launch_phase(
            ecs, phase, cluster, f"tdi-load-worker-{config['agent']['slug']}",
            args.subnet, args.sg, endpoint, run_id,
            agent_name, bucket, request_interval_s,
        )
        wait_for_tasks(ecs, cluster, task_arns)

    aggregate_results(run_id, bucket, config)


if __name__ == "__main__":
    main()
