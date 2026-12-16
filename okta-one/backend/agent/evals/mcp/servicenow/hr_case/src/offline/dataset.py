"""CSV row loading + validation for the HR-case dataset.

The package is still called ``offline`` for history: it held the CSV front-end
(``eval_e2e.py``), which was removed once ``run_hr_case.py`` covered every
workflow. This loader stayed because it is not an offline concern — it is the
single source of truth for validating ``expected_status`` / ``expected_ids``,
and ``evals/datasets/create.py`` reads it when uploading the CSVs *to*
LangSmith, so a malformed row fails at upload time rather than mid-run.
``scripts/hr_case_chat.py`` reads it to replay one row interactively.
"""
from __future__ import annotations

import csv
from pathlib import Path

from evals.mcp.servicenow.hr_case.src.core.models import Row
from evals.mcp.servicenow.hr_case.src.core.paths import DATASET_DIR

DATASET_ALIASES = {
    "train": DATASET_DIR / "prepare_hr_case_train.csv",
    "test": DATASET_DIR / "prepare_hr_case_test.csv",
}
DEFAULT_DATASET = DATASET_ALIASES["train"]
_VALID_EXPECTED_STATUS = {"matched", "needs_clarification", "no_match", "redirect_to_people_portal"}
_NO_ID_STATUS = {"no_match", "redirect_to_people_portal"}


def load_rows(path: Path) -> list[Row]:
    if not path.exists():
        raise FileNotFoundError(f"Dataset not found: {path}")
    rows: list[Row] = []
    with path.open(newline="", encoding="utf-8") as fh:
        reader = csv.DictReader(fh)
        required = {"snow_form_exists", "question", "expected_status", "expected_ids"}
        missing = required - set(reader.fieldnames or [])
        if missing:
            raise ValueError(f"CSV missing required columns: {sorted(missing)}")
        for line_no, raw in enumerate(reader, start=2):
            question = (raw.get("question") or "").strip()
            if not question:
                continue
            status = (raw.get("expected_status") or "matched").strip()
            if status not in _VALID_EXPECTED_STATUS:
                raise ValueError(
                    f"row {line_no}: invalid expected_status {status!r} "
                    f"(must be one of {sorted(_VALID_EXPECTED_STATUS)})"
                )
            expected = [
                x.strip()
                for x in (raw.get("expected_ids") or "").split("|")
                if x.strip()
            ]
            if not expected and status not in _NO_ID_STATUS:
                raise ValueError(f"row {line_no}: expected_ids is required when expected_status={status!r}")
            if expected and status in _NO_ID_STATUS:
                raise ValueError(f"row {line_no}: expected_status={status} must have empty expected_ids")
            rows.append(Row(
                snow_form_exists=(raw.get("snow_form_exists") or "").strip(),
                question=question,
                expected_ids=expected,
                expected_status=status,
                form_name=(raw.get("form_name") or "").strip(),
                original_id=(raw.get("original_id") or "").strip(),
                original_form_name=(raw.get("original_form_name") or "").strip(),
                ambiguous_question=(raw.get("ambiguous_question") or "").strip(),
            ))
    return rows
