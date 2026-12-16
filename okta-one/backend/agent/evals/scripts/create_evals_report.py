"""
Generate a low-correctness failure report for all three usual-eval datasets.

Fetches the latest experiment for each dataset from LangSmith, pulls all
feedback scores and run details, and writes a colour-coded xlsx report to
backend/agent/evals/reports/.

Run after executing run_usual_evals.sh to generate an xlsx failure report.

Prerequisites:
    1. VPN on.
    2. AWS SSO refreshed: aws sso login --profile okta-bt-genai-infra-dev
    3. LangSmith open and logged in in the browser.
    4. Source the LangSmith env file to set credentials:
           source backend/agent/docs/newenv.env
           export LANGCHAIN_ENDPOINT="$LANGSMITH_ENDPOINT"

Usage:
    cd /Users/hrishikesh.kumar/atko/okta-one-evals
    source backend/agent/docs/newenv.env
    LANGSMITH_ENDPOINT="$LANGSMITH_ENDPOINT" \
    LANGSMITH_API_KEY="$LANGSMITH_API_KEY" \
    EVAL_EXPERIMENT_PREFIX="local-dev-<your-username>" \
    python3 backend/agent/evals/scripts/create_evals_report.py

Optional env overrides:
    EVAL_REPORT_THRESHOLD   Score at-or-below which an example is "low correctness" (default: 0.60)
    EVAL_REPORT_OUTPUT_DIR  Directory for the output xlsx (default: backend/agent/evals/reports)
"""

import os
import sys
import time
from datetime import datetime

import requests

try:
    import openpyxl
    from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
    from openpyxl.utils import get_column_letter
except ImportError:
    print("ERROR: openpyxl not installed. Run:")
    print("  python3 -m pip install openpyxl --break-system-packages")
    sys.exit(1)

# ---------------------------------------------------------------------------
# Config — all overridable via environment variables
# ---------------------------------------------------------------------------

LS_ENDPOINT = os.environ.get("LANGSMITH_ENDPOINT", "https://langsmith.dev.atko.ai/api").rstrip("/")
LS_API_KEY  = os.environ.get("LANGSMITH_API_KEY", "")
EXPERIMENT_PREFIX = os.environ.get("EVAL_EXPERIMENT_PREFIX", "local-dev")
CORRECTNESS_THRESHOLD = float(os.environ.get("EVAL_REPORT_THRESHOLD", "0.60"))
OUTPUT_DIR  = os.environ.get("EVAL_REPORT_OUTPUT_DIR", "backend/agent/evals/reports")
OUTPUT_FILE = os.path.join(OUTPUT_DIR, f"Evals Report {datetime.now().strftime('%Y-%m-%d')}.xlsx")
PASS_THRESHOLD = 0.85  # metric pass/fail threshold

if not LS_API_KEY:
    print("ERROR: LANGSMITH_API_KEY is not set.")
    print("  Export the required variables — see backend/agent/evals/README.md")
    sys.exit(1)

HEADERS = {"x-api-key": LS_API_KEY}

# Datasets in the usual eval suite, keyed by LangSmith dataset name → dataset ID
DATASET_IDS = {
    "kota-golden-v2":             "7b0d4674-66d8-4dbc-81f7-ca5b2a1c723d",
    "pops-golden-v2":             "06fb858a-fdbd-413e-b1e4-2b6c97fb2329",
    "expense-positive-regression": "b32d386c-e60d-4a71-bad5-81bdb234911f",
}

METRICS = [
    "correctness", "hallucination", "relevance",
    "specificity", "semantic_similarity", "format_compliance",
]


# ---------------------------------------------------------------------------
# LangSmith helpers
# ---------------------------------------------------------------------------

def _get(url, **kwargs):
    for attempt in range(3):
        try:
            resp = requests.get(url, headers=HEADERS, timeout=90, **kwargs)
            resp.raise_for_status()
            return resp
        except (requests.exceptions.Timeout, requests.exceptions.ConnectionError):
            if attempt == 2:
                raise
            time.sleep(2 ** attempt)



def fetch_feedback(session_id: str, key: str) -> dict:
    all_items = []
    offset = 0
    while True:
        resp = _get(
            f"{LS_ENDPOINT}/v1/feedback",
            params={"session": session_id, "key": key, "limit": 100, "offset": offset},
        )
        raw = resp.json()
        items = raw if isinstance(raw, list) else raw.get("results", [])
        all_items.extend(items)
        if len(items) < 100:
            break
        offset += 100
        time.sleep(0.2)
    return {
        item["run_id"]: {"score": item.get("score"), "comment": item.get("comment") or ""}
        for item in all_items
    }


