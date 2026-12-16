"""
Retrieval quality tests against the golden dataset.

Requires live AWS access. Run with:
    pytest evals/test_retrieval_quality.py -m integration

Each parametrized case calls the pipeline and records IR metrics.
test_aggregate_thresholds() — which must run LAST — checks mean scores
against the CI fail gates defined in the RFD.
"""
import json
import pytest
from pathlib import Path

from metrics.ir_metrics import compute_all_metrics

# ---------------------------------------------------------------------------
# CI thresholds (from RFD section 5)
# ---------------------------------------------------------------------------
THRESHOLDS = {
    "precision_at_k": 0.60,
    "recall_at_k": 0.65,
    "ndcg_at_k": 0.65,
    "mrr": 0.70,
    "chunk_coverage": 0.60,
}

# ---------------------------------------------------------------------------
# Load golden entries at module level for parametrize IDs
# (conftest fixture can't be used in @pytest.mark.parametrize directly)
# ---------------------------------------------------------------------------
_GOLDEN_DIR = Path(__file__).parent / "datasets" / "golden"

def _load_golden() -> list[dict]:
    entries = []
    for path in sorted(_GOLDEN_DIR.glob("*.json")):
        data = json.loads(path.read_text())
        if isinstance(data, list):
            entries.extend(data)
        else:
            entries.append(data)
    return [
        e for e in entries
        if not any("REPLACE-WITH-REAL-BUCKET" in u for u in e.get("relevant_document_uris", []))
    ]


GOLDEN_ENTRIES = _load_golden()


# ---------------------------------------------------------------------------
# Per-entry retrieval quality test
# ---------------------------------------------------------------------------

@pytest.mark.integration
@pytest.mark.parametrize(
    "entry",
    GOLDEN_ENTRIES,
    ids=[f"{e['source_name']}::{e['query'][:60]}" for e in GOLDEN_ENTRIES] if GOLDEN_ENTRIES else [],
)
async def test_retrieval_quality(entry, pipeline, eval_scores):
    response = await pipeline(
        source_name=entry["source_name"],
        query=entry["query"],
        usr_email=entry["usr_email"],
    )

    assert "error" not in response, (
        f"Pipeline returned error for query '{entry['query']}': {response.get('error')}"
    )

    results = response.get("result", [])
    metrics = compute_all_metrics(
        results=results,
        relevant_uris=entry["relevant_document_uris"],
        reference_passages=entry.get("reference_passages", []),
        k=5,
    )

    received_uris = [item.get("uri", "") for item in results[:5]]

    eval_scores.append(
        {
            "source_name": entry["source_name"],
            "query": entry["query"],
            "tags": entry.get("tags", []),
            "expected_uris": entry["relevant_document_uris"],
            "received_uris": received_uris,
            **metrics,
        }
    )


# ---------------------------------------------------------------------------
# Aggregate threshold check — must run AFTER all parametrized tests
# ---------------------------------------------------------------------------

@pytest.mark.integration
async def test_aggregate_thresholds(eval_scores):
    """Fail the suite if mean scores across all golden entries fall below CI thresholds."""
    if not eval_scores:
        pytest.skip("No golden entries loaded — populate datasets/golden/ first.")

    aggregated = {
        k: sum(s[k] for s in eval_scores) / len(eval_scores)
        for k in THRESHOLDS
    }

    failures = []
    for metric, threshold in THRESHOLDS.items():
        score = aggregated[metric]
        if score < threshold:
            failures.append(f"  {metric}: {score:.3f} < threshold {threshold:.2f}")

    if failures:
        summary = "\n".join(failures)
        all_scores = "\n".join(f"  {k}: {v:.3f}" for k, v in aggregated.items())
        pytest.fail(
            f"Aggregate retrieval quality below CI thresholds ({len(eval_scores)} entries):\n"
            f"{summary}\n\nFull aggregate scores:\n{all_scores}"
        )
