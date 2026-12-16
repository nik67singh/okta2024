"""HR-case binding of the shared LangSmith example loader.

Delegates to ``evals.mcp.servicenow.src.langsmith.examples`` for the actual
fetch/sample mechanism; this module only supplies HR's own default seed and
log prefix.
"""
from __future__ import annotations

from typing import Callable, Sequence

from langsmith import Client

from evals.mcp.servicenow.src.langsmith.examples import (
    load_examples_by_id,
    parse_split_spec,
    partition_examples,
    sample_examples,
    select_split,
)
from evals.mcp.servicenow.src.langsmith.examples import load_examples as _shared_load_examples
from evals.mcp.servicenow.hr_case.src.langsmith.config import DEFAULT_SEED

__all__ = [
    "sample_examples", "load_examples", "load_examples_by_id",
    "partition_examples", "parse_split_spec", "select_split",
]


def load_examples(
    dataset_name: str,
    limit: int | None = None,
    seed: int = DEFAULT_SEED,
    *,
    split: str | None = None,
    client: Client | None = None,
    log: Callable[[str], None] = print,
) -> list:
    return _shared_load_examples(
        dataset_name, limit, seed, split=split, client=client, log=log,
        log_prefix="[hr_case]",
    )
