"""Finding a dataset's most recent complete set of split experiments.

Why this exists
───────────────
``--merge-experiments`` needs the ids of every part of a split run. Typing four
UUIDs is the friction the run log was meant to remove, and ``last:N`` only
removes it when the parts were the last N things you ran. In practice they are
not: a real session alternates datasets while waiting on a cookie refresh, so
the log reads p1/train, p1/test, p2/train, p2/test, … and ``last:4`` picks two
parts of each. ``combine_experiments`` refuses that (mixed datasets), which is
the right answer to the wrong question.

So resolution is by dataset instead: name the dataset, and the most recent run of
each of its parts is what gets merged.

What "most recent" means
────────────────────────
The newest logged split run for the dataset fixes both the concrete dataset name
(``train`` → whichever of ``hr-case-train``/``hr-case-train-v4`` you last ran)
and the part count ``N``. Walking backwards from there, the first record seen for
each part index wins, so re-running p3 and merging again picks up the new p3 and
leaves the others alone.

Completeness is checked *before* anything is created: a missing part is a
``SplitSet`` that reports it, never a merge over three quarters of a dataset
silently presented as a full-dataset score.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Sequence

from evals.mcp.servicenow.src.langsmith.examples import parse_split_spec


@dataclass(frozen=True)
class SplitSet:
    """The runs that cover one dataset's ``pN/M`` partition, newest per part."""

    dataset: str
    total: int
    # part index (1-based) -> the run-log record that covers it
    parts: dict[int, dict]

    @property
    def missing(self) -> list[int]:
        return [i for i in range(1, self.total + 1) if i not in self.parts]

    @property
    def complete(self) -> bool:
        return not self.missing

    @property
    def experiment_ids(self) -> list[str]:
        """Ids in part order, deduplicated.

        One record can cover several parts (``--split p1,p2/4``), so the same id
        may answer for more than one index — ``combine_experiments`` must not be
        handed it twice.
        """
        out: list[str] = []
        for i in sorted(self.parts):
            experiment_id = str(self.parts[i].get("experiment_id") or "")
            if experiment_id and experiment_id not in out:
                out.append(experiment_id)
        return out

    @property
    def rows(self) -> int:
        """Rows across the set, counting each experiment once."""
        seen: set[str] = set()
        total = 0
        for i in sorted(self.parts):
            record = self.parts[i]
            experiment_id = str(record.get("experiment_id") or "")
            if experiment_id in seen:
                continue
            seen.add(experiment_id)
            total += int(record.get("rows") or 0)
        return total

    def describe(self, *, expected_rows: int | None = None) -> str:
        """The preflight table, printed before a merge is attempted."""
        lines = [f"{self.dataset}, {self.total} part(s)"]
        for i in range(1, self.total + 1):
            record = self.parts.get(i)
            if record is None:
                lines.append(f"  p{i}/{self.total}  MISSING — not in the run log")
                continue
            lines.append(
                f"  p{i}/{self.total}  {str(record.get('rows') or '?'):>4} rows  "
                f"{record.get('experiment_id')}  "
                f"{(record.get('logged_at') or '')[:19]}"
            )
        summary = f"  total {self.rows} row(s)"
        if expected_rows is not None:
            summary += (
                f" = dataset size ✓" if self.rows == expected_rows
                else f" but the dataset holds {expected_rows} — "
                     "a part was run with --limit, or the dataset changed"
            )
        lines.append(summary)
        return "\n".join(lines)


def latest_split_set(
    runs: Sequence[dict],
    dataset_matches: Callable[[str], bool],
) -> SplitSet | None:
    """The newest split set for the first matching dataset, or None if none ran.

    ``dataset_matches`` decides which logged dataset names count — an exact name
    for ``hr-case-train-v4``, a family test for an alias like ``train``.
    """
    # Parse up front and drop what can't be read: a hand-edited record must not
    # be able to hide the campaign it sits next to.
    candidates: list[tuple[dict, list[int], int]] = []
    for record in runs:
        if record.get("kind") != "split" or not record.get("experiment_id"):
            continue
        if not dataset_matches(str(record.get("dataset") or "")):
            continue
        try:
            indices, total = parse_split_spec(str(record.get("split") or ""))
        except ValueError:
            continue
        candidates.append((record, indices, total))

    if not candidates:
        return None

    # The newest readable run fixes the dataset and the part count. Everything
    # older that disagrees about either is a previous campaign, not a part of
    # this one.
    newest, _, total = candidates[-1]
    dataset = str(newest.get("dataset") or "")

    parts: dict[int, dict] = {}
    for record, indices, record_total in reversed(candidates):
        if record_total != total or str(record.get("dataset") or "") != dataset:
            continue
        for index in indices:
            if 1 <= index <= total:
                parts.setdefault(index, record)
        if len(parts) == total:
            break

    return SplitSet(dataset=dataset, total=total, parts=parts)
