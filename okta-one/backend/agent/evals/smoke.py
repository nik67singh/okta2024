"""
Agent smoke test — quick single-turn sanity check against the LangGraph dev server.

Usage (from repo root):
    uv run backend/agent/evals/smoke.py
    uv run backend/agent/evals/smoke.py --stream
    uv run backend/agent/evals/smoke.py --question "How do I submit an expense report?"
    uv run backend/agent/evals/smoke.py --login          # force fresh Okta login
    uv run backend/agent/evals/smoke.py --auth-token TOK # use explicit token

Also runnable as a module (from backend/agent/ with venv active):
    python3 -m evals.smoke

Connects to the LangGraph dev server (default: http://localhost:2024).
Loads credentials from backend/agent/.env.
Acquires an Okta access token via evals.auth (OIDC PKCE flow, cache at
backend/agent/.okta_token_cache.json).
"""

import argparse
import asyncio
import json
import os
import sys
import uuid
from pathlib import Path

# ── Resolve agent/ directory and load .env ────────────────────────
# smoke.py lives at backend/agent/evals/smoke.py → parents[1] = backend/agent/
agent_dir = Path(__file__).resolve().parents[1]
env_path = agent_dir / ".env"

if env_path.exists():
    from dotenv import load_dotenv
    load_dotenv(dotenv_path=env_path, override=False)
    print(f"[env] Loaded {env_path}")
else:
    print(f"[env] WARNING: {env_path} not found — relying on shell environment")

# Ensure the agent package is importable when run as a script via uv run
if str(agent_dir) not in sys.path:
    sys.path.insert(0, str(agent_dir))

# ── Auth (self-contained — no .localdev/ dependency) ─────────────
from evals.auth import ensure_auth_token  # noqa: E402

# ── CLI args ──────────────────────────────────────────────────────
parser = argparse.ArgumentParser(description="Agent smoke test (single-turn)")
parser.add_argument(
    "--question",
    default="Hello, can you tell me about my WFH expense policy?",
    help="Question to send to the agent",
)
parser.add_argument(
    "--agent-id",
    default=os.getenv("TEST_AGENT_ID", ""),
    help="Agent ID. Falls back to TEST_AGENT_ID env var.",
)
parser.add_argument(
    "--user-id",
    default=os.getenv("TEST_USER_ID", "test-user"),
    help="User ID to pass in runtime context",
)
parser.add_argument(
    "--ref-id",
    default=os.getenv("TEST_REF_ID", "test-ref"),
    help="Ref ID to pass in runtime context",
)
parser.add_argument(
    "--auth-token",
    default=None,
    help="Explicit bearer token (skips Okta login)",
)
parser.add_argument(
    "--login",
    action="store_true",
    help="Force a fresh Okta login (ignore cached token)",
)
parser.add_argument(
    "--run-name",
    default=os.getenv("RUN_NAME", ""),
    help="LangSmith run name tag. Falls back to RUN_NAME env var.",
)
parser.add_argument(
    "--server-url",
    default=os.getenv("LANGGRAPH_DEV_URL", "http://localhost:2024"),
    help="LangGraph dev server URL (default: http://localhost:2024)",
)
parser.add_argument(
    "--stream",
    action="store_true",
    help="Stream events instead of a single invoke()",
)
args = parser.parse_args()

# ── Auth ──────────────────────────────────────────────────────────
auth_token = ensure_auth_token(args.auth_token, force_login=args.login)

# ── Build inputs ──────────────────────────────────────────────────
session_id = str(uuid.uuid4())
assistant_id = args.agent_id if args.agent_id else "okta-one-orchestrator"
auth_headers = {"Authorization": f"Bearer {auth_token}"} if auth_token else {}

initial_state = {
    "messages": [{"role": "user", "content": args.question}],
    "session_id": session_id,
}
runtime_context = {"user_id": args.user_id, "ref_id": args.ref_id}

print(f"\n{'='*60}")
print(f"Question     : {args.question}")
print(f"User ID      : {args.user_id}")
print(f"Assistant ID : {assistant_id}")
print(f"Run Name     : {args.run_name or '(none)'}")
print(f"Server       : {args.server_url}")
print(f"Auth         : {'Bearer token' if auth_token else 'None'}")
print(f"{'='*60}\n")

# ── SDK client ────────────────────────────────────────────────────
from langgraph_sdk import get_client  # noqa: E402

client = get_client(url=args.server_url, headers=auth_headers)


# ── Run ───────────────────────────────────────────────────────────
async def run_stream() -> None:
    print("[stream] Streaming events...\n")
    metadata = {"run_name": args.run_name} if args.run_name else {}
    async for chunk in client.runs.stream(
        thread_id=None,
        assistant_id=assistant_id,
        input=initial_state,
        context=runtime_context,
        stream_mode="updates",
        metadata=metadata,
    ):
        event_type = chunk.event
        data = chunk.data

        if event_type == "updates" and isinstance(data, dict):
            for node_name, node_output in data.items():
                print(f"  ← Node: {node_name}")
                if isinstance(node_output, dict) and node_output.get("final_answer"):
                    print(f"\n[FINAL ANSWER]\n{node_output['final_answer']}")
        elif event_type == "error":
            print(f"\n[ERROR] {data}")


async def run_invoke() -> None:
    print("[invoke] Running graph via SDK client...\n")
    metadata = {"run_name": args.run_name} if args.run_name else {}
    result = await client.runs.wait(
        thread_id=None,
        assistant_id=assistant_id,
        input=initial_state,
        context=runtime_context,
        metadata=metadata,
    )

    final_answer = result.get("final_answer") or "(no final_answer in state)"
    sources = result.get("sources") or []

    print(f"\n{'='*60}")
    print("FINAL ANSWER")
    print("=" * 60)
    print(final_answer)

    if sources:
        print(f"\nSOURCES ({len(sources)})")
        print("-" * 40)
        for s in sources:
            title = s.get("title") or s.get("source") or json.dumps(s)
            print(f"  • {title}")

    print(f"\n{'='*60}")
    print("STATE SUMMARY")
    print("=" * 60)
    debug_fields = [
        "guardrail_status", "router_result", "is_fast_path",
        "current_skill_type", "skill_status", "iteration_count",
        "consecutive_errors",
    ]
    for field in debug_fields:
        val = result.get(field)
        if val is not None:
            print(f"  {field:30s}: {val}")

    # Exit non-zero if no answer produced — lets pre-commit catch complete failures
    if not result.get("final_answer"):
        print("\n[SMOKE] WARNING: no final_answer in state — agent may have errored")
        sys.exit(1)


if args.stream:
    asyncio.run(run_stream())
else:
    asyncio.run(run_invoke())