def fetch_run(run_id: str) -> dict:
    return _get(f"{LS_ENDPOINT}/v1/runs/{run_id}").json()


def fetch_example_outputs(example_id: str) -> dict:
    return _get(f"{LS_ENDPOINT}/v1/examples/{example_id}").json().get("outputs", {}) or {}


# ---------------------------------------------------------------------------
# Data collection
# ---------------------------------------------------------------------------

def collect_dataset(dataset_name: str, dataset_id: str) -> dict:
    """Fetch scores + run details for one dataset. Returns a results dict."""
    # Fetch more than 1 and filter client-side: the reference_dataset_id param
    # is not reliably respected by this LangSmith instance, so we fetch by
    # name prefix and then pick the first session whose reference_dataset_id
    # matches the target dataset.
    result = _get(
        f"{LS_ENDPOINT}/v1/sessions",
        params={
            "name_contains": EXPERIMENT_PREFIX,
            "limit": 50,
            "order": "desc",
        },
    )
    all_sessions = result.json() if isinstance(result.json(), list) else result.json().get("results", [])
    sessions = [s for s in all_sessions if s.get("reference_dataset_id") == dataset_id]

    if not sessions:
        print(f"  WARNING: no experiments found for '{dataset_name}' matching prefix '{EXPERIMENT_PREFIX}'")
        return {"name": dataset_name, "session_id": None, "experiment": None,
                "total": 0, "summary_scores": {}, "low_examples": []}

    session = sessions[0]
    session_id   = session["id"]
    experiment   = session.get("name", "")
    print(f"  Latest experiment: {experiment}")

    # Fetch all metric feedback
    fb = {}
    for key in METRICS:
        fb[key] = fetch_feedback(session_id, key)
        time.sleep(0.3)

    total = len(fb["correctness"])

    LOWER_IS_BETTER = {"hallucination"}
    HALLUCINATION_THRESHOLD = 0.15

    # Compute per-metric means
    summary_scores = {}
    for key in METRICS:
        scores = [v["score"] for v in fb[key].values() if v["score"] is not None]
        if not scores:
            summary_scores[key] = (None, HALLUCINATION_THRESHOLD if key in LOWER_IS_BETTER else PASS_THRESHOLD, "N/A")
            continue
        mean   = sum(scores) / len(scores)
        if key in LOWER_IS_BETTER:
            thresh = HALLUCINATION_THRESHOLD
            result_label = "PASS" if mean <= thresh else "FAIL"
        else:
            thresh = PASS_THRESHOLD
            result_label = "PASS" if mean >= thresh else "FAIL"
        summary_scores[key] = (round(mean, 4), thresh, result_label)

    # Collect low-correctness examples
    low_run_ids = [
        rid for rid, v in fb["correctness"].items()
        if v["score"] is not None and v["score"] <= CORRECTNESS_THRESHOLD
    ]
    print(f"  Low correctness (≤{CORRECTNESS_THRESHOLD}): {len(low_run_ids)} / {total}")

    low_examples = []
    for i, run_id in enumerate(low_run_ids, 1):
        run = fetch_run(run_id)
        inputs  = run.get("inputs", {}) or {}
        outputs = run.get("outputs", {}) or {}
        example_id = run.get("reference_example_id")
        ref_out = fetch_example_outputs(example_id) if example_id else {}

        messages = inputs.get("messages", [])
        question = ""
        if messages and isinstance(messages, list):
            first = messages[0]
            question = first.get("content", "") if isinstance(first, dict) else str(first)

        # Extract skill routed to from router_result
        router_result = outputs.get("router_result") or {}
        skill_used = router_result.get("skill_name", "") if isinstance(router_result, dict) else ""

        def sc(k): return fb[k].get(run_id, {}).get("score")
        def cm(k): return fb[k].get(run_id, {}).get("comment", "")

        c, h, r, s, ss, f = sc("correctness"), sc("hallucination"), sc("relevance"), \
                             sc("specificity"), sc("semantic_similarity"), sc("format_compliance")

        failed = []
        for label, val in [("correctness", c), ("relevance", r),
                            ("specificity", s), ("semantic_similarity", ss), ("format_compliance", f)]:
            if val is not None and val < PASS_THRESHOLD:
                failed.append(f"{label}({val:.2f})")
        if h is not None and h > 0.15:
            failed.append(f"hallucination({h:.2f})")

        # Build LangSmith run URL
        workspace_id = os.environ.get("LANGSMITH_WORKSPACE_ID", "")
        ls_base = LS_ENDPOINT.replace("/api", "")
        run_url = (
            f"{ls_base}/o/{workspace_id}/projects/p/{session_id}/r/{run_id}"
            if workspace_id else f"{ls_base}/runs/{run_id}"
        )

        low_examples.append({
            "run_id": run_id,
            "run_url": run_url,
            "question": question,
            "country": inputs.get("country", "US"),
            "skill_used": skill_used,
            "agent_answer": outputs.get("final_answer", ""),
            "reference_answer": ref_out.get("final_answer", ""),
            "score_correctness": c,
            "score_hallucination": h,
            "score_relevance": r,
            "score_specificity": s,
            "score_semantic_similarity": ss,
            "score_format_compliance": f,
            "reason_correctness": cm("correctness"),
            "reason_hallucination": cm("hallucination"),
            "failed_evaluators": ", ".join(failed),
        })
        print(f"    [{i}/{len(low_run_ids)}] {c:.2f} | {question[:55]}...")
        time.sleep(0.1)

    return {
        "name": dataset_name,
        "session_id": session_id,
        "experiment": experiment,
        "total": total,
        "summary_scores": summary_scores,
        "low_examples": low_examples,
    }


