"""Generic LangSmith experiment plumbing — mechanism, no policy.

Read an experiment's rows, copy rows between experiments, merge two experiments,
download rows + feedback as JSON. Nothing here knows what a "failed" row means,
which evaluators matter, or where output should land — callers decide that.

The policy built on top of it lives in the sibling ``rerun.py`` and
``download.py``: which feedback comments mean "retry", where results land, which
evaluators re-grade.

Why copying is how a merge works
────────────────────────────────
LangSmith has no server-side "copy experiment" operation. A merged experiment is
therefore built by re-creating each row as a fresh root run that points at the
same ``reference_example_id`` — that pointer is what makes LangSmith render the
run as that dataset row. Evaluator verdicts are feedback, so they are re-attached
to the new run ids afterwards.
"""
from __future__ import annotations

import json
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Iterable

from langsmith import Client

# list_feedback(run_ids=[...]) puts the ids in the query string; batch to keep
# the URL bounded.
_FEEDBACK_BATCH = 100


# ── Reading ──────────────────────────────────────────────────────────────────
def root_runs(client: Client, experiment_id: str) -> list:
    """Every root run in an experiment — one per dataset row that executed."""
    return list(client.list_runs(project_id=experiment_id, is_root=True))


def dataset_rows(client: Client, experiment_id: str) -> list:
    """Root runs that point at a dataset example.

    Rows without a ``reference_example_id`` are not dataset rows (ad-hoc traces
    that landed in the project) and are skipped by every caller here.
    """
    return [
        run for run in root_runs(client, experiment_id)
        if getattr(run, "reference_example_id", None)
    ]


def feedback_by_run(client: Client, run_ids: Iterable[str]) -> dict[str, list]:
    """Map ``run_id -> [Feedback]`` for the given runs, batched."""
    out: dict[str, list] = {}
    ids = list(run_ids)
    for i in range(0, len(ids), _FEEDBACK_BATCH):
        for fb in client.list_feedback(run_ids=ids[i:i + _FEEDBACK_BATCH]):
            out.setdefault(str(fb.run_id), []).append(fb)
    return out


@dataclass(frozen=True)
class RowMatch:
    """A dataset row whose evaluator feedback matched a caller-supplied comment."""
    example_id: str
    run_id: str
    comment: str          # the needle that matched, not the full feedback text
    inputs: dict = field(default_factory=dict)


def find_rows_by_feedback_comment(
    client: Client, experiment_id: str, comments: Iterable[str],
) -> dict[str, RowMatch]:
    """Map ``example_id -> RowMatch`` for rows whose feedback contains any comment.

    Matching is **substring**, because evaluators typically append a raw error to
    a fixed prefix (``"Agent error — skipping. <detail>"``). The first matching
    feedback per run wins. Callers supply the needles, which is the policy half.
    """
    runs_by_id = {str(run.id): run for run in root_runs(client, experiment_id)}
    if not runs_by_id:
        return {}

    needles = [c.strip() for c in comments if c and c.strip()]
    matched: dict[str, str] = {}
    run_ids = list(runs_by_id)
    for i in range(0, len(run_ids), _FEEDBACK_BATCH):
        for fb in client.list_feedback(run_ids=run_ids[i:i + _FEEDBACK_BATCH]):
            comment = (fb.comment or "").strip()
            hit = next((n for n in needles if n in comment), None)
            if hit is not None:
                matched.setdefault(str(fb.run_id), hit)

    out: dict[str, RowMatch] = {}
    for run_id, hit in matched.items():
        run = runs_by_id.get(run_id)
        if run is None or not getattr(run, "reference_example_id", None):
            continue
        out[str(run.reference_example_id)] = RowMatch(
            example_id=str(run.reference_example_id),
            run_id=run_id,
            comment=hit,
            inputs=dict(run.inputs or {}),
        )
    return out


