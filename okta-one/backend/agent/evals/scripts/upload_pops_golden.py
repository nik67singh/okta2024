"""
Upload Pops Golden Dataset v2 to LangSmith.

Source: backend/agent/docs/Pops Golden Dataset.xlsx
  Sheet 1 (dataset_bf25e973-...): 66 existing examples with correction annotations
  Sheet 2 (NEW July 9, 2026 (DRAFT)): 27 new examples

Logic:
  - Rows with 'Correction July 09, 2026' == 'Remove'  → dropped
  - Data row 54 (business flagged as duplicate/not good) → dropped
  - Rows with a non-Remove correction text → final_answer replaced with correction text
  - All remaining existing rows → kept as-is
  - 27 DRAFT rows → added (country defaults to "US" when blank)

Final count: 66 - 3 (removed) + 27 (new) = 90 examples

Prerequisites:
    1. VPN on.
    2. Source the dev LangSmith env: source backend/agent/docs/newenv.env
    3. Input xlsx: backend/agent/docs/Pops Golden Dataset.xlsx must exist.

Run:
    cd /Users/hrishikesh.kumar/atko/okta-one-evals/backend/agent
    source docs/newenv.env
    ./.venv/bin/python evals/scripts/upload_pops_golden.py
"""

import json
import os
import sys
import uuid

import openpyxl
import requests

XLSX_PATH = "backend/agent/docs/Pops Golden Dataset.xlsx"
SHEET_EXISTING = "dataset_bf25e973-4408-453e-a5eb"
SHEET_NEW      = "NEW July 9, 2026 (DRAFT)"
DATASET_NAME   = "pops-golden-v2"
DATASET_DESC   = (
    "POPS HR support golden dataset. 90 examples: 63 curated from the existing "
    "pops-semantic-regression dataset (corrections applied, 3 removed) + 27 new "
    "examples added July 9 2026. Uploaded 2026-07-13."
)

LS_ENDPOINT = os.environ.get("LANGSMITH_ENDPOINT", "").rstrip("/")
LS_API_KEY  = os.environ.get("LANGSMITH_API_KEY", "")

if not LS_ENDPOINT or not LS_API_KEY:
    print("ERROR: LANGSMITH_ENDPOINT and LANGSMITH_API_KEY must be set.")
    print("  Run: source backend/agent/docs/newenv.env")
    sys.exit(1)

HEADERS = {"x-api-key": LS_API_KEY, "Content-Type": "application/json"}


def _url(path: str) -> str:
    return f"{LS_ENDPOINT}/v1{path}"


# ---------------------------------------------------------------------------
# Load existing sheet
# ---------------------------------------------------------------------------
def load_existing(wb: openpyxl.Workbook) -> list[dict]:
    ws = wb[SHEET_EXISTING]
    cols = {ws.cell(1, c).value: c for c in range(1, ws.max_column + 1)}

    examples = []
    data_row_num = 0
    removed = []

    for r in range(2, ws.max_row + 1):
        if not any(ws.cell(r, c).value for c in range(1, ws.max_column + 1)):
            continue
        data_row_num += 1

        correction = ws.cell(r, cols.get("Correction July 09, 2026", 0)).value if "Correction July 09, 2026" in cols else None

        # Drop: explicit Remove, or business-flagged row 54
        if (correction and str(correction).strip().lower() == "remove") or data_row_num == 54:
            removed.append(data_row_num)
            continue

        def val(col_name):
            c = cols.get(col_name)
            return ws.cell(r, c).value if c else None

        # Parse messages
        msgs_raw = val("messages") or ""
        try:
            messages = json.loads(msgs_raw)
        except (json.JSONDecodeError, TypeError):
            messages = [{"role": "user", "content": str(msgs_raw)}]

        # final_answer: use correction if it's a replacement text, else original
        final_answer = val("final_answer") or ""
        if correction and str(correction).strip().lower() != "remove":
            final_answer = str(correction).strip()

        country  = val("country") or "US"
        user_id  = val("user_id") or "eval-user"
        session_id = val("session_id") or f"pops-golden-{uuid.uuid4()}"
        category = val("category") or "pops"
        expected_skill = val("expected_skill") or "POPS_BOT"

        sources_raw = val("sources")
        try:
            sources = json.loads(sources_raw) if sources_raw else []
        except (json.JSONDecodeError, TypeError):
            sources = []

        examples.append({
            "inputs": {
                "country": country,
                "user_id": user_id,
                "messages": messages,
                "session_id": session_id,
            },
            "outputs": {
                "final_answer": final_answer,
                "sources": sources,
            },
            "metadata": {
                "category": category,
                "expected_skill": expected_skill,
                "source": "pops_golden_v2_existing",
            },
        })

    print(f"  Existing sheet: {data_row_num} rows total, {len(removed)} removed (rows {removed}), {len(examples)} kept.")
    return examples


