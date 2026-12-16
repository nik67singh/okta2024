"""
Append 30 new golden examples to the expense-positive-regression LangSmith dataset.

Source: backend/agent/docs/Copy of Expense Golden Dataset.xlsx
Sheet:  "add to golden data set - July 1"
Columns: Question, Answer, Category

Adds to existing dataset 'expense-positive-regression'
  (id: b32d386c-e60d-4a71-bad5-81bdb234911f)

Prerequisites:
    1. VPN on.
    2. Source the dev LangSmith env: source backend/agent/docs/newenv.env
    3. Input xlsx: backend/agent/docs/Copy of Expense Golden Dataset.xlsx must exist.

Run:
    cd /Users/hrishikesh.kumar/atko/okta-one-evals/backend/agent
    source docs/newenv.env
    ./.venv/bin/python evals/scripts/upload_expense_golden.py
"""

import os
import sys
import uuid
import requests
import openpyxl

XLSX_PATH   = "backend/agent/docs/Copy of Expense Golden Dataset.xlsx"
SHEET_NAME  = "add to golden data set - July 1"
DATASET_NAME = "expense-positive-regression"
DATASET_ID   = "b32d386c-e60d-4a71-bad5-81bdb234911f"

LS_ENDPOINT = os.environ.get("LANGSMITH_ENDPOINT", "").rstrip("/")
LS_API_KEY  = os.environ.get("LANGSMITH_API_KEY", "")

if not LS_ENDPOINT or not LS_API_KEY:
    print("ERROR: LANGSMITH_ENDPOINT and LANGSMITH_API_KEY must be set.")
    print("  Run: source backend/agent/docs/newenv.env")
    sys.exit(1)

HEADERS = {"x-api-key": LS_API_KEY, "Content-Type": "application/json"}


def _url(path: str) -> str:
    return f"{LS_ENDPOINT}/v1{path}"


def load_examples() -> list[dict]:
    wb = openpyxl.load_workbook(XLSX_PATH)
    ws = wb[SHEET_NAME]

    examples = []
    for r in range(2, ws.max_row + 1):
        question = ws.cell(r, 1).value
        answer   = ws.cell(r, 2).value
        category = ws.cell(r, 3).value
        if not question or not str(question).strip():
            continue
        examples.append({
            "inputs": {
                "country": "US",
                "user_id": "eval-user",
                "messages": [{"role": "user", "content": str(question).strip()}],
                "session_id": f"expense-golden-{uuid.uuid4()}",
            },
            "outputs": {
                "final_answer": str(answer).strip() if answer else "",
            },
            "metadata": {
                "category": str(category).strip() if category else "expense",
                "source": "golden_xlsx_july1",
            },
        })
    return examples


def upload_examples(examples: list[dict]) -> None:
    BATCH = 50
    total = len(examples)
    for i in range(0, total, BATCH):
        batch = [{"dataset_id": DATASET_ID, **ex} for ex in examples[i: i + BATCH]]
        resp = requests.post(
            _url("/examples/bulk"),
            headers=HEADERS,
            json=batch,
            timeout=60,
        )
        resp.raise_for_status()
        print(f"  Uploaded examples {i + 1}–{min(i + BATCH, total)}")


def main() -> None:
    print(f"Loading '{SHEET_NAME}' from {XLSX_PATH} …")
    examples = load_examples()
    print(f"Loaded {len(examples)} examples.")

    print(f"Appending to dataset '{DATASET_NAME}' (id={DATASET_ID}) …")
    upload_examples(examples)
    print(f"\nDone. Added {len(examples)} examples.")
    print(f"View at: {LS_ENDPOINT.replace('/api', '')}/datasets/{DATASET_ID}")


if __name__ == "__main__":
    main()