def experiment_url(session, dataset_id) -> str:
    """Best-effort LangSmith compare-view URL for a tracer session."""
    base = getattr(session, "url", None)
    if base and dataset_id:
        org_root, _, _ = base.partition("/projects/p/")
        return f"{org_root}/datasets/{dataset_id}/compare?selectedSessions={session.id}"
    return base or f"(experiment id {session.id})"


# ── Copying / merging ────────────────────────────────────────────────────────
def copy_run_into_experiment(client: Client, run, project_name: str) -> uuid.UUID:
    """Re-post one experiment row as a fresh root run in ``project_name``.

    Returns the new run id so the caller can re-attach the original feedback.
    Provenance is recorded in the new run's metadata.
    """
    new_id = uuid.uuid4()
    start = getattr(run, "start_time", None) or datetime.now(timezone.utc)
    extra = dict(getattr(run, "extra", None) or {})
    metadata = dict(extra.get("metadata") or {})
    metadata["copied_from_run_id"] = str(run.id)
    metadata["copied_from_experiment_id"] = str(getattr(run, "session_id", "") or "")
    extra["metadata"] = metadata

    client.create_run(
        getattr(run, "name", None) or "target",
        getattr(run, "inputs", None) or {},
        getattr(run, "run_type", None) or "chain",
        id=new_id,
        trace_id=new_id,
        dotted_order=start.strftime("%Y%m%dT%H%M%S%fZ") + str(new_id),
        project_name=project_name,
        reference_example_id=getattr(run, "reference_example_id", None),
        outputs=getattr(run, "outputs", None) or {},
        error=getattr(run, "error", None),
        start_time=start,
        end_time=getattr(run, "end_time", None),
        extra=extra,
        tags=list(getattr(run, "tags", None) or []),
    )
    return new_id


@dataclass(frozen=True)
class MergeResult:
    """Outcome of :func:`merge_experiments`. Scoring/pass-fail is the caller's job."""
    merged_name: str
    merged_id: str
    dataset_id: str | None
    kept: int              # rows carried over from the source experiment
    replaced: int          # rows taken from the re-run experiment instead
    scores: dict[str, list[float]]
    url: str


def merge_experiments(
    client: Client,
    source_experiment_id: str,
    rerun_experiment_id: str,
    *,
    log: Callable[[str], None] = print,
) -> MergeResult:
    """Build a new experiment = every source row, re-run rows swapped in.

    The source experiment is left untouched. Rows are matched by
    ``reference_example_id``: any dataset row present in the re-run experiment
    replaces its source counterpart; every other source row is carried over
    as-is, with its evaluator feedback.

    Returns the aggregated scores rather than judging them — thresholds are
    suite-specific policy.
    """
    source = client.read_project(project_id=source_experiment_id)
    dataset_id = getattr(source, "reference_dataset_id", None)

    fresh = dataset_rows(client, rerun_experiment_id)
    replaced = {str(run.reference_example_id) for run in fresh}
    kept = [
        run for run in dataset_rows(client, source_experiment_id)
        if str(run.reference_example_id) not in replaced
    ]

    merged_name = f"{source.name}-merged-{uuid.uuid4().hex[:8]}"
    client.create_project(
        project_name=merged_name,
        reference_dataset_id=dataset_id,
        description=(
            f"Rows carried over from '{source.name}' ({source_experiment_id}) with "
            f"{len(replaced)} row(s) re-executed in experiment {rerun_experiment_id}."
        ),
        metadata={
            "merged_from_experiment_id": str(source_experiment_id),
            "rerun_experiment_id": str(rerun_experiment_id),
            "replaced_example_ids": sorted(replaced),
        },
    )
    log(f"\n[merge] New experiment: {merged_name}")
    log(f"[merge]   carried over : {len(kept)} row(s) from {source.name}")
    log(f"[merge]   re-executed  : {len(fresh)} row(s)")

    rows = kept + fresh
    if not rows:
        log("[merge] Neither experiment has dataset rows — merged experiment is empty.")
        merged = client.read_project(project_name=merged_name)
        return MergeResult(
            merged_name=merged_name, merged_id=str(merged.id), dataset_id=dataset_id,
            kept=0, replaced=0, scores={}, url=experiment_url(merged, dataset_id),
        )

    feedback = feedback_by_run(client, [str(run.id) for run in rows])

    copied: list[tuple[uuid.UUID, list]] = []
    scores: dict[str, list[float]] = {}
    for run in rows:
        new_id = copy_run_into_experiment(client, run, merged_name)
        fbs = feedback.get(str(run.id), [])
        copied.append((new_id, fbs))
        # One score per (run, key). LangSmith occasionally writes a feedback row
        # twice, and counting both inflates n above the row count and skews the
        # mean toward the duplicated rows — the same dedup analyze_experiment.py
        # applies when it reads these experiments back.
        seen: set[str] = set()
        for fb in fbs:
            if fb.score is not None and fb.key not in seen:
                seen.add(fb.key)
                scores.setdefault(fb.key, []).append(fb.score)

    # Runs must exist server-side before feedback can reference them.
    client.flush()
    for new_id, fbs in copied:
        for fb in fbs:
            client.create_feedback(
                new_id,
                key=fb.key,
                score=fb.score,
                value=fb.value,
                comment=fb.comment,
                correction=fb.correction,
            )
    client.flush()

    merged = client.read_project(project_name=merged_name)
    return MergeResult(
        merged_name=merged_name,
        merged_id=str(merged.id),
        dataset_id=str(dataset_id) if dataset_id else None,
        kept=len(kept),
        replaced=len(fresh),
        scores=scores,
        url=experiment_url(merged, dataset_id),
    )


