"""
Refresh reference answers in a LangSmith dataset using the current agent.

This is a **one-time, human-reviewed** operation — NOT automatic.  The
workflow is:

  1. ``--dry-run``   Run the agent on every example, print old-vs-new
                      answers side-by-side with semantic similarity deltas
                      so a human can review before committing.
  2. ``--approve``   Actually update the dataset examples in LangSmith
                      with the new agent outputs.

Why this exists:
  Reference answers extracted from production conversations go stale as the
  agent improves.  Comparing current (better) outputs against old snapshots
  produces misleadingly low correctness scores — a data pipeline problem,
  not an agent problem.

Usage:
    cd agent/
    python -m evals.datasets.refresh_references --dry-run
    python -m evals.datasets.refresh_references --approve
    python -m evals.datasets.refresh_references --dataset routing-sanity --dry-run
"""
import argparse
import asyncio
import os
import sys
import uuid
from pathlib import Path
from typing import Optional

# ── Resolve agent/ directory and load env ────────────────────────────────────
_agent_dir = Path(__file__).resolve().parents[2]
_env_path = _agent_dir / ".env"
if _env_path.exists():
    from dotenv import load_dotenv
    load_dotenv(dotenv_path=_env_path, override=False)
    load_dotenv(override=False)

if str(_agent_dir) not in sys.path:
    sys.path.insert(0, str(_agent_dir))

from langsmith import Client

DEFAULT_DATASET = "sanity-small-prod"


# ── Semantic similarity (reuse the eval embeddings helper) ───────────────────

