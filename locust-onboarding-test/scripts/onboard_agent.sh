#!/usr/bin/env bash
# Scaffold a new _locust_<name>/ sample dir following the conventions already
# shared by _locust_external_cs (no auth) and _locust_okta_one (cookie auth),
# instead of hand-copying one of them and re-syncing fields by hand.
#
# Usage: scripts/onboard_agent.sh <name> <none|cookie>
#   e.g. scripts/onboard_agent.sh hr_bot none
#        scripts/onboard_agent.sh payroll_bot cookie
#
# This only scaffolds the mechanical, always-true-across-bots parts (shared
# stage/worker/infra blocks, the auth-method-specific request shape). It does
# NOT invent your real host, endpoints, or secret names — those come out as
# clearly marked TODOs for you to fill in, then validate with `tdi-locust
# validate` before switching to it with scripts/switch_agent.sh.

set -euo pipefail
cd "$(dirname "$0")/.."

if [ $# -ne 2 ]; then
    echo "Usage: $0 <name> <none|cookie>" >&2
    exit 1
fi

name="$1"
auth_method="$2"

if [[ ! "$name" =~ ^[a-z][a-z0-9_]*$ ]]; then
    echo "❌ Name must be lowercase, start with a letter, and use only letters/digits/underscores (e.g. hr_bot)" >&2
    exit 1
fi

if [ "$auth_method" != "none" ] && [ "$auth_method" != "cookie" ]; then
    echo "❌ Auth method must be 'none' or 'cookie'" >&2
    exit 1
fi

target_dir="_locust_${name}"
slug="${name//_/-}"

if [ -e "$target_dir" ]; then
    echo "❌ $target_dir already exists — pick a different name or remove it first" >&2
    exit 1
fi

mkdir -p "$target_dir/testdata"

# ---- load_profile.yml ----------------------------------------------------
if [ "$auth_method" = "none" ]; then
    endpoints_block='endpoints:
  chat: /TODO/your-endpoint'
    auth_block='auth:
  method: none'
    worker_expected=4
    worker_max_total=600
    worker_replicas=4
else
    endpoints_block='endpoints:
  thread: /TODO/threads
  stream: /TODO/threads/{thread_id}/runs/stream'
    auth_block="auth:
  method: cookie
  secret_name: TODO_${name}_UAT_Credentials   # AWS Secrets Manager container
  cookie_name: TODO_session                    # cookie key inside that secret
  auth_base_url: https://TODO.oktapreview.com  # org that issues the session
  login_url: https://TODO/api/auth/login"
    # okta_one (the only cookie-auth reference today) runs at 8/1200/8 for its
    # expected internal load. Default to external_cs's smaller 4/600/4 and
    # size up only once real load expectations for this bot are known.
    worker_expected=4
    worker_max_total=600
    worker_replicas=4
fi

cat > "$target_dir/load_profile.yml" <<EOF
agent:
  slug: ${slug}
  host: https://TODO.example.okta.com/api   # TODO: real base host for dev
  default_endpoint: ${auth_method:+$([ "$auth_method" = cookie ] && echo /TODO/threads || echo /TODO/your-endpoint)}
  query_methods: query_methods.py
${endpoints_block}
environments:
  - name: dev
    host: https://TODO.example.okta.com/api   # TODO: fill in real per-env hosts
$([ "$auth_method" = "cookie" ] && echo "    secret: TODO_${name}_DEV_Credentials
    login_url: https://TODO.example.okta.com/api/auth/login")
${auth_block}
test_mode: rps
locust_file: locust_combined.py
queries_source: testdata/load_queries.json
rps_stages:
  - target_rps: 0.5
    ramp_seconds: 10
    hold_seconds: 180
  - target_rps: 1
    ramp_seconds: 15
    hold_seconds: 180
  - target_rps: 5
    ramp_seconds: 30
    hold_seconds: 120
  - target_rps: 10
    ramp_seconds: 30
    hold_seconds: 120
  - target_rps: 15
    ramp_seconds: 20
    hold_seconds: 60
  - target_rps: 20
    ramp_seconds: 20
    hold_seconds: 60
stress_stages:
  - duration: 120
    users: 1
    spawn_rate: 1
  - duration: 300
    users: 5
    spawn_rate: 2
  - duration: 600
    users: 10
    spawn_rate: 2
  - duration: 1200
    users: 100
    spawn_rate: 10
  - duration: 2100
    users: 500
    spawn_rate: 20
rps_simple_stages:
  - rps: 1
    duration: 10
  - rps: 5
    duration: 10
  - rps: 10
    duration: 10
  - rps: 20
    duration: 10
  - rps: 30
    duration: 10
  - rps: 50
    duration: 15
  - rps: 75
    duration: 15
  - rps: 100
    duration: 15
distributed_phases:
  - name: warmup
    workers: 10
    duration_s: 300
  - name: moderate
    workers: 50
    duration_s: 300
  - name: peak
    workers: 100
    duration_s: 300
think_time:
  min_seconds: 2
  max_seconds: 5
ip_spoofing:
  spoof: true
  address:
    network_1: 222
    network_2: 2
    network_3_min: 0
    network_3_max: 255
    host_min: 1
    host_max: 254
worker_pool:
  expected_workers: ${worker_expected}
  pool_multiplier: 30
  max_users_per_worker: 150
  max_total_users: ${worker_max_total}
rate_limit_phrases:
  - "reached the daily limit"
  - "sign in to your account"
  - "unlock more requests"
  - "rate limit"
  - "too many requests"
  - "quota exceeded"
distributed:
  worker_replicas: ${worker_replicas}
  external_ports:
    web_ui: 8089
    worker_communication: 5557
  healthcheck:
    interval: 10
    timeout: 5
    retries: 3
infrastructure:
  cpu:
    master: 1024
    worker: 512
  memory:
    master: 2048
    worker: 1024
  oidc_secret_name: "TODO_ODIC_TDI_Locust_$(python3 -c "print('${name}'.title().replace('_',''))")Bot_RITMxxxxxxx"  # TODO: real ServiceNow RITM
reporting:
  bucket: tdi-test-locust-reports-${name}
  prefixes:
    combined: combined-tests
    rps_simple: rps-throughput-tests
    stress: stress-tests
    load_distributed: load-tests
EOF

# ---- query_methods.py -----------------------------------------------------
if [ "$auth_method" = "none" ]; then
    cat > "$target_dir/query_methods.py" <<'EOF'
# Starting point for a no-auth agent, modeled on _locust_external_cs's
# combined_send_query — a single synchronous POST/response, no session state.
# Adjust the payload/response shape to match this agent's real API.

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
    with client.post(
        endpoint,
        json=payload,
        headers=headers,
        catch_response=True,
        name=endpoint,
    ) as response:
        if response.status_code != 200:
            response.failure(f"HTTP {response.status_code}: {response.text[:200]}")
            return

        try:
            body = response.json()
        except Exception:
            response.failure(f"Non-JSON response: {response.text[:200]}")
            return

        text = body.get("response", "") or " ".join(
            m if isinstance(m, str) else m.get("content", "") or m.get("text", "")
            for m in body.get("messages", [])
        )
        if any(phrase in text.lower() for phrase in config["rate_limit_phrases"]):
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
    with client.post(
        config["endpoints"]["chat"],
        json=payload,
        headers=headers,
        catch_response=True,
        name=config["endpoints"]["chat"],
    ) as response:
        if response.status_code == 200:
            response.success()
        else:
            response.failure(f"HTTP {response.status_code}")
            response.request_meta["name"] = f"{config['endpoints']['chat']} [{response.status_code}]"
EOF
else
    cat > "$target_dir/query_methods.py" <<'EOF'
# Starting point for a cookie-auth agent, modeled on _locust_okta_one's
# create-thread-then-SSE-stream flow. The auth cookie itself is handled by the
# framework (tdi_ai_testing.locust.locust_user.AuthenticatedUser) before this
# module ever runs — `client` already carries it.
#
# This keeps the create+stream+parse mechanics (genuinely hard to redo) but
# drops okta_one's TTFT custom metrics and success-sampling. See
# _locust_okta_one/query_methods.py for that fuller reference if you need it.

import json
import logging

import requests

from tdi_ai_testing.locust.stage_stats import StageStatsCollector

logger = logging.getLogger(__name__)


def _extract_answer(data: dict) -> str | None:
    """Pull the assistant answer out of one SSE frame. Adjust to this agent's
    real frame shape — this default tries a top-level `final_answer` string,
    then the last assistant message in a `messages` list."""
    fa = data.get("final_answer")
    if isinstance(fa, str) and fa.strip():
        return fa
    msgs = data.get("messages")
    if isinstance(msgs, list):
        for m in reversed(msgs):
            if (isinstance(m, dict)
                    and m.get("type") in ("ai", "assistant")
                    and isinstance(m.get("content"), str)
                    and m["content"].strip()):
                return m["content"]
    return None


def _parse_sse_stream(response: requests.Response) -> str | None:
    """Drain the SSE stream and return the assistant answer, or None if the
    stream only ever carried thinking/UI/state frames."""
    answer: str | None = None
    for raw in response.iter_lines(decode_unicode=True):
        if not raw:
            continue
        line = raw.strip()
        if line.startswith("event:"):
            if "done" in line:
                break
            continue
        if not line.startswith("data: "):
            continue
        payload = line[6:]
        if payload.strip() in ("[DONE]", ""):
            continue
        try:
            data = json.loads(payload)
        except (json.JSONDecodeError, TypeError):
            continue
        if isinstance(data, dict):
            cand = _extract_answer(data)
            if cand:
                answer = cand
    return answer


def _create_thread(client: requests.Session, config: dict, headers: dict) -> str | None:
    with client.post(
        config["endpoints"]["thread"],
        json={},
        headers=headers,
        catch_response=True,
        name=config["endpoints"]["thread"],
    ) as response:
        if response.status_code != 201:
            response.failure(f"HTTP {response.status_code}: {response.text[:200]}")
            return None
        thread_id = response.json().get("thread_id")
        if not thread_id:
            response.failure("thread_id missing from 201 response")
            return None
        response.success()
        return thread_id


def stress_send_query(client: requests.Session, config: dict, query: dict, _endpoint: str, spoofed_ip: str, metadata: dict) -> None:
    headers = {
        "accept": "application/json",
        "content-type": "application/json",
        **({"X-Forwarded-For": spoofed_ip} if spoofed_ip else {}),
    }
    thread_id = _create_thread(client, config, headers)
    if not thread_id:
        return

    payload = {"message": query["query"], "metadata": metadata}
    with client.post(
        config["endpoints"]["stream"].format(thread_id=thread_id),
        json=payload,
        headers=headers,
        stream=True,
        catch_response=True,
        name=config["endpoints"]["stream"],
        timeout=120,
    ) as response:
        if response.status_code != 200:
            response.failure(f"HTTP {response.status_code}")
            return
        answer = _parse_sse_stream(response)
        if not answer:
            response.request_meta["name"] = f"{config['endpoints']['stream']} [deferred]"
            response.success()
            return
        if len(answer) < 10:
            response.failure("Empty or too short response")
            return
        if any(phrase in answer.lower() for phrase in config["rate_limit_phrases"]):
            response.failure(f"Rate limit detected: {answer[:200]}")
        else:
            response.success()


def rps_simple_send_query(client: requests.Session, config: dict, query: dict, collector: StageStatsCollector, metadata: dict) -> None:
    headers = {"accept": "application/json", "content-type": "application/json"}

    with client.post(
        config["endpoints"]["thread"],
        json={},
        headers=headers,
        catch_response=True,
        name=config["endpoints"]["thread"],
    ) as create_response:
        success = create_response.status_code == 201
        thread_id = None
        if success:
            thread_id = create_response.json().get("thread_id")
            success = bool(thread_id)
        if success:
            create_response.success()
        else:
            create_response.failure(f"HTTP {create_response.status_code}")
        collector.record(create_response.elapsed.total_seconds() * 1000, success)

    if not success:
        return

    payload = {"message": query["query"], "metadata": metadata}
    with client.post(
        config["endpoints"]["stream"].format(thread_id=thread_id),
        json=payload,
        headers=headers,
        stream=True,
        catch_response=True,
        name=config["endpoints"]["stream"],
        timeout=120,
    ) as message_response:
        success = message_response.status_code == 200
        if success:
            message_response.success()
        else:
            message_response.failure(f"HTTP {message_response.status_code}")
        collector.record(message_response.elapsed.total_seconds() * 1000, success)


def combined_send_query(client: requests.Session, config: dict, query: dict, logged: int, spoofed_ip: str, metadata: dict) -> None:
    headers = {
        "accept": "application/json",
        "content-type": "application/json",
        **({"X-Forwarded-For": spoofed_ip} if spoofed_ip else {}),
    }
    thread_id = _create_thread(client, config, headers)
    if not thread_id:
        return

    payload = {"message": query["query"], "metadata": metadata}
    with client.post(
        config["endpoints"]["stream"].format(thread_id=thread_id),
        json=payload,
        headers=headers,
        stream=True,
        catch_response=True,
        name=config["endpoints"]["stream"],
        timeout=120,
    ) as response:
        if response.status_code != 200:
            response.failure(f"HTTP {response.status_code}")
            response.request_meta["name"] = f"{config['endpoints']['stream']} [{response.status_code}]"
            return

        answer = _parse_sse_stream(response)
        if not answer:
            response.request_meta["name"] = f"{config['endpoints']['stream']} [deferred]"
            response.success()
            return
        if len(answer) < 10:
            response.failure("Empty or too short response")
            response.request_meta["name"] = f"{config['endpoints']['stream']} [empty]"
            return
        if any(phrase in answer.lower() for phrase in config["rate_limit_phrases"]):
            response.failure(f"Rate limit detected: {answer[:200]}")
            response.request_meta["name"] = f"{config['endpoints']['stream']} [rate_limit]"
            return
        response.success()
EOF
fi

# ---- testdata/load_queries.json -------------------------------------------
cat > "$target_dir/testdata/load_queries.json" <<'EOF'
[
  {"query": "TODO: replace with a real question this agent should answer"},
  {"query": "TODO: replace with a real question this agent should answer"},
  {"query": "TODO: replace with a real question this agent should answer"}
]
EOF

echo "✅ Scaffolded ${target_dir}/ (slug: ${slug}, auth: ${auth_method})"
echo
echo "Still TODO before this is real:"
echo "  1. Fill in agent.host / environments[].host and the real endpoint paths"
if [ "$auth_method" = "cookie" ]; then
    echo "  2. Fill in auth.secret_name / cookie_name / auth_base_url / login_url"
    echo "     and create that secret in AWS Secrets Manager"
fi
echo "  3. Replace the placeholder queries in ${target_dir}/testdata/load_queries.json"
echo "  4. Adjust ${target_dir}/query_methods.py to match this agent's real request/response shape"
echo "  5. Activate it locally:  scripts/switch_agent.sh ${name}"
echo "  6. Validate:             tdi-locust validate"