@dataclass(frozen=True)
class CombineResult:
    """Outcome of :func:`combine_experiments`. Scoring/pass-fail is the caller's job."""
    merged_name: str
    merged_id: str
    dataset_id: str | None
    rows: int                        # rows in the combined experiment
    per_source: dict[str, int]       # experiment_id -> rows contributed
    duplicates: int                  # rows dropped because a later source repeated them
    scores: dict[str, list[float]]
    url: str


def combine_experiments(
    client: Client,
    experiment_ids: Iterable[str],
    *,
    name_prefix: str | None = None,
    log: Callable[[str], None] = print,
) -> CombineResult:
    """Build one experiment from N peer experiments covering disjoint rows.

    The split sibling of :func:`merge_experiments`: that one has source/re-run
    semantics (later wins, by design), this one treats the inputs as equal parts
    of a single run and expects them not to overlap. Where they do overlap, the
    FIRST occurrence wins and the rest are counted in ``duplicates`` — the
    opposite of the re-run rule, because here a repeat means the same part was
    run twice and the earlier result is as good as the later one.

    All inputs must point at the same dataset; mixing datasets would produce an
    experiment whose rows cannot be compared.
    """
    ids = [str(i).strip() for i in experiment_ids if str(i).strip()]
    if len(ids) < 2:
        raise ValueError(f"need at least 2 experiment ids to combine, got {len(ids)}")

    sources = [client.read_project(project_id=i) for i in ids]
    dataset_ids = {
        str(getattr(s, "reference_dataset_id", None)) for s in sources
        if getattr(s, "reference_dataset_id", None)
    }
    if len(dataset_ids) > 1:
        raise ValueError(
            "cannot combine experiments from different datasets: "
            + ", ".join(sorted(dataset_ids))
        )
    dataset_id = getattr(sources[0], "reference_dataset_id", None)

    rows: list = []
    per_source: dict[str, int] = {}
    seen: set[str] = set()
    duplicates = 0
    for exp_id, source in zip(ids, sources):
        taken = 0
        for run in dataset_rows(client, exp_id):
            key = str(run.reference_example_id)
            if key in seen:
                duplicates += 1
                continue
            seen.add(key)
            rows.append(run)
            taken += 1
        per_source[exp_id] = taken
        log(f"[combine]   {source.name} ({exp_id}): {taken} row(s)")

    prefix = name_prefix or sources[0].name
    merged_name = f"{prefix}-combined-{uuid.uuid4().hex[:8]}"
    client.create_project(
        project_name=merged_name,
        reference_dataset_id=dataset_id,
        description=(
            f"Combined {len(ids)} experiment(s) into one view: {len(rows)} row(s)."
            + (f" Dropped {duplicates} duplicate row(s)." if duplicates else "")
        ),
        metadata={
            "combined_from_experiment_ids": ids,
            "combined_row_counts": per_source,
            "combined_duplicate_rows": duplicates,
        },
    )
    log(f"\n[combine] New experiment: {merged_name}")
    log(f"[combine]   total rows : {len(rows)}")
    if duplicates:
        log(f"[combine]   duplicates : {duplicates} (first occurrence kept)")

    if not rows:
        merged = client.read_project(project_name=merged_name)
        log("[combine] No dataset rows in any input — combined experiment is empty.")
        return CombineResult(
            merged_name=merged_name, merged_id=str(merged.id),
            dataset_id=str(dataset_id) if dataset_id else None,
            rows=0, per_source=per_source, duplicates=duplicates, scores={},
            url=experiment_url(merged, dataset_id),
        )

    feedback = feedback_by_run(client, [str(run.id) for run in rows])

    copied: list[tuple[uuid.UUID, list]] = []
    scores: dict[str, list[float]] = {}
    for run in rows:
        new_id = copy_run_into_experiment(client, run, merged_name)
        fbs = feedback.get(str(run.id), [])
        copied.append((new_id, fbs))
        # Same per-(run, key) dedup as merge_experiments: a feedback row written
        # twice would otherwise push n above the row count and skew the mean.
        seen_keys: set[str] = set()
        for fb in fbs:
            if fb.score is not None and fb.key not in seen_keys:
                seen_keys.add(fb.key)
                scores.setdefault(fb.key, []).append(fb.score)

    client.flush()
    for new_id, fbs in copied:
        for fb in fbs:
            client.create_feedback(
                new_id,
                key=fb.key,
                score=fb.score,
                value=fb.value,
                comment=fb.comment,
                correction=fb.correction,
            )
    client.flush()

    merged = client.read_project(project_name=merged_name)
    return CombineResult(
        merged_name=merged_name,
        merged_id=str(merged.id),
        dataset_id=str(dataset_id) if dataset_id else None,
        rows=len(rows),
        per_source=per_source,
        duplicates=duplicates,
        scores=scores,
        url=experiment_url(merged, dataset_id),
    )