# ---------------------------------------------------------------------------
# Spreadsheet styles
# ---------------------------------------------------------------------------

HEADER_FILL = PatternFill("solid", fgColor="1F4E79")
HEADER_FONT = Font(color="FFFFFF", bold=True, name="Calibri", size=10)
ZEBRA_FILL  = PatternFill("solid", fgColor="EBF3FB")
PASS_FILL   = PatternFill("solid", fgColor="D9EAD3")
FAIL_FILL   = PatternFill("solid", fgColor="FCE4D6")
THIN        = Side(style="thin", color="BFBFBF")
BORDER      = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)


def hdr(ws, col, row, text):
    c = ws.cell(row=row, column=col, value=text)
    c.fill = HEADER_FILL
    c.font = HEADER_FONT
    c.border = BORDER
    c.alignment = Alignment(wrap_text=False, vertical="top")


def cel(ws, col, row, value, zebra=False, wrap=False, fill=None):
    c = ws.cell(row=row, column=col, value=value)
    c.font = Font(name="Calibri", size=9)
    c.border = BORDER
    c.alignment = Alignment(wrap_text=wrap, vertical="top")
    if fill:
        c.fill = fill
    elif zebra:
        c.fill = ZEBRA_FILL
    return c


def col_width(ws, widths: dict):
    for col, w in widths.items():
        ws.column_dimensions[get_column_letter(col)].width = w


# ---------------------------------------------------------------------------
# Sheet builders
# ---------------------------------------------------------------------------

def build_overview_sheet(wb, datasets: list):
    ws = wb.create_sheet("Overview", 0)

    ws.cell(1, 1, "Eval Run Report — All Datasets").font = Font(
        name="Calibri", size=14, bold=True, color="1F4E79")
    ws.cell(2, 1, (
        f"Date: {datetime.now().strftime('%Y-%m-%d')}  |  "
        f"Pass threshold: {PASS_THRESHOLD}  |  "
        f"Experiment prefix: {EXPERIMENT_PREFIX}"
    )).font = Font(name="Calibri", size=9, italic=True, color="7F7F7F")

    row = 4
    for ds in datasets:
        ws.cell(row, 1, ds["name"]).font = Font(
            name="Calibri", size=11, bold=True, color="2F5496")
        ws.cell(row, 2, ds.get("experiment", "")).font = Font(
            name="Calibri", size=9, italic=True, color="7F7F7F")
        ws.row_dimensions[row].height = 18
        row += 1

        hdr(ws, 1, row, "Metric")
        hdr(ws, 2, row, "Mean Score")
        hdr(ws, 3, row, "Threshold")
        hdr(ws, 4, row, "Result")
        row += 1

        for metric, (score, thresh, result) in ds["summary_scores"].items():
            cel(ws, 1, row, metric)
            cel(ws, 2, row, score)
            cel(ws, 3, row, thresh)
            cel(ws, 4, row, result, fill=PASS_FILL if result == "PASS" else FAIL_FILL)
            row += 1

        low_count = len(ds["low_examples"])
        cel(ws, 1, row, (
            f"Low correctness (≤{CORRECTNESS_THRESHOLD}): {low_count} / {ds['total']} examples"
            + (f"  — see sheet: {ds['name'][:20]}... — Failures" if low_count else "")
        ))
        ws.cell(row, 1).font = Font(name="Calibri", size=9, italic=True)
        row += 2

    col_width(ws, {1: 30, 2: 62, 3: 12, 4: 10})


