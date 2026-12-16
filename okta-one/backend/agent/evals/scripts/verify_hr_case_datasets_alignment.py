"""
Verify that the HR case train/test datasets agree across the three places
they live:

  1. ai-agents-2/okta_mcp_servers/servicenow-mcp (ground truth — hand-edited)
  2. this repo's local CSV copies (dataset/prepare_hr_case_{train,test}.csv)
  3. the uploaded LangSmith datasets (hr-case-train / hr-case-test) that
     run_hr_case.py and run_local.py actually read from

The three can drift independently: ground truth gets hand-edited in
ai-agents-2, the local CSV is a point-in-time pull from it, and the LangSmith
dataset is a point-in-time upload of the local CSV. This diffs all three
pairwise, per split, so a stale copy or upload is caught before it silently
skews an eval run.

Column naming differs cosmetically between sources: ai-agents-2 uses
hr_service/original_hr_service, this repo's CSVs use form_name/
original_form_name for the same fields. Both are accepted and compared under
one canonical name.

Run:
    cd backend/agent
    ./.venv/bin/python evals/scripts/verify_hr_case_datasets_alignment.py

Exit codes:
    0 = all three sources agree on both splits
    1 = at least one mismatched/missing/extra row found
    2 = infrastructure error (ground-truth repo not found, LangSmith auth, ...)
"""
from __future__ import annotations

import csv
import sys
from pathlib import Path

_AGENT_DIR = Path(__file__).resolve().parent.parent.parent  # evals/scripts/ -> evals/ -> agent/

# Load .env before any `evals.*` import: evals.auth reads OKTA_CLIENT_ID into a
# module-level constant at import time, so importing evals.langsmith_client
# (which imports evals.auth) before the .env is loaded freezes it empty for
# the rest of the process — the Okta authorize call then 400s with client_id=.
_env_path = _AGENT_DIR / ".env"
if _env_path.exists():
    from dotenv import load_dotenv
    load_dotenv(dotenv_path=_env_path, override=False)

sys.path.insert(0, str(_AGENT_DIR))

from evals.langsmith_client import get_client

_LOCAL_DATASET_DIR = _AGENT_DIR / "evals" / "mcp" / "servicenow" / "hr_case" / "dataset"
# Sibling checkout layout: ~/projects/{okta-one,ai-agents-2}/...
_GROUND_TRUTH_DIR = (
    _AGENT_DIR.parent.parent.parent / "ai-agents-2" / "okta_mcp_servers"
    / "servicenow-mcp" / "evals" / "hr_case" / "datasets"
)
_MAX_DIFFS_PRINTED = 10

SPLITS = {
    "train": {"csv": "prepare_hr_case_train.csv", "langsmith": "hr-case-train"},
    "test": {"csv": "prepare_hr_case_test.csv", "langsmith": "hr-case-test"},
}

# Same field, different name per source.
_ALIASES = {"form_name": "hr_service", "original_form_name": "original_hr_service"}


def _field(row: dict, name: str) -> str:
    for key in (name, _ALIASES.get(name, name)):
        value = row.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
    return ""


def _canonical(row: dict) -> dict:
    """Normalize one row (CSV dict or LangSmith example inputs) to a comparable shape."""
    raw_ids = row.get("expected_ids") or ""
    if isinstance(raw_ids, str):
        ids = [x.strip() for x in raw_ids.split("|") if x.strip()]
    else:
        ids = [str(x).strip() for x in raw_ids if str(x).strip()]
    return {
        "snow_form_exists": _field(row, "snow_form_exists").upper(),
        "expected_status": (row.get("expected_status") or "matched").strip(),
        "expected_ids": tuple(sorted(ids)),
        "service_name": _field(row, "form_name"),
        "original_id": _field(row, "original_id"),
        "original_service_name": _field(row, "original_form_name"),
        "ambiguous_question": _field(row, "ambiguous_question").lower(),
    }


def _load_csv(path: Path) -> dict[str, dict]:
    if not path.exists():
        raise FileNotFoundError(f"CSV not found: {path}")
    out: dict[str, dict] = {}
    with path.open(newline="", encoding="utf-8") as fh:
        for raw in csv.DictReader(fh):
            question = (raw.get("question") or "").strip()
            if question:
                out[question] = _canonical(raw)
    return out


