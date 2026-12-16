"""
Upload pops-golden-v3 to LangSmith.

Source: backend/agent/docs/Copy of Okta One _ Dex - Revised Golden Dataset.xlsx
Sheet:  'Golden DataSet'  (35 valid examples)

Columns used:
  Col 1 — Personalization → country code (role labels like 'Employee-facing' → 'US')
  Col 2 — Question  → inputs.messages[0].content
  Col 4 — Expected Answer → outputs.final_answer

Rows skipped: blank Question, or Question == 'N/A'.

Prerequisites:
    1. VPN on.
    2. Source the dev LangSmith env: source backend/agent/docs/newenv.env
    3. Input xlsx must exist at the path set in the script.

Run:
    cd /Users/hrishikesh.kumar/atko/okta-one-evals/backend/agent
    source docs/newenv.env
    ./.venv/bin/python evals/scripts/upload_pops_golden_v3.py
"""

import os
import sys
import uuid

import openpyxl
import requests

XLSX_PATH  = "backend/agent/docs/Copy of Okta One _ Dex - Revised Golden Dataset.xlsx"
SHEET_NAME = "Golden DataSet"

DATASET_NAME = "pops-golden-v3"
DATASET_DESC = (
    "POPS HR support golden dataset v3. Sourced from 'Copy of Okta One _ Dex - "
    "Revised Golden Dataset.xlsx' (Golden DataSet sheet, 35 examples). "
    "Uploaded 2026-07-24."
)

LS_ENDPOINT = os.environ.get("LANGSMITH_ENDPOINT", "").rstrip("/")
LS_API_KEY  = os.environ.get("LANGSMITH_API_KEY", "")

if not LS_ENDPOINT or not LS_API_KEY:
    print("ERROR: LANGSMITH_ENDPOINT and LANGSMITH_API_KEY must be set.")
    print("  Run: source backend/agent/docs/newenv.env")
    sys.exit(1)

HEADERS = {"x-api-key": LS_API_KEY, "Content-Type": "application/json"}

# ---------------------------------------------------------------------------
# Personalization → country code
# ---------------------------------------------------------------------------

_EXACT = {
    "United States":   "US",
    "United States, Canada": "US",
    "Canada":          "CA",
    "United Kingdom":  "GB",
    "Australia":       "AU",
    "India":           "IN",
    "Japan":           "JP",
    "France":          "FR",
    "Germany":         "DE",
    "Ireland":         "IE",
    "Singapore":       "SG",
    "Switzerland":     "CH",
    "Mexico":          "MX",
    "Poland":          "PL",
    "Argentina":       "AR",
    "Belgium":         "BE",
    "Spain":           "ES",
    "Uruguay":         "UY",
    "Philippines":     "PH",
    "Romania":         "RO",
    "South Korea":     "KR",
    "Washington":      "US",
    "Illinois":        "US",
    "San Francisco":   "US",
    "Bengaluru":       "IN",
}

def _country_code(raw) -> str:
    if not raw:
        return "US"
    s = str(raw).strip()
    return _EXACT.get(s, "US")  # role labels (Employee-facing, Manager-facing, EMEA, etc.) → US


# ---------------------------------------------------------------------------
# Load examples from xlsx
# ---------------------------------------------------------------------------

def load_examples() -> list[dict]:
    wb = openpyxl.load_workbook(XLSX_PATH, data_only=True)
    ws = wb[SHEET_NAME]

    examples = []
    skipped  = 0

    for r in range(2, ws.max_row + 1):
        personalization = ws.cell(r, 1).value
        question        = ws.cell(r, 2).value
        expected_answer = ws.cell(r, 4).value

        q = str(question).strip() if question else ""
        if not q or q == "N/A":
            skipped += 1
            continue

        a = str(expected_answer).strip() if expected_answer else ""
        country = _country_code(personalization)

        examples.append({
            "inputs": {
                "country":    country,
                "user_id":    "eval-user",
                "messages":   [{"role": "user", "content": q}],
                "session_id": f"pops-golden-v3-{uuid.uuid4()}",
            },
            "outputs": {
                "final_answer": a,
                "sources":      [],
            },
            "metadata": {
                "category":        "pops",
                "expected_skill":  "POPS_BOT",
                "source":          "pops_golden_v3",
                "personalization": str(personalization).strip() if personalization else "",
            },
        })

    print(f"  Loaded {len(examples)} examples ({skipped} rows skipped).")
    return examples


# ---------------------------------------------------------------------------
# LangSmith helpers
# ---------------------------------------------------------------------------

def _url(path: str) -> str:
    return f"{LS_ENDPOINT}/v1{path}"


def get_or_create_dataset() -> str:
    resp = requests.post(
        _url("/datasets"),
        headers=HEADERS,
        json={"name": DATASET_NAME, "description": DATASET_DESC, "data_type": "kv"},
        timeout=30,
    )
    if resp.status_code == 409:
        print(f"Dataset '{DATASET_NAME}' already exists — resolving id…")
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
    print(f"Loading '{XLSX_PATH}' (sheet: {SHEET_NAME})…")
    examples = load_examples()
    print(f"Total examples to upload: {len(examples)}")

    ds_id = get_or_create_dataset()
    print(f"Uploading to dataset id={ds_id}…")
    upload_examples(ds_id, examples)
    print(f"\nDone. '{DATASET_NAME}' now has {len(examples)} examples.")
    print(f"View at: {LS_ENDPOINT.replace('/api', '')}/datasets/{ds_id}")


if __name__ == "__main__":
    main()