def build_failures_sheet(wb, ds: dict):
    name = ds["name"]
    SUFFIX = " — Failures"
    sheet_name = name.replace("-", " ").title()[: 31 - len(SUFFIX)] + SUFFIX
    ws = wb.create_sheet(sheet_name)

    col_names = [
        "question", "country", "skill_used", "agent_answer", "reference_answer",
        "failed_evaluators",
        "score_correctness", "score_hallucination", "score_relevance",
        "score_specificity", "score_semantic_similarity", "score_format_compliance",
        "reason_correctness", "reason_hallucination", "run_id",
    ]
    for c_idx, col in enumerate(col_names, 1):
        hdr(ws, c_idx, 1, col)

    ws.freeze_panes = "A2"
    for r_idx, ex in enumerate(
        sorted(ds["low_examples"], key=lambda x: x["score_correctness"] or 1.0), 2
    ):
        zebra = r_idx % 2 == 0
        data = [
            ex["question"], ex["country"], ex.get("skill_used", ""),
            ex["agent_answer"], ex["reference_answer"],
            ex["failed_evaluators"],
            round(ex["score_correctness"] or 0, 3),
            round(ex["score_hallucination"], 3) if ex["score_hallucination"] is not None else "",
            round(ex["score_relevance"], 3) if ex["score_relevance"] is not None else "",
            round(ex["score_specificity"], 3) if ex["score_specificity"] is not None else "",
            round(ex["score_semantic_similarity"], 3) if ex["score_semantic_similarity"] is not None else "",
            round(ex["score_format_compliance"], 3) if ex["score_format_compliance"] is not None else "",
            ex["reason_correctness"], ex["reason_hallucination"],
            ex["run_id"],  # placeholder — overwritten with hyperlink below
        ]
        for c_idx, val in enumerate(data, 1):
            cel(ws, c_idx, r_idx, val, zebra=zebra, wrap=(c_idx in (1, 4, 5, 13, 14)))
        ws.row_dimensions[r_idx].height = 65

        # Overwrite run_id cell with a clickable hyperlink
        run_url = ex.get("run_url", "")
        run_cell = ws.cell(row=r_idx, column=col_names.index("run_id") + 1)
        run_cell.value = ex["run_id"]
        if run_url:
            run_cell.hyperlink = run_url
            run_cell.font = Font(name="Calibri", size=9, color="0563C1", underline="single")
        else:
            run_cell.font = Font(name="Calibri", size=9)
        run_cell.border = BORDER
        run_cell.alignment = Alignment(vertical="top")
        if zebra:
            run_cell.fill = ZEBRA_FILL

    run_id_col = col_names.index("run_id") + 1
    col_width(ws, {
        1: 50, 2: 10, 3: 18, 4: 55, 5: 55, 6: 45,
        7: 12, 8: 14, 9: 12, 10: 12, 11: 18, 12: 16,
        13: 55, 14: 45, run_id_col: 38,
    })


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    print(f"LangSmith endpoint : {LS_ENDPOINT}")
    print(f"Experiment prefix  : {EXPERIMENT_PREFIX}")
    print(f"Low-score threshold: ≤{CORRECTNESS_THRESHOLD}")
    print()

    results = []
    for dataset_name, dataset_id in DATASET_IDS.items():
        print(f"{'='*55}\n{dataset_name}")
        results.append(collect_dataset(dataset_name, dataset_id))

    print(f"\nBuilding workbook...")
    wb = openpyxl.Workbook()
    wb.remove(wb.active)

    build_overview_sheet(wb, results)

    for ds in results:
        if ds["low_examples"]:
            build_failures_sheet(wb, ds)
            print(f"  Sheet: {ds['name']} ({len(ds['low_examples'])} failures)")
        else:
            print(f"  No low-correctness examples: {ds['name']}")

    os.makedirs(OUTPUT_DIR, exist_ok=True)
    wb.save(OUTPUT_FILE)
    print(f"\nDone. Report saved: {OUTPUT_FILE}")


if __name__ == "__main__":
    main()