# ---------------------------------------------------------------------------
# Load new DRAFT sheet
# ---------------------------------------------------------------------------
def load_new(wb: openpyxl.Workbook) -> list[dict]:
    ws = wb[SHEET_NEW]
    cols = {ws.cell(1, c).value: c for c in range(1, ws.max_column + 1)}

    examples = []
    for r in range(2, ws.max_row + 1):
        if not any(ws.cell(r, c).value for c in range(1, ws.max_column + 1)):
            continue

        def val(col_name):
            c = cols.get(col_name)
            return ws.cell(r, c).value if c else None

        question = val("Question")
        answer   = val("Answer")
        if not question or not answer:
            continue

        country = val("Country (if applicable)") or "US"
        category_label = val("Category") or "pops"

        examples.append({
            "inputs": {
                "country": str(country).strip(),
                "user_id": "eval-user",
                "messages": [{"role": "user", "content": str(question).strip()}],
                "session_id": f"pops-golden-new-{uuid.uuid4()}",
            },
            "outputs": {
                "final_answer": str(answer).strip(),
                "sources": [],
            },
            "metadata": {
                "category": "pops",
                "expected_skill": "POPS_BOT",
                "source": "pops_golden_v2_july9_draft",
                "hr_category": category_label,
            },
        })

    print(f"  New DRAFT sheet: {len(examples)} examples loaded.")
    return examples


# ---------------------------------------------------------------------------
# LangSmith helpers
# ---------------------------------------------------------------------------
def get_or_create_dataset() -> str:
    resp = requests.post(
        _url("/datasets"),
        headers=HEADERS,
        json={"name": DATASET_NAME, "description": DATASET_DESC, "data_type": "kv"},
        timeout=30,
    )
    if resp.status_code == 409:
        print(f"Dataset '{DATASET_NAME}' already exists — resolving id …")
        resp2 = requests.get(_url("/datasets"), headers=HEADERS, params={"limit": 100}, timeout=30)
        resp2.raise_for_status()
        ds_id = next((d["id"] for d in resp2.json() if d["name"] == DATASET_NAME), None)
        if not ds_id:
            print("ERROR: could not resolve existing dataset id.")
            sys.exit(1)
        return ds_id
    resp.raise_for_status()
    ds_id = resp.json()["id"]
    print(f"Created dataset '{DATASET_NAME}' (id={ds_id})")
    return ds_id


def upload_examples(dataset_id: str, examples: list[dict]) -> None:
    BATCH = 50
    for i in range(0, len(examples), BATCH):
        batch = [{"dataset_id": dataset_id, **ex} for ex in examples[i: i + BATCH]]
        resp = requests.post(_url("/examples/bulk"), headers=HEADERS, json=batch, timeout=60)
        resp.raise_for_status()
        print(f"  Uploaded examples {i + 1}–{min(i + BATCH, len(examples))}")


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------
def main() -> None:
    print(f"Loading '{XLSX_PATH}' …")
    wb = openpyxl.load_workbook(XLSX_PATH)

    existing = load_existing(wb)
    new_rows  = load_new(wb)
    all_examples = existing + new_rows
    print(f"Total examples to upload: {len(all_examples)}")

    ds_id = get_or_create_dataset()
    print(f"Uploading to dataset id={ds_id} …")
    upload_examples(ds_id, all_examples)
    print(f"\nDone. '{DATASET_NAME}' now has {len(all_examples)} examples.")
    print(f"View at: https://langsmith.dev.atko.ai/datasets/{ds_id}")


if __name__ == "__main__":
    main()
