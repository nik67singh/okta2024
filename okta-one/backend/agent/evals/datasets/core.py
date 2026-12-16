"""Shared utilities for dataset creation scripts.

Consolidates the common logic (env loading, CSV reading, deduplication,
deterministic IDs, idempotent upload, agent invocation) used across all
``create_*.py`` scripts.
"""
from __future__ import annotations

import asyncio
import csv
import hashlib
import json
import logging
import os
import uuid
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

AGENT_DIR = Path(__file__).resolve().parents[2]
DOCS_DIR = Path(__file__).resolve().parents[2] / "docs"

COUNTRY_MAP = {
    "us": "US",
    "usa": "US",
    "united states": "US",
    "india": "IN",
    "australia": "AU",
    "philippines": "PH",
    "united kingdom": "GB",
    "uk": "GB",
    "canada": "CA",
    "germany": "DE",
    "france": "FR",
    "japan": "JP",
    "singapore": "SG",
    "ireland": "IE",
}


def load_env() -> None:
    """Load backend/agent/.env if present (idempotent)."""
    env_path = AGENT_DIR / ".env"
    if env_path.exists():
        from dotenv import load_dotenv
        load_dotenv(dotenv_path=env_path, override=False)


def example_id(dataset_name: str, question: str) -> str:
    """Deterministic 16-char hex ID from dataset name + question text."""
    raw = f"{dataset_name}:{question}"
    return hashlib.sha256(raw.encode()).hexdigest()[:16]


def example_id_uuid(dataset_name: str, question: str) -> str:
    """Deterministic UUID-formatted ID from dataset name + question text."""
    raw = hashlib.sha256(f"{dataset_name}:{question[:200]}".encode()).hexdigest()[:32]
    return f"{raw[:8]}-{raw[8:12]}-{raw[12:16]}-{raw[16:20]}-{raw[20:32]}"


def normalize_country(raw: str, default: str = "US") -> str:
    """Normalize a country string to ISO-2 code."""
    raw = raw.strip().lower()
    if not raw:
        return default
    return COUNTRY_MAP.get(raw, raw.upper()[:2])