# ── Downloading ──────────────────────────────────────────────────────────────
def download_experiment(
    client: Client,
    experiment_id: str,
    output_dir: Path,
    *,
    log: Callable[[str], None] = print,
) -> Path:
    """Write every root run + its evaluator feedback to ``<output_dir>/<id>.json``.

    ``experiment_id`` is the LangSmith project (tracer-session) id from the
    experiment URL. ``output_dir`` is explicit — this module has no default
    location, since "where results live" is a per-suite decision.
    """
    project = client.read_project(project_id=experiment_id)
    dataset_id = getattr(project, "reference_dataset_id", None)

    runs = root_runs(client, experiment_id)
    log(f"[download] Experiment: {project.name} ({experiment_id})")
    log(f"[download] Root runs: {len(runs)}")

    feedback = feedback_by_run(client, [str(run.id) for run in runs])

    rows = []
    for run in runs:
        row = json.loads(run.model_dump_json())
        row["feedback"] = [
            json.loads(fb.model_dump_json()) for fb in feedback.get(str(run.id), [])
        ]
        rows.append(row)

    payload = {
        "experiment_id": str(experiment_id),
        "experiment_name": project.name,
        "dataset_id": str(dataset_id) if dataset_id else None,
        "run_count": len(rows),
        "runs": rows,
    }

    output_dir.mkdir(parents=True, exist_ok=True)
    out_path = output_dir / f"{experiment_id}.json"
    out_path.write_text(json.dumps(payload, indent=2, default=str))

    log(f"[download] Wrote {len(rows)} run(s) to {out_path}")
    return out_path
