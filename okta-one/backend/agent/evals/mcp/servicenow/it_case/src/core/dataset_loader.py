"""CSV dataset loading for the IT case eval.

Used both by ``evals/datasets/create.py``'s uploader and any future offline
runner — kept small and standalone rather than pulling in HR's ``src/offline/``
package, since this eval has no offline CSV front-end (LangSmith-only).
"""
from __future__ import annotations

import csv
from pathlib import Path

from evals.mcp.servicenow.it_case.src.core.models import Row
from evals.mcp.servicenow.it_case.src.core.paths import DATASET_DIR

DATASET_ALIASES = {
    "train": DATASET_DIR / "prepare_it_case_train.csv",
    "test": DATASET_DIR / "prepare_it_case_test.csv",
}
DEFAULT_DATASET = DATASET_ALIASES["train"]
_VALID_EXPECTED_STATUS = {"redirect_to_intake_form", "route_to_incident", "no_match"}
_NO_ID_STATUS = {"no_match"}


def load_rows(path: Path) -> list[Row]:
    if not path.exists():
        raise FileNotFoundError(f"Dataset not found: {path}")
    rows: list[Row] = []
    with path.open(newline="", encoding="utf-8") as fh:
        reader = csv.DictReader(fh)
        required = {"ticket_type", "question", "expected_status", "expected_ids"}
        missing = required - set(reader.fieldnames or [])
        if missing:
            raise ValueError(f"CSV missing required columns: {sorted(missing)}")
        for line_no, raw in enumerate(reader, start=2):
            question = (raw.get("question") or "").strip()
            if not question:
                continue
            status = (raw.get("expected_status") or "redirect_to_intake_form").strip()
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
                ticket_type=(raw.get("ticket_type") or "").strip(),
                question=question,
                expected_ids=expected,
                expected_status=status,
                form_name=(raw.get("form_name") or "").strip(),
                category=(raw.get("category") or "").strip(),
                subcategory=(raw.get("subcategory") or "").strip(),
                ambiguous_question=(raw.get("ambiguous_question") or "").strip(),
            ))
    return rows