def load_csv(
    path: Path,
    question_col: str,
    answer_col: str | None = None,
    extra_cols: dict[str, str] | None = None,
    min_len: int = 15,
    max_rows: int | None = None,
    parse_json_messages: bool = False,
) -> list[dict]:
    """Load questions (and optional answers/extras) from a CSV.

    Args:
        path: CSV file path.
        question_col: Column name containing the question.
        answer_col: Column name for reference answers (None = no answers).
        extra_cols: Mapping of output_key -> csv_column for extra fields.
        min_len: Minimum question length to include.
        max_rows: Maximum number of examples to return.
        parse_json_messages: If True and the question cell starts with "[",
            parse it as a JSON messages array and extract the last user content.

    Returns:
        List of dicts with keys: question, reference_answer, + any extra_cols keys.
    """
    if not path.exists():
        logger.warning(f"CSV not found: {path}")
        return []

    examples: list[dict] = []
    seen: set[str] = set()
    extra_cols = extra_cols or {}

    with open(path, "r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            raw_q = (row.get(question_col) or "").strip()

            if parse_json_messages and raw_q.startswith("["):
                try:
                    msgs = json.loads(raw_q)
                    q = ""
                    for msg in reversed(msgs):
                        if isinstance(msg, dict) and msg.get("role") == "user":
                            q = msg.get("content", "")
                            break
                except (ValueError, json.JSONDecodeError):
                    q = raw_q
            else:
                q = raw_q

            if len(q) < min_len:
                continue
            if q in seen:
                continue
            seen.add(q)

            ex: dict[str, Any] = {"question": q}
            if answer_col is not None:
                ex["reference_answer"] = (row.get(answer_col) or "").strip()
            for out_key, csv_col in extra_cols.items():
                ex[out_key] = (row.get(csv_col) or "").strip()

            examples.append(ex)
            if max_rows and len(examples) >= max_rows:
                break

    return examples


def get_or_create_dataset(client: Any, name: str, description: str) -> Any:
    """Create or reuse a LangSmith dataset by name."""
    datasets = list(client.list_datasets(dataset_name=name))
    if datasets:
        ds = datasets[0]
        print(f"Reusing dataset '{name}' (id={ds.id})")
        return ds
    ds = client.create_dataset(dataset_name=name, description=description)
    print(f"Created dataset '{name}' (id={ds.id})")
    return ds


def get_existing_ids(client: Any, dataset_id: str) -> set[str]:
    """Return the set of example_id values already in a dataset."""
    ids: set[str] = set()
    for ex in client.list_examples(dataset_id=dataset_id):
        meta = ex.metadata or {}
        if "example_id" in meta:
            ids.add(meta["example_id"])
    return ids


def upload_examples(
    client: Any,
    dataset_id: str,
    examples: list[dict],
    dry_run: bool = False,
) -> tuple[int, int]:
    """Upload examples idempotently. Returns (created, skipped) counts."""
    if dry_run:
        print(f"\n[dry-run] Would upload {len(examples)} examples")
        for ex in examples[:5]:
            msgs = ex.get("inputs", {}).get("messages", [])
            q = msgs[-1]["content"][:80] if msgs else ex.get("inputs", {}).get("question", "")[:80]
            print(f"  {q}...")
        if len(examples) > 5:
            print(f"  ... and {len(examples) - 5} more")
        return 0, 0

    existing_ids = get_existing_ids(client, dataset_id)
    created = 0
    skipped = 0

    for ex in examples:
        eid = (ex.get("metadata") or {}).get("example_id", "")
        if eid and eid in existing_ids:
            skipped += 1
            continue
        client.create_example(
            inputs=ex["inputs"],
            outputs=ex.get("outputs", {}),
            metadata=ex.get("metadata", {}),
            dataset_id=dataset_id,
        )
        created += 1

    print(f"  {created} created, {skipped} skipped (already exist)")
    return created, skipped


def format_example(
    question: str,
    dataset_name: str,
    category: str,
    *,
    answer: str = "",
    sources: list | None = None,
    expected_skill: str | None = None,
    country: str | None = None,
    user_id: str = "eval-user",
    session_prefix: str = "eval",
    extra_metadata: dict | None = None,
    extra_outputs: dict | None = None,
) -> dict:
    """Format a single example in the standard LangSmith schema."""
    eid = example_id(dataset_name, question)
    metadata: dict[str, Any] = {
        "category": category,
        "source": "production_csv",
        "example_id": eid,
    }
    if expected_skill is not None:
        metadata["expected_skill"] = expected_skill
    if answer:
        metadata["reference_answer"] = answer
    if extra_metadata:
        metadata.update(extra_metadata)

    inputs: dict[str, Any] = {
        "messages": [{"role": "user", "content": question}],
        "user_id": user_id,
        "session_id": f"{session_prefix}-{uuid.uuid4()}",
    }
    if country:
        inputs["country"] = country

    outputs: dict[str, Any] = {
        "final_answer": answer,
        "sources": sources or [],
    }
    if extra_outputs:
        outputs.update(extra_outputs)

    return {"inputs": inputs, "outputs": outputs, "metadata": metadata}


def format_negative_example(
    question: str,
    dataset_name: str,
    category: str,
    *,
    reference_answer: str = "",
    old_answer: str = "",
    failure_bucket: str = "",
    key_evidence: str = "",
    negative_feedback_reason: str = "",
    additional_feedback: str = "",
    note: str = "",
    expected_skill: str | None = None,
    country: str | None = None,
    session_prefix: str = "eval",
) -> dict:
    """Format a negative-feedback example with failure metadata."""
    base = format_example(
        question,
        dataset_name,
        category,
        answer=reference_answer,
        expected_skill=expected_skill,
        country=country,
        session_prefix=session_prefix,
    )
    base["metadata"]["failure_bucket"] = failure_bucket
    base["metadata"]["key_evidence"] = key_evidence
    base["metadata"]["negative_feedback_reason"] = negative_feedback_reason
    base["metadata"]["note"] = note

    base["outputs"]["old_answer"] = old_answer
    base["outputs"]["failure_bucket"] = failure_bucket
    base["outputs"]["key_evidence"] = key_evidence
    base["outputs"]["additional_feedback"] = " | ".join(filter(None, [
        negative_feedback_reason, additional_feedback,
    ]))
    base["outputs"]["note"] = note
    return base


def build_remote_graph() -> Any:
    """Build a RemoteGraph client for the hosted agent."""
    from langgraph.pregel.remote import RemoteGraph

    url = os.environ.get("LANGGRAPH_URL", "")
    graph_name = os.environ.get("LANGGRAPH_GRAPH_NAME", "okta-one-orchestrator")
    if not url:
        raise RuntimeError("LANGGRAPH_URL is not set.")

    api_key = os.environ.get("LANGCHAIN_API_KEY", "")
    workspace_id = os.environ.get("LANGSMITH_WORKSPACE_ID", "")
    headers: dict[str, str] = {}
    if workspace_id:
        headers["X-Tenant-Id"] = workspace_id

    return RemoteGraph(graph_name, url=url, api_key=api_key, headers=headers)


async def invoke_agent(remote_graph: Any, question: str, session_prefix: str = "eval") -> dict:
    """Invoke the hosted agent and return final_answer + sources."""
    inputs = {
        "messages": [{"role": "user", "content": question}],
        "user_id": "eval-builder",
        "session_id": f"{session_prefix}-{uuid.uuid4()}",
    }
    try:
        result = await remote_graph.ainvoke(inputs)
    except Exception as e:
        logger.warning(f"Agent invocation failed: {e}")
        return {"final_answer": "", "sources": []}

    final_answer = result.get("final_answer", "")
    if not final_answer and "messages" in result:
        for msg in reversed(result["messages"]):
            if isinstance(msg, dict) and msg.get("role") in ("ai", "assistant"):
                final_answer = msg.get("content", "")
                break
            elif hasattr(msg, "type") and msg.type == "ai":
                final_answer = getattr(msg, "content", "")
                break

    return {"final_answer": final_answer, "sources": result.get("sources", [])}


async def enrich_with_agent(
    examples: list[dict],
    remote_graph: Any,
    session_prefix: str = "eval",
) -> list[dict]:
    """Run each example through the hosted agent to capture baseline answers."""
    enriched = []
    total = len(examples)
    for i, ex in enumerate(examples):
        preview = ex["question"][:60]
        print(f"  [{i+1}/{total}] {preview}...")
        result = await invoke_agent(remote_graph, ex["question"], session_prefix)
        enriched.append({**ex, **result})
    return enriched


def parse_json_sources(raw: str) -> list[dict]:
    """Parse a JSON string into a sources list. Returns [] on failure."""
    if not raw:
        return []
    try:
        sources = json.loads(raw)
        if isinstance(sources, list):
            return sources
    except (json.JSONDecodeError, ValueError):
        pass
    return []
