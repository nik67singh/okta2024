"""Combine split experiments into one scored view — shared by every case.

The policy half of ``experiments.combine_experiments``: it builds the merged
experiment, this decides whether the result passes and prints the table. Sibling
of ``rerun.py``, which does the same for the re-run merge.

Why this exists alongside ``--split``
─────────────────────────────────────
``--split`` runs part of a dataset so a run fits inside a credential window (see
``examples.partition_examples``). Each part lands as its own experiment with its
own mean, which is not the number anyone wants to read. Combining the parts
restores a single full-dataset score, computed from the same feedback rows the
parts already earned — nothing is re-executed and nothing is re-graded.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable, Sequence

from langsmith import Client

from evals.mcp.servicenow.src.langsmith.experiments import combine_experiments
from evals.mcp.servicenow.src.langsmith.suite import print_score_table


@dataclass(frozen=True)
class CombineOutcome:
    """What the combine produced. ``passed`` reflects the combined result."""
    merged_name: str
    merged_id: str
    rows: int
    duplicates: int
    passed: bool
    url: str
    scores: dict[str, list[float]] = field(default_factory=dict)
    # The dataset the parts covered. Empty when no ``is_known_dataset`` check
    # ran, since that is what resolves the id to a name.
    dataset: str = ""


def combine_split_experiments(
    experiment_ids: Sequence[str],
    *,
    thresholds: dict[str, float],
    lower_is_better: frozenset[str] = frozenset(),
    is_known_dataset: Callable[[str], bool] | None = None,
    dataset_kind_label: str = "",
    name_prefix: str | None = None,
    client: Client | None = None,
    log: Callable[[str], None] = print,
    log_prefix: str = "[combine]",
) -> CombineOutcome:
    """Combine ``experiment_ids`` into one experiment and grade the whole.

    ``is_known_dataset`` guards against combining another case's experiments,
    the same check ``rerun_failed_rows`` applies before re-running.
    """
    client = client or Client()

    log(f"{log_prefix} Combining {len(experiment_ids)} experiment(s):")
    result = combine_experiments(
        client, experiment_ids, name_prefix=name_prefix, log=log,
    )

    dataset_name = ""
    if is_known_dataset is not None and result.dataset_id:
        dataset_name = client.read_dataset(dataset_id=result.dataset_id).name
        log(f"{log_prefix} Source dataset: {dataset_name}")
        if not is_known_dataset(dataset_name):
            raise RuntimeError(
                f"This runner only combines {dataset_kind_label} experiments; "
                f"'{dataset_name}' is not one."
            )

    note = f"  {result.rows} row(s) from {len(experiment_ids)} split experiment(s)"
    if result.duplicates:
        note += f"; {result.duplicates} duplicate row(s) dropped"
    passed = print_score_table(
        result.scores, thresholds, lower_is_better,
        title="COMBINED EXPERIMENT SUMMARY",
        note=note,
    )
    log(f"{log_prefix} View: {result.url}")

    return CombineOutcome(
        merged_name=result.merged_name,
        merged_id=result.merged_id,
        rows=result.rows,
        duplicates=result.duplicates,
        passed=passed,
        url=result.url,
        scores=result.scores,
        dataset=dataset_name,
    )
