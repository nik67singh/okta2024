"""Configuration for the IT-case LangSmith front-end (``run_it_case.py``).

Not to be confused with ``src/core/dataset_loader.py``, which holds the **CSV**
dataset paths for uploading; this one names LangSmith datasets.
"""
from __future__ import annotations

import getpass
import os
from datetime import datetime

from evals.mcp.servicenow.it_case.src.core.paths import RESULTS_DIR

__all__ = [
    "DATASET_ALIASES", "DEFAULT_DATASET", "KNOWN_DATASETS",
    "resolve_dataset", "is_it_case_dataset",
    "PASS_THRESHOLDS", "LOWER_IS_BETTER",
    "RERUN_FEEDBACKS", "RERUN_FEEDBACK_PREPARE_ERROR", "RERUN_FEEDBACK_TOKEN_EXPIRED",
    "RERUN_FEEDBACK_EMPTY_ANSWERS", "RERUN_FEEDBACK_UNEXPECTED_GATE",
    "RERUN_FEEDBACK_GATE_LOOP",
    "DEFAULT_CONCURRENCY", "DEFAULT_SEED", "EVAL_PROJECT", "RESULTS_DIR",
    "experiment_prefix",
]

# ── Datasets ─────────────────────────────────────────────────────────────────
# `train`/`test` point at v3: the same 78/54 rows, with INC rows graded by the INC
# form's sys_id (no `incident_category` column — prepare_it_case no longer returns
# one). v2 is the same rows with `ambiguous_question` populated on the 11
# label-disputed rows and INC graded by category; v1 had it `false` everywhere, so
# `--exclude-ambiguous` is a no-op there. Older names stay resolvable for comparing
# against older experiments, but v1/v2 examples carry `incident_category`, which this
# runner no longer grades on.
DATASET_ALIASES = {
    "train": "it-case-train-v3",
    "test": "it-case-test-v3",
    "train-v2": "it-case-train-v2",
    "test-v2": "it-case-test-v2",
    "train-v1": "it-case-train",
    "test-v1": "it-case-test",
}
# Test by default: it is the smaller set, and the LangSmith path drives real MCP
# calls per row. Use --dataset train for a full run.
DEFAULT_DATASET = DATASET_ALIASES["test"]

KNOWN_DATASETS = frozenset({
    "it-case-train", "it-case-test",
    "it-case-train-v2", "it-case-test-v2",
    "it-case-train-v3", "it-case-test-v3",
})


def resolve_dataset(name_or_alias: str) -> str:
    """Map ``train``/``test`` to their LangSmith dataset names; pass others through."""
    return DATASET_ALIASES.get(name_or_alias, name_or_alias)


def is_it_case_dataset(dataset_name: str) -> bool:
    """Is this a dataset this runner knows how to grade?

    Substring fallback covers ad-hoc versioned names (``it-case-test-v2``) that
    are not in ``KNOWN_DATASETS`` yet.
    """
    return dataset_name in KNOWN_DATASETS or "it-case" in dataset_name.lower()


# ── Pass thresholds (mean score across graded examples) ──────────────────────
# Starting values, carried over from HR-case's calibration. This eval has no
# committed baseline of its own, so treat the first full run as the
# calibration run.
PASS_THRESHOLDS = {
    "it_case_outcome": 0.80,
    "it_case_prepare_decision": 0.80,
    "it_case_correct_category": 0.80,
    "it_case_no_hallucination": 0.96,  # hallucinated ticket claims must be rare
}

# No IT-case metric is lower-is-better: for all four, 1.0 means good.
LOWER_IS_BETTER: frozenset[str] = frozenset()

# ── Re-run triggers ──────────────────────────────────────────────────────────
# Feedback comments that mean "this row did not really get graded — infrastructure
# failed". Matched as substrings, because the evaluators append the raw error to
# a fixed prefix.
# Stops at "errored" so it matches both the bare "(no detail in state)" form and
# the "errored: <detail>" form.
RERUN_FEEDBACK_PREPARE_ERROR = (
    "Agent error — skipping. prepare_it_case errored"
)
RERUN_FEEDBACK_TOKEN_EXPIRED = (
    "Agent error — skipping. PermissionDeniedError: Token has expired"
)
# The graph produced no text and was not awaiting input — a stalled skill, not a
# routing decision. Re-runnable, and usually transient.
RERUN_FEEDBACK_EMPTY_ANSWERS = "consecutive empty answers with no pending interrupt"
# A gate belonging to another skill fired, so the turn never measured IT routing.
# Re-running only helps if the router's choice is non-deterministic; when it is
# stable this is a real coverage gap and the row needs a routing fix, not a retry.
RERUN_FEEDBACK_UNEXPECTED_GATE = "but this eval only expects"
RERUN_FEEDBACK_GATE_LOOP = "was gated and rejected"
RERUN_FEEDBACKS = (
    RERUN_FEEDBACK_PREPARE_ERROR,
    RERUN_FEEDBACK_TOKEN_EXPIRED,
    RERUN_FEEDBACK_EMPTY_ANSWERS,
    RERUN_FEEDBACK_UNEXPECTED_GATE,
    RERUN_FEEDBACK_GATE_LOOP,
)

# ── Run defaults ─────────────────────────────────────────────────────────────
# Real MCP calls per row: modest concurrency so ServiceNow is not hammered and a
# stale ref_id does not take out the whole run at once.
DEFAULT_CONCURRENCY = 4
# Default seed for --limit's random sampling; override with --seed for a
# different but still reproducible subset of the same size.
DEFAULT_SEED = 42

EVAL_PROJECT = os.environ.get(
    "LANGCHAIN_EVAL_PROJECT", f"offline_eval_{getpass.getuser()}"
)


def experiment_prefix() -> str:
    """Build the experiment prefix: ``it-case-{username}-{run_id}``.

    The run id keeps concurrent runs from colliding in LangSmith. Set
    ``EVAL_RUN_ID`` for a stable identifier; otherwise a compact timestamp.
    """
    run_id = os.environ.get("EVAL_RUN_ID") or datetime.now().strftime("%Y%m%d-%H%M%S")
    return f"it-case-{getpass.getuser()}-{run_id}"
