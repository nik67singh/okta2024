"""Generic evaluator-suite selection, threshold gating, and score-table printing.

No case's evaluator tuple or thresholds are imported here — every function takes
them as parameters, so a case's own thin ``langsmith/suite.py`` supplies its
``EVALUATORS``/``PASS_THRESHOLDS``/``LOWER_IS_BETTER`` and calls straight through.

Two silent-pass bugs this fixes for every case that uses it:

  * An evaluator key with no configured threshold used to fall back to ``0.0``,
    which every score passes. It now renders as ``n/a`` and **fails** the gate.
  * ``--evaluators`` matching nothing used to leave an empty suite, which
    produced zero score rows and reported ``Overall: PASS``. :func:`select` now
    raises instead.
"""
from __future__ import annotations

from typing import Callable, Sequence


def select(
    evaluators: Sequence[Callable],
    only: Sequence[str] | None = None,
    *,
    suite_label: str = "eval suite",
) -> list[Callable]:
    """Return the evaluators to run, optionally filtered by substring.

    Raises ``ValueError`` when a filter matches nothing — an empty suite would
    otherwise produce an all-green summary over zero metrics.
    """
    if not only:
        return list(evaluators)

    needles = [f.lower() for f in only]
    chosen = [
        fn for fn in evaluators
        if any(needle in fn.__name__.lower() for needle in needles)
    ]
    if not chosen:
        names = ", ".join(fn.__name__ for fn in evaluators)
        raise ValueError(
            f"--evaluators {list(only)} matched none of the {suite_label} evaluators "
            f"({names}). Running zero evaluators would report a false pass."
        )
    return chosen


def with_column_reporters(
    evaluators: Sequence[Callable], column_reporters: Sequence[Callable],
) -> list[Callable]:
    """Append diagnostic column reporters to a chosen evaluator list.

    The reporters publish non-metric columns (``score=None``) so they carry no
    threshold and must survive ``--evaluators`` filtering. The graded suite is
    kept first and untouched; the reporters are only appended, deduplicated by
    name against the already-chosen evaluators.
    """
    chosen = list(evaluators)
    names = {fn.__name__ for fn in chosen}
    return chosen + [fn for fn in column_reporters if fn.__name__ not in names]


def threshold_for(key: str, thresholds: dict[str, float]) -> float | None:
    """Configured pass threshold for an evaluator key, or None if unconfigured."""
    return thresholds.get(key)


def _row_passed(
    key: str, mean_score: float, thresholds: dict[str, float], lower_is_better: frozenset[str],
) -> bool | None:
    """Did this metric pass? ``None`` when no threshold is configured."""
    threshold = threshold_for(key, thresholds)
    if threshold is None:
        return None
    if key in lower_is_better:
        return mean_score <= threshold
    return mean_score >= threshold


def gate(
    scores: dict[str, list[float]],
    thresholds: dict[str, float],
    lower_is_better: frozenset[str] = frozenset(),
) -> bool:
    """Did every graded metric meet its threshold? Non-printing counterpart of
    :func:`print_score_table`, so a caller can decide pass/fail without rendering.

    An empty ``scores`` dict is a FAIL: nothing was graded.
    """
    if not scores:
        return False
    for key, score_list in scores.items():
        mean_score = sum(score_list) / len(score_list) if score_list else 0.0
        if _row_passed(key, mean_score, thresholds, lower_is_better) is not True:
            return False
    return True


def print_score_table(
    scores: dict[str, list[float]],
    thresholds: dict[str, float],
    lower_is_better: frozenset[str] = frozenset(),
    *,
    title: str = "EVALUATION SUMMARY",
    note: str | None = None,
) -> bool:
    """Print a per-evaluator mean/threshold table; return True if all passed.

    An empty ``scores`` dict fails: nothing was graded, which is not a pass.
    """
    print("\n" + "=" * 64)
    print(title)
    print("=" * 64)
    if note:
        print(note)
        print("-" * 64)

    if not scores:
        print("  No evaluator scores were produced — nothing was graded.")
        print("=" * 64)
        print("  Overall: FAIL")
        print("=" * 64)
        return False

    all_pass = True
    for key, score_list in sorted(scores.items()):
        mean_score = sum(score_list) / len(score_list) if score_list else 0.0
        threshold = threshold_for(key, thresholds)
        passed = _row_passed(key, mean_score, thresholds, lower_is_better)

        if passed is None:
            # Unknown key: no threshold to judge against. Fail loudly rather
            # than silently treating it as threshold 0.0.
            all_pass = False
            print(f"  {key:30s}  mean={mean_score:.4f}  threshold=  n/a  "
                  "[FAIL — no threshold configured]")
            continue

        if not passed:
            all_pass = False
        status = "PASS" if passed else "FAIL"
        print(f"  {key:30s}  mean={mean_score:.4f}  "
              f"threshold={threshold:.2f}  [{status}]  n={len(score_list)}")

    print("=" * 64)
    print(f"  Overall: {'PASS' if all_pass else 'FAIL'}")
    print("=" * 64)
    return all_pass
