"""
Upload Golden List (IT) from the Kota Clustered xlsx as a new LangSmith dataset.

Creates dataset 'kota-golden-v2' (200 examples) in the new LangSmith instance.
Schema matches kota-positive:
  inputs  = {country, user_id, messages: [{role: user, content: question}], session_id}
  outputs = {final_answer: kota_answer}

Prerequisites:
    1. VPN on.
    2. Source the dev LangSmith env: source backend/agent/docs/newenv.env
    3. Input xlsx: backend/agent/docs/Kota Clustered Data With Answers*.xlsx must exist.

Run:
    cd /Users/hrishikesh.kumar/atko/okta-one-evals/backend/agent
    source docs/newenv.env
    ./.venv/bin/python evals/scripts/upload_kota_golden.py
"""

import os
import sys
import uuid
import requests
import openpyxl

XLSX_PATH = "backend/agent/docs/Kota Clustered Data With Answers_ Claude Agent w Slack and Landing MCP.xlsx"
SHEET_NAME = "Golden List (IT)"
DATASET_NAME = "kota-golden-v2"
DATASET_DESC = (
    "IT support golden dataset from Kota clustering study. 200 examples, all 100% accuracy "
    "(human-reviewed). Questions from real Slack IT support threads; reference answers from "
    "Kota bot responses that matched Okta1 Agent. Uploaded 2026-07-10."
)

# ---------------------------------------------------------------------------
# Config from environment (source newenv.env before running)
# ---------------------------------------------------------------------------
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
# Read xlsx
# ---------------------------------------------------------------------------
def load_examples() -> list[dict]:
    wb = openpyxl.load_workbook(XLSX_PATH)
    ws = wb[SHEET_NAME]
    col_headers = [ws.cell(1, c).value for c in range(1, ws.max_column + 1)]

    try:
        q_col   = col_headers.index("Questions") + 1
        ans_col = col_headers.index("Kota answer") + 1
        sid_col = col_headers.index("session_ID") + 1
    except ValueError as e:
        print(f"ERROR: Expected column not found: {e}")
        sys.exit(1)

    examples = []
    for r in range(2, ws.max_row + 1):
        question = ws.cell(r, q_col).value
        answer   = ws.cell(r, ans_col).value
        if not question or not answer:
            continue
        session_id = ws.cell(r, sid_col).value
        # Normalise session_id — may be a float timestamp from Excel
        if session_id is not None:
            sid_str = f"kota-golden-{session_id}"
        else:
            sid_str = f"kota-golden-{uuid.uuid4()}"

        examples.append({
            "inputs": {
                "country": "US",
                "user_id": "eval-user",
                "messages": [{"role": "user", "content": str(question).strip()}],
                "session_id": sid_str,
            },
            "outputs": {
                "final_answer": str(answer).strip(),
            },
        })
    return examples


# ---------------------------------------------------------------------------
# Create or resolve dataset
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
        resp2 = requests.get(_url("/datasets"), headers=HEADERS,
                             params={"limit": 100}, timeout=30)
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


# ---------------------------------------------------------------------------
# Upload examples in batches
# ---------------------------------------------------------------------------
def upload_examples(dataset_id: str, examples: list[dict]) -> None:
    BATCH = 50
    total = len(examples)
    for i in range(0, total, BATCH):
        batch = [{"dataset_id": dataset_id, **ex} for ex in examples[i: i + BATCH]]
        resp = requests.post(
            _url("/examples/bulk"),
            headers=HEADERS,
            json=batch,
            timeout=60,
        )
        resp.raise_for_status()
        end = min(i + BATCH, total)
        print(f"  Uploaded examples {i + 1}–{end}")


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------
def main() -> None:
    print(f"Loading '{SHEET_NAME}' from {XLSX_PATH} …")
    examples = load_examples()
    print(f"Loaded {len(examples)} examples.")

    ds_id = get_or_create_dataset()
    print(f"Uploading to dataset id={ds_id} …")
    upload_examples(ds_id, examples)
    print(f"\nDone. '{DATASET_NAME}' now has {len(examples)} examples.")
    print(f"View at: https://langsmith.dev.atko.ai/datasets/{ds_id}")


if __name__ == "__main__":
    main()
