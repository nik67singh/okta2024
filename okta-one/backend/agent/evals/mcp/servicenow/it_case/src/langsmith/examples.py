"""IT-case binding of the shared LangSmith example loader.

Delegates to ``evals.mcp.servicenow.src.langsmith.examples`` for the actual
fetch/sample mechanism; this module only supplies IT's own default seed and
log prefix.
"""
from __future__ import annotations

from typing import Callable

from langsmith import Client

from evals.mcp.servicenow.src.langsmith.examples import (
    load_examples_by_id,
    sample_examples,
)
from evals.mcp.servicenow.src.langsmith.examples import load_examples as _shared_load_examples
from evals.mcp.servicenow.it_case.src.langsmith.config import DEFAULT_SEED

__all__ = [
    "drop_ambiguous", "is_ambiguous",
    "load_examples", "load_examples_by_id", "sample_examples",
]

# Values of the `ambiguous_question` input that mean "flagged". The column is a
# CSV string, so it arrives as text rather than a bool.
_TRUTHY = frozenset({"true", "yes", "1"})


def is_ambiguous(example) -> bool:
    """Is this example flagged as having a disputed RITM-vs-INC label?"""
    value = (getattr(example, "inputs", None) or {}).get("ambiguous_question")
    return str(value or "").strip().lower() in _TRUTHY


def drop_ambiguous(
    examples: list,
    *,
    log: Callable[[str], None] = print,
) -> list:
    """Remove label-disputed rows.

    These are rows where ``prepare_it_case`` returned the same answer both
    standalone and inside the agent, and that answer disagrees with the dataset
    label — so the label, not the model, is the open question (tracked in
    ai-agents-2 ``evals/it_case/reports/07_it_label_review_round2_20260921.md``).
    Scoring them as failures understates real accuracy; dropping them reports on
    the rows whose ground truth is settled.
    """
    kept = [e for e in examples if not is_ambiguous(e)]
    dropped = len(examples) - len(kept)
    if dropped:
        log(f"[it_case] --exclude-ambiguous: dropped {dropped} label-disputed "
            f"row(s); {len(kept)} remain.")
    else:
        log("[it_case] --exclude-ambiguous: no rows carry "
            "ambiguous_question=true (is this a v1 dataset?).")
    return kept


def load_examples(
    dataset_name: str,
    limit: int | None = None,
    seed: int = DEFAULT_SEED,
    *,
    client: Client | None = None,
    log: Callable[[str], None] = print,
    exclude_ambiguous: bool = False,
) -> list:
    """Fetch a dataset's examples.

    Ambiguous rows are dropped *before* ``--limit`` samples, so a capped run
    still returns ``limit`` gradeable rows rather than silently fewer.
    """
    if not exclude_ambiguous:
        return _shared_load_examples(
            dataset_name, limit, seed, client=client, log=log, log_prefix="[it_case]",
        )
    examples = drop_ambiguous(
        _shared_load_examples(dataset_name, None, seed, client=client, log=log,
                              log_prefix="[it_case]"),
        log=log,
    )
    if limit is not None and limit < len(examples):
        log(f"[it_case] --limit {limit} (seed={seed}): randomly sampling {limit} of "
            f"{len(examples)} examples.")
        examples = sample_examples(examples, limit, seed)
    return examples
