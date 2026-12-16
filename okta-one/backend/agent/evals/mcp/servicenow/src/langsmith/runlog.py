"""Local, unversioned log of experiment runs — shared by every case.

Why this exists
───────────────
A run's experiment id is printed once and then scrolls away. Recovering it
afterwards means digging through terminal history or the LangSmith UI, which is
exactly the friction that makes ``--split`` tedious: combining four parts needs
four ids, and ``--merge-experiments`` is useless without them.

This appends one JSON record per run to ``<case>/logs/runs.json`` (gitignored),
so it is a personal control file and never a diff. It is kept out of
``results/`` deliberately: ``results/`` holds the *output* of a finished command
and gets cleared out, while this file is *input* to later ones — ``--list-runs``
and ``--merge-experiments last:N`` both read it.

Shape
─────
A single object, so the file stays greppable and hand-editable::

    {
      "runs": [
        {
          "logged_at": "2026-10-09T08:12:03Z",
          "kind": "split",                  # run | split | combined | rerun
          "dataset": "hr-case-train",
          "split": "p2/4",                  # null when the whole set ran
          "rows": 77,
          "experiment_id": "…",
          "experiment_name": "…",
          "scores": {"hr_case_outcome": {"mean": 0.81, "n": 63}},
          "passed": false,
          "url": "https://…/compare?selectedSessions=…",
          "combined_from": null             # set on kind="combined"
        }
      ]
    }

Writes are best-effort: a log failure must never fail a run that already cost
real MCP calls, so every error is swallowed with a warning.

``url`` is only populated where the caller already has it (the combine path,
which reads the project back anyway). Filling it in for a plain run would mean an
extra LangSmith round-trip purely for bookkeeping, so the record carries the
experiment id instead and the UI is one paste away.
"""
from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Sequence

RUN_LOG_NAME = "runs.json"

# Keep the file bounded; oldest records are dropped first. Override with
# EVAL_RUN_LOG_MAX for a longer history.
_DEFAULT_MAX_RECORDS = 200


def run_log_path(logs_dir: Path) -> Path:
    """Where the log lives. ``EVAL_RUN_LOG`` overrides it outright."""
    override = (os.environ.get("EVAL_RUN_LOG") or "").strip().strip('"').strip("'")
    return Path(override) if override else Path(logs_dir) / RUN_LOG_NAME


def _max_records() -> int:
    raw = (os.environ.get("EVAL_RUN_LOG_MAX") or "").strip()
    return int(raw) if raw.isdigit() and int(raw) > 0 else _DEFAULT_MAX_RECORDS


def _summarize(scores: dict[str, Sequence[float]] | None) -> dict[str, dict[str, Any]]:
    """Collapse ``{key: [scores]}`` into ``{key: {mean, n}}``.

    The raw per-row scores are already in LangSmith; what a reader wants from a
    control file is the headline plus the denominator, because ``n`` is how you
    notice a run that silently skipped half its rows.
    """
    out: dict[str, dict[str, Any]] = {}
    for key, values in (scores or {}).items():
        nums = [v for v in values if isinstance(v, (int, float))]
        if nums:
            out[key] = {"mean": round(sum(nums) / len(nums), 4), "n": len(nums)}
    return out


def read_runs(logs_dir: Path) -> list[dict]:
    """Every logged record, oldest first. Missing or malformed file -> ``[]``."""
    path = run_log_path(logs_dir)
    if not path.exists():
        return []
    try:
        data = json.loads(path.read_text())
    except (json.JSONDecodeError, OSError):
        return []
    runs = data.get("runs") if isinstance(data, dict) else data
    return [r for r in runs if isinstance(r, dict)] if isinstance(runs, list) else []


def log_run(
    logs_dir: Path,
    *,
    kind: str,
    experiment_id: str | None,
    experiment_name: str | None = None,
    dataset: str | None = None,
    split: str | None = None,
    rows: int | None = None,
    scores: dict[str, Sequence[float]] | None = None,
    passed: bool | None = None,
    url: str | None = None,
    combined_from: Sequence[str] | None = None,
    extra: dict | None = None,
    log: Callable[[str], None] = print,
    log_prefix: str = "[runlog]",
) -> Path | None:
    """Append one record. Returns the path written, or None if logging failed.

    Never raises: the run already happened, and losing the bookkeeping must not
    turn a completed run into a failed command.
    """
    path = run_log_path(logs_dir)
    record = {
        "logged_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "kind": kind,
        "dataset": dataset,
        "split": split,
        "rows": rows,
        "experiment_id": str(experiment_id) if experiment_id else None,
        "experiment_name": experiment_name,
        "scores": _summarize(scores),
        "passed": passed,
        "url": url,
        "combined_from": [str(i) for i in combined_from] if combined_from else None,
    }
    if extra:
        record.update(extra)

    try:
        runs = read_runs(logs_dir)
        runs.append(record)
        limit = _max_records()
        if len(runs) > limit:
            runs = runs[-limit:]
        path.parent.mkdir(parents=True, exist_ok=True)
        # Write via a temp file so an interrupted write cannot truncate history.
        tmp = path.with_suffix(path.suffix + ".tmp")
        tmp.write_text(json.dumps({"runs": runs}, indent=2) + "\n")
        tmp.replace(path)
    except OSError as exc:
        log(f"{log_prefix} WARNING: could not write {path}: {exc}")
        return None
    return path


def format_runs(runs: Sequence[dict], *, limit: int | None = None) -> str:
    """Render records as a table — what ``--list-runs`` prints."""
    rows = list(runs)[-limit:] if limit else list(runs)
    if not rows:
        return "No runs logged yet."

    def _primary(record: dict) -> str:
        scores = record.get("scores") or {}
        # Prefer the suite's headline metric when present; else the first key.
        for key in scores:
            if key.endswith("_outcome"):
                return f"{scores[key]['mean']:.3f} (n={scores[key]['n']})"
        if scores:
            key = next(iter(scores))
            return f"{key}={scores[key]['mean']:.3f} (n={scores[key]['n']})"
        return "—"

    header = f"{'when':<20} {'kind':<9} {'dataset':<16} {'split':<8} {'rows':>5}  {'outcome':<18} {'experiment_id'}"
    lines = [header, "-" * len(header)]
    for record in rows:
        lines.append(
            f"{(record.get('logged_at') or '')[:19]:<20} "
            f"{(record.get('kind') or '')[:9]:<9} "
            f"{(record.get('dataset') or '-')[:16]:<16} "
            f"{(record.get('split') or '-')[:8]:<8} "
            f"{(record.get('rows') if record.get('rows') is not None else '-'):>5}  "
            f"{_primary(record):<18} "
            f"{record.get('experiment_id') or '-'}"
        )
    return "\n".join(lines)