def _load_langsmith(client, dataset_name: str) -> dict[str, dict]:
    out: dict[str, dict] = {}
    for ex in client.list_examples(dataset_name=dataset_name):
        inputs = ex.inputs or {}
        question = (inputs.get("question") or "").strip()
        if question:
            out[question] = _canonical(inputs)
    return out


def _diff_pair(rows_a: dict, rows_b: dict) -> dict:
    keys_a, keys_b = set(rows_a), set(rows_b)
    shared = keys_a & keys_b
    field_mismatches = []
    for question in sorted(shared):
        ra, rb = rows_a[question], rows_b[question]
        changed = {f: (ra[f], rb[f]) for f in ra if ra[f] != rb[f]}
        if changed:
            field_mismatches.append((question, changed))
    return {
        "only_in_a": sorted(keys_a - keys_b),
        "only_in_b": sorted(keys_b - keys_a),
        "field_mismatches": field_mismatches,
    }


def _print_diff(label_a: str, label_b: str, diff: dict) -> bool:
    """Print one pairwise diff. Returns True if the pair is fully aligned."""
    aligned = True

    def _print_list(title: str, items: list[str]) -> None:
        nonlocal aligned
        if not items:
            return
        aligned = False
        print(f"  {title}: {len(items)}")
        for q in items[:_MAX_DIFFS_PRINTED]:
            print(f"    - {q[:90]}")
        if len(items) > _MAX_DIFFS_PRINTED:
            print(f"    ... and {len(items) - _MAX_DIFFS_PRINTED} more")

    _print_list(f"only in {label_a}", diff["only_in_a"])
    _print_list(f"only in {label_b}", diff["only_in_b"])

    mismatches = diff["field_mismatches"]
    if mismatches:
        aligned = False
        print(f"  field mismatches: {len(mismatches)}")
        for question, changed in mismatches[:_MAX_DIFFS_PRINTED]:
            print(f"    - {question[:80]}")
            for field, (va, vb) in changed.items():
                print(f"        {field}: {label_a}={va!r} vs {label_b}={vb!r}")
        if len(mismatches) > _MAX_DIFFS_PRINTED:
            print(f"    ... and {len(mismatches) - _MAX_DIFFS_PRINTED} more")

    if aligned:
        print(f"  {label_a} == {label_b}: aligned")
    return aligned


def verify_split(client, split: str) -> bool:
    cfg = SPLITS[split]
    ground_truth = _load_csv(_GROUND_TRUTH_DIR / cfg["csv"])
    local = _load_csv(_LOCAL_DATASET_DIR / cfg["csv"])
    langsmith = _load_langsmith(client, cfg["langsmith"])

    print(f"\n{'=' * 70}")
    print(f"SPLIT: {split}")
    print(f"{'=' * 70}")
    print(f"  ground truth (ai-agents-2) : {len(ground_truth)} rows")
    print(f"  local copy (okta-one)      : {len(local)} rows")
    print(f"  LangSmith ({cfg['langsmith']}) : {len(langsmith)} rows")

    pairs = [
        ("ground_truth", ground_truth, "okta-one", local),
        ("ground_truth", ground_truth, "langsmith", langsmith),
        ("okta-one", local, "langsmith", langsmith),
    ]
    aligned = True
    for label_a, rows_a, label_b, rows_b in pairs:
        print(f"\n-- {label_a} vs {label_b} --")
        diff = _diff_pair(rows_a, rows_b)
        if not _print_diff(label_a, label_b, diff):
            aligned = False
    return aligned


def main() -> None:
    try:
        if not _GROUND_TRUTH_DIR.exists():
            raise FileNotFoundError(f"Ground-truth dir not found: {_GROUND_TRUTH_DIR}")
        client = get_client()
        all_aligned = True
        for split in ("train", "test"):
            if not verify_split(client, split):
                all_aligned = False
    except KeyboardInterrupt:
        print("\n[verify] Interrupted.")
        sys.exit(130)
    except Exception as exc:  # noqa: BLE001
        print(f"\n[verify] Infrastructure error: {exc}")
        sys.exit(2)

    print(f"\n{'=' * 70}")
    print(f"Overall: {'ALIGNED' if all_aligned else 'MISALIGNED'}")
    print(f"{'=' * 70}")
    sys.exit(0 if all_aligned else 1)


if __name__ == "__main__":
    main()
