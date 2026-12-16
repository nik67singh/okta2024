"""Configuration for the HR-case LangSmith front-end (``run_hr_case.py``).

Everything here was previously scattered through ``evals/run_local.py`` as
HR-case special cases: the dataset names, the four pass thresholds, the
retry-trigger feedback comments, and the concurrency default.

Not to be confused with ``src/offline/dataset.py``, which holds the **CSV**
dataset paths. Same rows, different source: that one reads ``dataset/*.csv`` (and
is what uploads them to LangSmith), this one names the LangSmith datasets.
"""
from __future__ import annotations

import getpass
import os
from datetime import datetime

from evals.mcp.servicenow.hr_case.src.core.paths import LOGS_DIR, RESULTS_DIR

__all__ = [
    "DATASET_ALIASES", "DEFAULT_DATASET", "KNOWN_DATASETS",
    "resolve_dataset", "is_hr_case_dataset", "dataset_family_matcher",
    "PASS_THRESHOLDS", "LOWER_IS_BETTER",
    "RERUN_FEEDBACKS", "RERUN_FEEDBACK_PREPARE_ERROR", "RERUN_FEEDBACK_TOKEN_EXPIRED",
    "RERUN_FEEDBACK_BACKEND_UNAVAILABLE",
    "DEFAULT_CONCURRENCY", "DEFAULT_SEED", "EVAL_PROJECT", "RESULTS_DIR", "LOGS_DIR",
    "experiment_prefix",
]

# ── Datasets ─────────────────────────────────────────────────────────────────
DATASET_ALIASES = {
    "train": "hr-case-train",
    "test": "hr-case-test",
}
# Test by default: it is the smaller set, and the LangSmith path drives real MCP
# calls per row. Use --dataset train for a full run.
DEFAULT_DATASET = DATASET_ALIASES["test"]

KNOWN_DATASETS = frozenset({
    "hr-case-train", "hr-case-test",
    "hr-case-train-v0", "hr-case-test-v0",
    "hr-case-train-v1", "hr-case-test-v1",
})


def resolve_dataset(name_or_alias: str) -> str:
    """Map ``train``/``test`` to their LangSmith dataset names; pass others through."""
    return DATASET_ALIASES.get(name_or_alias, name_or_alias)


def is_hr_case_dataset(dataset_name: str) -> bool:
    """Is this a dataset this runner knows how to grade?

    Substring fallback covers ad-hoc versioned names (``hr-case-test-v2``) that
    are not in ``KNOWN_DATASETS`` yet.
    """
    return dataset_name in KNOWN_DATASETS or "hr-case" in dataset_name.lower()


def dataset_family_matcher(name_or_alias: str):
    """Return ``matches(logged_dataset_name) -> bool`` for split-set lookup.

    An alias matches its whole family, so ``--merge-experiments train`` finds the
    parts of whichever ``hr-case-train*`` you last ran — ``-v4`` today, ``-v5``
    after the next upload — without you having to remember the suffix. A concrete
    name matches only itself, so naming ``hr-case-train-v4`` can never pull in a
    part of ``-v3``.

    The alias form deliberately matches more than ``resolve_dataset`` returns:
    ``train`` resolves to ``hr-case-train`` for *running*, where guessing a
    version would be wrong, but for *finding what you just ran* the family is
    what you mean.
    """
    alias_target = DATASET_ALIASES.get(name_or_alias)
    if alias_target is None:
        return lambda name: name == name_or_alias
    prefix = alias_target.lower()
    return lambda name: name.lower().startswith(prefix)


# ── Pass thresholds (mean score across graded examples) ──────────────────────
# Starting values carried over from run_local.py. The CLI eval has no committed
# baseline to calibrate against, so treat the first full run as the calibration
# run.
PASS_THRESHOLDS = {
    "hr_case_outcome": 0.80,
    "hr_case_prepare_decision": 0.80,
    "hr_case_correct_category": 0.80,
    "hr_case_no_hallucination": 0.96,  # hallucinated case claims must be rare
}

# No HR-case metric is lower-is-better: for all four, 1.0 means good. Note this
# is the opposite convention from the G-Eval ``hallucination`` key in
# run_local.py, whose score is an inverted rate — hence the separate table.
LOWER_IS_BETTER: frozenset[str] = frozenset()

# ── Re-run triggers ──────────────────────────────────────────────────────────
# Feedback comments that mean "this row did not really get graded — infrastructure
# failed". Matched as substrings, because the evaluators append the raw error to
# a fixed prefix.
RERUN_FEEDBACK_PREPARE_ERROR = (
    "Agent error — skipping. prepare_hr_case errored (no detail in state)"
)
RERUN_FEEDBACK_TOKEN_EXPIRED = (
    "Agent error — skipping. PermissionDeniedError: Token has expired"
)
# The agent itself reported the case-filing backend was unreachable. Same class of
# failure as the two above — it just surfaced in the agent's prose instead of a
# tool-call status, because the outage stopped it before prepare_hr_case ran.
RERUN_FEEDBACK_BACKEND_UNAVAILABLE = (
    "Agent error — skipping. Agent reported the case-filing backend was unavailable"
)
RERUN_FEEDBACKS = (
    RERUN_FEEDBACK_PREPARE_ERROR,
    RERUN_FEEDBACK_TOKEN_EXPIRED,
    RERUN_FEEDBACK_BACKEND_UNAVAILABLE,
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
    """Build the experiment prefix: ``hr-case-{username}-{run_id}``.

    The run id keeps concurrent runs from colliding in LangSmith. Set
    ``EVAL_RUN_ID`` for a stable identifier; otherwise a compact timestamp.
    """
    run_id = os.environ.get("EVAL_RUN_ID") or datetime.now().strftime("%Y%m%d-%H%M%S")
    return f"hr-case-{getpass.getuser()}-{run_id}"