def _cosine_similarity(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    norm_a = sum(x * x for x in a) ** 0.5
    norm_b = sum(x * x for x in b) ** 0.5
    if norm_a == 0 or norm_b == 0:
        return 0.0
    return dot / (norm_a * norm_b)


def _compute_similarity(old_text: str, new_text: str) -> Optional[float]:
    """Compute cosine similarity between old and new answers."""
    if not old_text or not new_text:
        return None
    try:
        from evals.evaluators.semantic import _embed_batch
        vecs = _embed_batch([old_text, new_text])
        return _cosine_similarity(vecs[0], vecs[1])
    except Exception:
        return None


# ── Agent invocation ─────────────────────────────────────────────────────────

def _build_agent():
    """Load the compiled graph (same as run_local.py)."""
    from graph import compiled_graph
    return compiled_graph


async def _invoke_agent(compiled_graph, inputs: dict) -> dict:
    """Invoke the agent on a single example and return outputs."""
    from evals.tracing import get_trace_config

    session_id = inputs.get("session_id", str(uuid.uuid4()))
    config = {
        **get_trace_config(session_id=session_id),
        "configurable": {"thread_id": str(uuid.uuid4())},
    }
    result = await compiled_graph.ainvoke(inputs, config=config)
    return {
        "final_answer": result.get("final_answer", ""),
        "sources": result.get("sources", []),
    }


# ── Core logic ───────────────────────────────────────────────────────────────

def _truncate(text: str, max_len: int = 120) -> str:
    text = text.replace("\n", " ").strip()
    return text[:max_len] + "…" if len(text) > max_len else text


async def refresh(dataset_name: str, approve: bool, max_concurrency: int = 2):
    """Run agent on all examples, compare, and optionally update."""
    client = Client()

    # ── Load dataset examples ────────────────────────────────────────────
    datasets = list(client.list_datasets(dataset_name=dataset_name))
    if not datasets:
        print(f"ERROR: Dataset '{dataset_name}' not found in LangSmith.")
        sys.exit(1)

    ds = datasets[0]
    examples = list(client.list_examples(dataset_id=ds.id))
    if not examples:
        print(f"Dataset '{dataset_name}' has no examples.")
        return

    print(f"Dataset:  {dataset_name} ({len(examples)} examples)")
    print(f"Mode:     {'APPROVE (will update LangSmith)' if approve else 'DRY-RUN (preview only)'}")
    print()

    # ── Load agent ───────────────────────────────────────────────────────
    print("[refresh] Loading agent graph...")
    compiled_graph = _build_agent()

    # ── Run agent on each example ────────────────────────────────────────
    sem = asyncio.Semaphore(max_concurrency)
    results = []

    async def _process(idx: int, example):
        async with sem:
            question = ""
            msgs = example.inputs.get("messages", [])
            if msgs:
                question = msgs[0].get("content", "")

            old_answer = (example.outputs or {}).get("final_answer", "")
            old_sources = (example.outputs or {}).get("sources", [])

            print(f"  [{idx+1}/{len(examples)}] Running: {_truncate(question, 80)}")
            try:
                new_outputs = await _invoke_agent(compiled_graph, example.inputs)
            except Exception as e:
                print(f"    ERROR: {e}")
                return None

            new_answer = new_outputs.get("final_answer", "")
            new_sources = new_outputs.get("sources", [])

            sim = _compute_similarity(old_answer, new_answer)

            return {
                "example_id": example.id,
                "question": question,
                "old_answer": old_answer,
                "new_answer": new_answer,
                "old_sources": old_sources,
                "new_sources": new_sources,
                "similarity": sim,
                "metadata": example.metadata or {},
            }

    tasks = [_process(i, ex) for i, ex in enumerate(examples)]
    results = await asyncio.gather(*tasks)
    results = [r for r in results if r is not None]

    # ── Print comparison ─────────────────────────────────────────────────
    print("\n" + "=" * 80)
    print("REFERENCE REFRESH COMPARISON")
    print("=" * 80)

    changed = []
    unchanged = []
    errors = []

    for r in results:
        sim = r["similarity"]
        sim_str = f"{sim:.3f}" if sim is not None else "N/A"

        # Consider "unchanged" if similarity > 0.95
        is_changed = sim is None or sim < 0.95

        print(f"\nQ: {_truncate(r['question'], 100)}")
        print(f"  OLD: {_truncate(r['old_answer'])}")
        print(f"  NEW: {_truncate(r['new_answer'])}")
        print(f"  Similarity: {sim_str}  {'← CHANGED' if is_changed else '(unchanged)'}")

        if is_changed:
            changed.append(r)
        else:
            unchanged.append(r)

    # ── Summary ──────────────────────────────────────────────────────────
    print("\n" + "=" * 80)
    print(f"SUMMARY: {len(changed)} changed, {len(unchanged)} unchanged, "
          f"{len(examples) - len(results)} errors")
    print("=" * 80)

    if not changed:
        print("No references need updating.")
        return

    # ── Apply updates ────────────────────────────────────────────────────
    if not approve:
        print(f"\nDry run complete. {len(changed)} examples would be updated.")
        print("Re-run with --approve to commit changes to LangSmith.")
        return

    print(f"\nUpdating {len(changed)} examples in LangSmith...")
    updated = 0
    for r in changed:
        new_outputs = {
            "final_answer": r["new_answer"],
            "sources": r["new_sources"],
        }
        # Preserve any existing output keys that aren't final_answer/sources
        # (e.g. expected_skill, expected_nodes for routing datasets)
        # We do this by reading the current example's outputs
        existing_example = None
        for ex in examples:
            if ex.id == r["example_id"]:
                existing_example = ex
                break

        if existing_example and existing_example.outputs:
            for k, v in existing_example.outputs.items():
                if k not in new_outputs:
                    new_outputs[k] = v

        # Tag metadata with refresh provenance
        meta = dict(r["metadata"])
        meta["reference_refreshed"] = True
        meta["prev_similarity"] = r["similarity"]

        client.update_example(
            example_id=r["example_id"],
            outputs=new_outputs,
            metadata=meta,
        )
        updated += 1

    print(f"Done: {updated} examples updated in dataset '{dataset_name}'.")
    print("Next steps:")
    print("  1. Re-run evals:       make eval-local")
    print("  2. Re-calibrate:       python -m evals.calibrate_thresholds")


def main():
    parser = argparse.ArgumentParser(
        description="Refresh reference answers in a LangSmith dataset using the current agent."
    )
    parser.add_argument(
        "--dataset",
        default=DEFAULT_DATASET,
        help=f"LangSmith dataset name (default: {DEFAULT_DATASET})",
    )
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument(
        "--dry-run",
        action="store_true",
        help="Preview old vs new answers without updating.",
    )
    group.add_argument(
        "--approve",
        action="store_true",
        help="Update dataset examples with new agent outputs.",
    )
    parser.add_argument(
        "--max-concurrency",
        type=int,
        default=2,
        help="Max parallel agent invocations (default: 2).",
    )
    args = parser.parse_args()

    asyncio.run(refresh(
        dataset_name=args.dataset,
        approve=args.approve,
        max_concurrency=args.max_concurrency,
    ))


if __name__ == "__main__":
    main()
