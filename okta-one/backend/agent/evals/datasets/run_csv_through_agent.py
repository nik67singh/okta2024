"""
Run a POPs CSV through the dev LangGraph agent and output a new CSV with a
`newBotResponse` column containing the agent's answer.

Usage:
    python -m evals.datasets.run_csv_through_agent \
        --csv ../../docs/PopsDatasetPositive.csv \
        --question-col messages

    python -m evals.datasets.run_csv_through_agent \
        --csv ../../docs/popsNegative.csv \
        --question-col Question

    # Limit to first N rows
    python -m evals.datasets.run_csv_through_agent \
        --csv ../../docs/PopsDatasetPositive.csv \
        --question-col messages --max 10

    # Custom output path
    python -m evals.datasets.run_csv_through_agent \
        --csv ../../docs/popsNegative.csv \
        --question-col Question \
        --output ../../docs/popsNegative_with_response.csv
"""
import argparse
import asyncio
import csv
import json
import os
import uuid
from pathlib import Path

import httpx

# ── Resolve agent/.env ──────────────────────────────────────────────────────
_agent_dir = Path(__file__).resolve().parents[2]
_env_path = _agent_dir / ".env"
if _env_path.exists():
    from dotenv import load_dotenv
    load_dotenv(dotenv_path=_env_path, override=False)

# ── Agent config ─────────────────────────────────────────────────────────────
LANGGRAPH_URL = os.environ.get("LANGGRAPH_URL", "").rstrip("/")
LANGGRAPH_GRAPH_NAME = os.environ.get("LANGGRAPH_GRAPH_NAME", "okta-one-orchestrator")

from evals.auth import ensure_auth_token


def _extract_question(raw: str, question_col: str) -> str:
    """Extract the user question text from a CSV cell."""
    if question_col == "messages" and raw.strip().startswith("["):
        try:
            msgs = json.loads(raw)
            for msg in reversed(msgs):
                if isinstance(msg, dict) and msg.get("role") == "user":
                    return msg.get("content", "")
        except (ValueError, json.JSONDecodeError):
            pass
    return raw.strip()


async def _invoke_agent(client: httpx.AsyncClient, question: str, country: str = "IN", ref_id: str = "eval-ref", user_id: str = "eval-csv-runner") -> str:
    """Invoke the hosted agent via REST API and return the final answer string."""
    if not LANGGRAPH_URL:
        raise RuntimeError("LANGGRAPH_URL is not set.")

    # Create a thread
    thread_resp = await client.post(
        f"{LANGGRAPH_URL}/threads",
        json={},
    )
    if thread_resp.status_code >= 400:
        return f"[ERROR creating thread: {thread_resp.status_code} {thread_resp.text[:200]}]"
    thread_id = thread_resp.json().get("thread_id")

    # Run the agent (wait mode)
    run_body = {
        "assistant_id": LANGGRAPH_GRAPH_NAME,
        "input": {
            "messages": [{"role": "user", "content": question}],
        },
        "config": {
            "configurable": {
                "user_id": user_id,
                "ref_id": ref_id,
                "user_meta": {"country": country},
            },
        },
    }
    run_resp = await client.post(
        f"{LANGGRAPH_URL}/threads/{thread_id}/runs/wait",
        json=run_body,
        timeout=120.0,
    )
    if run_resp.status_code >= 400:
        return f"[ERROR: {run_resp.status_code} {run_resp.text[:200]}]"

    result = run_resp.json()
    final_answer = result.get("final_answer", "")
    if not final_answer and "messages" in result:
        for msg in reversed(result["messages"]):
            if isinstance(msg, dict) and msg.get("role") in ("ai", "assistant"):
                final_answer = msg.get("content", "")
                break
    return final_answer


async def run(csv_path: Path, question_col: str, output_path: Path, max_rows: int, ref_id: str, user_id: str = "eval-csv-runner"):
    """Read CSV, invoke agent for each row, write output CSV."""
    if not csv_path.exists():
        print(f"CSV not found: {csv_path}")
        return

    # Read all rows
    with open(csv_path, "r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        fieldnames = reader.fieldnames or []
        rows = list(reader)

    if max_rows > 0:
        rows = rows[:max_rows]

    print(f"Loaded {len(rows)} rows from {csv_path.name}")
    print(f"Question column: {question_col}")
    print(f"Output: {output_path}")
    print()

    headers = {
        "Content-Type": "application/json",
    }
    token = ensure_auth_token()
    if token:
        headers["Authorization"] = f"Bearer {token}"
    api_key = os.environ.get("LANGGRAPH_API_KEY", "")
    if api_key:
        headers["X-Api-Key"] = api_key
    workspace_id = os.environ.get("LANGSMITH_WORKSPACE_ID", "")
    if workspace_id:
        headers["X-Tenant-Id"] = workspace_id

    async with httpx.AsyncClient(headers=headers, timeout=120.0) as client:
        for i, row in enumerate(rows):
            raw_q = row.get(question_col, "")
            question = _extract_question(raw_q, question_col)
            if not question or len(question) < 10:
                row["newBotResponse"] = ""
                print(f"  [{i+1}/{len(rows)}] SKIP (too short)")
                continue

            preview = question[:60]
            print(f"  [{i+1}/{len(rows)}] {preview}...")
            country = (row.get("country") or "IN").strip()
            answer = await _invoke_agent(client, question, country, ref_id, user_id)
            row["newBotResponse"] = answer

    # Write output CSV
    out_fieldnames = list(fieldnames) + ["newBotResponse"]
    with open(output_path, "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=out_fieldnames, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)

    print(f"\nDone! Written {len(rows)} rows to {output_path}")


def main():
    parser = argparse.ArgumentParser(
        description="Run a CSV through the dev LangGraph agent and add newBotResponse column."
    )
    parser.add_argument("--csv", required=True, help="Path to input CSV file.")
    parser.add_argument("--question-col", required=True, help="Column name containing the question.")
    parser.add_argument("--output", default="", help="Output CSV path (default: input_with_response.csv).")
    parser.add_argument("--max", type=int, default=0, help="Max rows to process (0 = all).")
    parser.add_argument("--ref-id", default="eval-ref", help="User ref_id for agent context (default: eval-ref).")
    parser.add_argument("--user-id", default="eval-csv-runner", help="User ID for agent context.")
    args = parser.parse_args()

    csv_path = Path(args.csv).resolve()
    if args.output:
        output_path = Path(args.output).resolve()
    else:
        output_path = csv_path.with_stem(csv_path.stem + "_with_response")

    asyncio.run(run(csv_path, args.question_col, output_path, args.max, args.ref_id, args.user_id))


if __name__ == "__main__":
    main()
