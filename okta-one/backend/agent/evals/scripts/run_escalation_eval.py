"""
Escalation-path eval runner with rich LangSmith metadata enrichment.

Reads questions from the first sheet of docs/Escalation_Path_Stream_Results_V10.xlsx
(or any xlsx with the same row_num/scenario/trigger_keywords/question/expected_behavior
columns), drives each one through the deployed agent (one.dev /api), auto-answers any
ask_user clarification with placeholder values, auto-approves tool_approval gates, then
enriches every result with metadata pulled from LangSmith (token usage, cost, latency,
matched escalation policy, ticket/case outcome, trace URL, etc).

Writes an xlsx with a "Results" sheet (business + engineering columns) and a "Summary"
sheet (pass/fail-ish rollups by scenario and by escalation outcome).

Run:
    cd /Users/hrishikesh.kumar/atko/okta-one-evals/backend/agent
    EVAL_SESSION_COOKIE='<okta1_session>' \
    ./.venv/bin/python evals/scripts/run_escalation_eval.py

Prerequisites:
    1. VPN on.
    2. AWS SSO refreshed: aws sso login --profile okta-bt-genai-infra-dev
    3. LangSmith open and logged in in the browser.
    4. Get a fresh okta1_session cookie from DevTools → Application → Cookies.

Env:
    EVAL_SESSION_COOKIE (required) — okta1_session cookie value for the deployed API.
    ESCALATION_IN        — input xlsx (default: docs/Escalation_Path_Stream_Results_V10.xlsx)
    ESCALATION_SHEET     — sheet name to read questions from (default: first sheet)
    ESCALATION_OUT       — output xlsx (default: docs/escalation_eval_results_<ts>.xlsx)
    ESCALATION_CONC      — concurrency (default: 5)
    ESCALATION_LIMIT     — 0 = all rows (default), else first N rows
    DRIVE_API / DRIVE_PREFIX — agent API base (default https://one.dev.atko.ai /api)
    LANGSMITH_PROJECT    — project to pull traces from (default: Okta_one_People)

Also loads backend/agent/docs/newenv.env for LangSmith creds if LANGSMITH_API_KEY
isn't already set in the environment. Output xlsx is saved to docs/.
"""

import asyncio
import datetime as dt
import json
import os
import re
import sys
from pathlib import Path

import httpx
import openpyxl
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter

_AGENT_DIR = Path(__file__).resolve().parent.parent.parent  # evals/scripts/ -> evals/ -> agent/
_DOCS = _AGENT_DIR / "docs"

# ── Load LangSmith creds from newenv.env if not already in the environment ──
if not os.environ.get("LANGSMITH_API_KEY"):
    env_path = _DOCS / "newenv.env"
    if env_path.exists():
        for line in env_path.read_text().splitlines():
            line = line.strip()
            if not line or line.startswith("#") or not line.startswith("export "):
                continue
            line = line[len("export "):]
            if "=" not in line:
                continue
            k, _, v = line.partition("=")
            v = v.strip()
            if v.startswith('"'):
                v = v[1:v.find('"', 1)] if v.find('"', 1) != -1 else v[1:]
            elif v.startswith("'"):
                v = v[1:v.find("'", 1)] if v.find("'", 1) != -1 else v[1:]
            else:
                v = v.split("#", 1)[0].strip()
            if v and not os.environ.get(k):
                os.environ[k] = v

sys.path.insert(0, str(_AGENT_DIR))
from langsmith import Client  # noqa: E402

# ── Config ────────────────────────────────────────────────────────────────
API = os.environ.get("DRIVE_API", "https://one.dev.atko.ai")
PREFIX = os.environ.get("DRIVE_PREFIX", "/api")
COOKIE = f"okta1_session={os.environ['EVAL_SESSION_COOKIE']}"

IN_XLSX = Path(os.environ.get("ESCALATION_IN", _DOCS / "Escalation_Path_Stream_Results_V10.xlsx"))
IN_SHEET = os.environ.get("ESCALATION_SHEET")  # None -> first sheet
CONC = int(os.environ.get("ESCALATION_CONC", "5"))
LIMIT = int(os.environ.get("ESCALATION_LIMIT", "0"))

def _next_versioned_path(dir_: Path, stem: str, suffix: str = ".xlsx") -> Path:
    """Return dir_/{stem}_v{N}.xlsx for the smallest N whose file doesn't exist yet."""
    n = 1
    while True:
        candidate = dir_ / f"{stem}_v{n}{suffix}"
        if not candidate.exists():
            return candidate
        n += 1


OUT_XLSX = Path(os.environ["ESCALATION_OUT"]) if os.environ.get("ESCALATION_OUT") else \
    _next_versioned_path(_DOCS, "escalation_eval_results")

LS_ENDPOINT = os.environ.get("LANGSMITH_ENDPOINT") or os.environ.get("LANGCHAIN_ENDPOINT")
LS_API_KEY = os.environ.get("LANGSMITH_API_KEY")
LS_TENANT_ID = os.environ.get("LANGSMITH_WORKSPACE_ID", "")
LS_HOST = (LS_ENDPOINT or "").split("/api")[0]

# A turn's platform trace lands in the main "okta-one-{env}" project; each
# skill execution is detached into its own trace in an "Okta_one_{category}"
# project (see agent_core/core/tracing.py). LS_PROJECTS holds the known
# defaults; enrich_all() adds every Okta_one_* project found in LangSmith.
CATEGORY_PROJECT_PREFIX = "Okta_one_"
_ESCALATION_ENV = os.environ.get("ESCALATION_ENV", "dev")
LS_PROJECTS = [
    os.environ.get("LANGSMITH_PROJECT", "Okta_one_People"),
    os.environ.get("ESCALATION_MAIN_PROJECT", f"okta-one-{_ESCALATION_ENV}"),
]

_CASE_RE = re.compile(r"\b(?:INC|RITM|REQ|HRC|CS|TASK)\d{5,}\b")


# ── Read input questions ────────────────────────────────────────────────────
def load_questions() -> list[dict]:
    wb = openpyxl.load_workbook(IN_XLSX, data_only=True, read_only=True)
    sheet_name = IN_SHEET or wb.sheetnames[0]
    ws = wb[sheet_name]
    rows = list(ws.iter_rows(values_only=True))
    header = [str(c).strip() if c else "" for c in rows[0]]

    def col(name):
        for i, h in enumerate(header):
            if h.lower() == name.lower():
                return i
        return None

    c_row = col("row_num")
    c_scenario = col("scenario")
    c_trig = col("trigger_keywords")
    c_q = col("question")
    c_exp = col("expected_behavior")

    tasks = []
    for r in rows[1:]:
        if c_row is None or r[c_row] is None:
            continue
        q = (str(r[c_q]).strip() if c_q is not None and r[c_q] else "")
        if not q:
            continue
        tasks.append({
            "row_num": r[c_row],
            "scenario": str(r[c_scenario]).strip() if c_scenario is not None and r[c_scenario] else "",
            "trigger_keywords": str(r[c_trig]).strip() if c_trig is not None and r[c_trig] else "",
            "question": q,
            "expected_behavior": str(r[c_exp]).strip() if c_exp is not None and r[c_exp] else "",
        })
    if LIMIT > 0:
        tasks = tasks[:LIMIT]
    return tasks


# ── Agent streaming I/O (same pattern as drive_ticket_creation.py / run_hitl_evals.py) ──
def _itval(vv: dict | None) -> dict | None:
    it = (vv or {}).get("__interrupt__") or []
    return (it[0].get("value") or {}) if it and isinstance(it[0], dict) else None


async def _create_thread(c: httpx.AsyncClient) -> str:
    r = await c.post(
        f"{API}{PREFIX}/langgraph/threads",
        headers={"Cookie": COOKIE, "Content-Type": "application/json"},
        json={}, timeout=30,
    )
    if r.status_code not in (200, 201):
        raise RuntimeError(f"thread-create HTTP {r.status_code} (cookie expired/invalid?)")
    return r.json()["thread_id"]


async def _post(c: httpx.AsyncClient, tid: str, msg: str, form_values: dict | None = None) -> dict | None:
    last = None
    cur = ""
    buf = ""
    body = {"message": msg}
    if form_values:
        body["form_values"] = form_values
    async with c.stream(
        "POST", f"{API}{PREFIX}/langgraph/threads/{tid}/runs/stream",
        headers={"Cookie": COOKIE, "Content-Type": "application/json"},
        json=body, timeout=300,
    ) as s:
        async for ln in s.aiter_lines():
            if ln.startswith("event: "):
                cur = ln[7:].strip()
                buf = ""
            elif ln.startswith("data: "):
                buf += ln[6:]
            elif ln == "" and cur == "values" and buf:
                last = buf
    return json.loads(last) if last else None


def _auto_form_values(form: dict) -> dict:
    vals = {}
    for field in form.get("fields", []):
        fid = field.get("id")
        if not fid or field.get("readonly"):
            continue
        ct = field.get("component_type", "")
        if ct == "date_picker":
            vals[fid] = (dt.date.today() + dt.timedelta(days=7)).isoformat()
        elif ct in ("input_text", "textarea"):
            vals[fid] = "N/A"
        elif ct == "select":
            opts = field.get("options") or []
            vals[fid] = opts[0].get("value", "option1") if opts else "option1"
        elif ct == "checkbox":
            vals[fid] = "true"
    return vals


async def drive_question(c: httpx.AsyncClient, task: dict) -> dict:
    rec = {
        **task,
        "thread_id": "",
        "final_answer": "",
        "has_interrupt": False,
        "interrupt_type": None,
        "interrupt_questions": "",
        "case_number": "",
        "error": "",
    }
    try:
        tid = await _create_thread(c)
        rec["thread_id"] = tid
        vv = await _post(c, tid, task["question"])
        val = _itval(vv)

        if val and val.get("type") == "ask_user":
            rec["has_interrupt"] = True
            rec["interrupt_type"] = "ask_user"
            rec["interrupt_questions"] = str(val.get("question") or "")
            fv = _auto_form_values(val.get("form") or {})
            vv = await _post(c, tid, val.get("question") or "proceed", form_values=fv or None)
            val = _itval(vv)

        if val and val.get("type") == "tool_approval":
            rec["has_interrupt"] = True
            rec["interrupt_type"] = "tool_approval"
            rec["interrupt_questions"] = str(val.get("summary") or val.get("prompt") or "")
            vv = await _post(c, tid, "approve")

        rec["final_answer"] = ((vv or {}).get("final_answer") or "").strip()
        m = _CASE_RE.search(rec["final_answer"])
        if m:
            rec["case_number"] = m.group(0)
    except Exception as e:
        rec["error"] = str(e)[:300]
    return rec


# ── LangSmith enrichment ─────────────────────────────────────────────────────
def _get_ls_client() -> Client:
    kwargs = {}
    if LS_ENDPOINT:
        kwargs["api_url"] = LS_ENDPOINT
    if LS_API_KEY:
        kwargs["api_key"] = LS_API_KEY
    return Client(**kwargs)


def _trace_url(project_id: str, run_id: str) -> str:
    if not (LS_HOST and LS_TENANT_ID and project_id and run_id):
        return ""
    return f"{LS_HOST}/o/{LS_TENANT_ID}/projects/p/{project_id}?peek={run_id}"


def _parse_json_output(run_outputs: dict | None) -> dict:
    """Tool runs return {"output": [{"type": "text", "text": "<json string>"}]}."""
    if not run_outputs:
        return {}
    out = run_outputs.get("output")
    if isinstance(out, list) and out and isinstance(out[0], dict):
        text = out[0].get("text", "")
        try:
            return json.loads(text)
        except Exception:
            return {}
    return {}


def fetch_langsmith_metadata(client: Client, project_ids: dict, thread_id: str) -> dict:
    """Pull enrichment metadata for one thread_id from LangSmith.

    Searches every known project (the main project plus each Okta_one_*
    category project in ``project_ids``): the turn's platform trace is in the
    main project and each skill execution is a detached trace in its category
    project. Returns a flat dict of columns to merge into the result row.
    Every field defaults to "" / None so a lookup miss (trace not found, still
    ingesting) doesn't blow up the row — it just leaves those columns blank.
    """
    meta = {
        "trace_found": False,
        "trace_project": "",
        "run_status": "",
        "total_tokens": None,
        "total_cost": None,
        "total_latency_s": None,
        "node_count": None,
        "slowest_node": "",
        "slowest_node_s": None,
        "skill_name_trace": "",
        "skill_path_trace": "",
        "matched_policy": "",
        "policy_confidence": "",
        "escalation_outcome": "",
        "case_category_hint": "",
        "ticket_status": "",
        "ticket_form_name": "",
        "hitl_kind": "",
        "hitl_status": "",
        "kendra_queries": "",
        "error_message": "",
        "trace_url": "",
    }
    runs = []
    run_project = {}
    errors = []
    for project_name in dict.fromkeys([*LS_PROJECTS, *project_ids]):
        try:
            found = list(client.list_runs(
                project_name=project_name,
                filter=f'and(eq(metadata_key, "thread_id"), eq(metadata_value, "{thread_id}"))',
                limit=100,
            ))
        except Exception as e:
            errors.append(f"{project_name}: {e}")
            continue
        for r in found:
            run_project[r.id] = project_name
        runs.extend(found)

    if not runs:
        if errors:
            meta["error_message"] = " | ".join(errors)[:300]
        return meta

    meta["trace_found"] = True
    # The turn is one platform root plus a detached `skill_execution` root per
    # skill (in its category project). Status/latency come from the turn root;
    # tokens/cost are summed across all roots, each root already totalling its
    # own trace.
    roots = [r for r in runs if r.parent_run_id is None]
    skill_roots = [r for r in roots if r.name == "skill_execution"]
    turn_roots = [r for r in roots if r.name != "skill_execution"] or roots
    root = min(turn_roots or runs, key=lambda r: r.start_time)
    meta["trace_project"] = run_project[root.id]

    meta["run_status"] = root.status or ""
    totals = [root, *skill_roots]
    token_vals = [r.total_tokens for r in totals if r.total_tokens is not None]
    cost_vals = [r.total_cost for r in totals if r.total_cost is not None]
    meta["total_tokens"] = sum(token_vals) if token_vals else None
    meta["total_cost"] = float(sum(cost_vals)) if cost_vals else None
    if root.start_time and root.end_time:
        meta["total_latency_s"] = round((root.end_time - root.start_time).total_seconds(), 2)
    meta["node_count"] = len(runs)
    meta["trace_url"] = _trace_url(project_ids.get(meta["trace_project"], ""), str(root.id))
    if root.error:
        meta["error_message"] = str(root.error)[:300]

    # Walk every child run in chronological order — a turn can hand off between
    # multiple skills (e.g. people_team_knowledge -> people_team_escalation),
    # so the root run's own tag alone can misrepresent where the turn ended up.
    skills_in_order = []
    for r in sorted(runs, key=lambda r: r.start_time):
        for t in (r.tags or []):
            if t.startswith("skill:"):
                name = t.split(":", 1)[1]
                if not skills_in_order or skills_in_order[-1] != name:
                    skills_in_order.append(name)
    meta["skill_name_trace"] = skills_in_order[-1] if skills_in_order else ""
    meta["skill_path_trace"] = " -> ".join(skills_in_order)

    # Slowest child node (by wall-clock duration).
    slowest = None
    for r in runs:
        if r.name == "skill_execution" or not (r.start_time and r.end_time):
            continue
        d = (r.end_time - r.start_time).total_seconds()
        if slowest is None or d > slowest[1]:
            slowest = (r.name, d)
    if slowest:
        meta["slowest_node"], meta["slowest_node_s"] = slowest[0], round(slowest[1], 2)

    # escalation_tool: which policy matched, at what confidence, and outcome type.
    esc_run = next((r for r in runs if r.name == "escalation_tool"), None)
    if esc_run is not None:
        full = client.read_run(esc_run.id)
        parsed = _parse_json_output(full.outputs)
        meta["matched_policy"] = parsed.get("matched_policy_name", "")
        meta["policy_confidence"] = parsed.get("confidence", "")
        outcome = parsed.get("outcome") or {}
        meta["escalation_outcome"] = outcome.get("type", "")
        meta["case_category_hint"] = outcome.get("category_hint", "")

    # prepare_hr_case / submit_hr_case: ticket form + status.
    case_run = next((r for r in runs if r.name in ("submit_hr_case", "prepare_hr_case")), None)
    if case_run is not None:
        full = client.read_run(case_run.id)
        parsed = _parse_json_output(full.outputs)
        meta["ticket_status"] = parsed.get("status", "")
        meta["ticket_form_name"] = parsed.get("form_name", "")
        if not meta["case_category_hint"]:
            meta["case_category_hint"] = parsed.get("case_category", "") or parsed.get("category", "")

    # hitl_gate: whether a human/tool_approval gate fired and its resolution.
    gate_run = next((r for r in runs if r.name == "hitl_gate"), None)
    if gate_run is not None:
        full = client.read_run(gate_run.id)
        pending = (full.outputs or {}).get("pending_hitl") or {}
        meta["hitl_kind"] = pending.get("kind", "")
        meta["hitl_status"] = pending.get("status", "")

    # KendraSearch queries actually issued (RAG grounding signal).
    kendra_runs = [r for r in runs if r.name == "KendraSearch"]
    if kendra_runs:
        queries = []
        for r in kendra_runs:
            full = client.read_run(r.id)
            q = (full.inputs or {}).get("query", "")
            if q:
                queries.append(q)
        meta["kendra_queries"] = " | ".join(queries)

    return meta


# ── Orchestration ────────────────────────────────────────────────────────────
async def run_all(tasks: list[dict]) -> list[dict]:
    sem = asyncio.Semaphore(CONC)
    results: list[dict | None] = [None] * len(tasks)
    done = 0
    lock = asyncio.Lock()

    async def run_one(i: int):
        nonlocal done
        async with sem:
            async with httpx.AsyncClient() as c:
                results[i] = await drive_question(c, tasks[i])
        async with lock:
            done += 1
            if done % 5 == 0 or done == len(tasks):
                print(f"  driven {done}/{len(tasks)}", flush=True)

    await asyncio.gather(*(run_one(i) for i in range(len(tasks))))
    return [r for r in results if r]


def enrich_all(rows: list[dict]) -> list[dict]:
    client = _get_ls_client()
    project_ids = {}
    for project_name in LS_PROJECTS:
        try:
            project = client.read_project(project_name=project_name)
            project_ids[project_name] = str(project.id)
        except Exception as e:
            print(f"WARNING: could not resolve LangSmith project '{project_name}': {e}")
    try:
        for project in client.list_projects(name_contains=CATEGORY_PROJECT_PREFIX):
            if project.name.startswith(CATEGORY_PROJECT_PREFIX):
                project_ids.setdefault(project.name, str(project.id))
    except Exception as e:
        print(f"WARNING: could not list {CATEGORY_PROJECT_PREFIX}* projects: {e}")

    for i, row in enumerate(rows, 1):
        meta = fetch_langsmith_metadata(client, project_ids, row["thread_id"]) if row["thread_id"] else {}
        row.update(meta)
        if i % 10 == 0 or i == len(rows):
            print(f"  enriched {i}/{len(rows)}", flush=True)
    return rows


# ── Excel output ─────────────────────────────────────────────────────────────
RESULT_COLUMNS = [
    # identity / input
    ("row_num", "Row #"),
    ("scenario", "Scenario"),
    ("trigger_keywords", "Trigger Keyword"),
    ("question", "Question"),
    ("expected_behavior", "Expected Behavior"),
    # what happened
    ("final_answer", "Agent Final Answer"),
    ("has_interrupt", "Had Interrupt"),
    ("interrupt_type", "Interrupt Type"),
    ("interrupt_questions", "Interrupt Prompt"),
    ("case_number", "Case/Ticket #"),
    # business-readable escalation signal
    ("matched_policy", "Matched Escalation Policy"),
    ("policy_confidence", "Policy Confidence"),
    ("escalation_outcome", "Escalation Outcome"),
    ("case_category_hint", "Case Category"),
    ("ticket_status", "Ticket Status"),
    ("ticket_form_name", "Ticket Form Name"),
    ("hitl_kind", "HITL Kind"),
    ("hitl_status", "HITL Status"),
    ("skill_name_trace", "Skill (from trace)"),
    ("skill_path_trace", "Skill Path (from trace)"),
    ("kendra_queries", "Kendra Queries"),
    # engineering
    ("run_status", "Run Status"),
    ("total_latency_s", "Total Latency (s)"),
    ("total_tokens", "Total Tokens"),
    ("total_cost", "Total Cost ($)"),
    ("node_count", "Node Count"),
    ("slowest_node", "Slowest Node"),
    ("slowest_node_s", "Slowest Node (s)"),
    ("error_message", "Error"),
    ("error", "Driver Error"),
    # traceability
    ("thread_id", "Thread ID"),
    ("trace_found", "Trace Found in LangSmith"),
    ("trace_project", "Trace Project"),
    ("trace_url", "LangSmith Trace URL"),
]

_HEADER_FILL = PatternFill(start_color="1F4E78", end_color="1F4E78", fill_type="solid")
_HEADER_FONT = Font(color="FFFFFF", bold=True)


def write_report(rows: list[dict], out_path: Path) -> None:
    import pandas as pd

    df = pd.DataFrame(rows)
    ordered_keys = [k for k, _ in RESULT_COLUMNS if k in df.columns]
    df = df[ordered_keys]
    df = df.rename(columns=dict(RESULT_COLUMNS))

    with pd.ExcelWriter(out_path, engine="openpyxl") as writer:
        df.to_excel(writer, sheet_name="Results", index=False)

        ws = writer.sheets["Results"]
        for col_idx, col_name in enumerate(df.columns, 1):
            cell = ws.cell(row=1, column=col_idx)
            cell.fill = _HEADER_FILL
            cell.font = _HEADER_FONT
            width = min(max(len(col_name) + 2, 12), 60)
            ws.column_dimensions[get_column_letter(col_idx)].width = width
        ws.freeze_panes = "A2"

        # ── Summary sheet ──
        summary_rows = []
        total = len(rows)
        n_error = sum(1 for r in rows if r.get("error"))
        n_interrupt = sum(1 for r in rows if r.get("has_interrupt"))
        n_ticketed = sum(1 for r in rows if r.get("case_number") or r.get("ticket_status") == "ready_to_submit")
        n_trace_found = sum(1 for r in rows if r.get("trace_found"))
        def _nums(key):
            out = []
            for r in rows:
                v = r.get(key)
                if v is None:
                    continue
                try:
                    out.append(float(v))
                except (TypeError, ValueError):
                    continue
            return out

        costs = _nums("total_cost")
        lats = _nums("total_latency_s")

        summary_rows.append({"metric": "Total questions", "value": total})
        summary_rows.append({"metric": "Driver errors", "value": n_error})
        summary_rows.append({"metric": "Had HITL interrupt", "value": n_interrupt})
        summary_rows.append({"metric": "Ticket/case created or ready", "value": n_ticketed})
        summary_rows.append({"metric": "LangSmith trace found", "value": f"{n_trace_found}/{total}"})
        summary_rows.append({"metric": "Avg latency (s)", "value": round(sum(lats) / len(lats), 2) if lats else None})
        summary_rows.append({"metric": "Avg cost ($)", "value": round(sum(costs) / len(costs), 4) if costs else None})
        summary_rows.append({"metric": "Total cost ($)", "value": round(sum(costs), 4) if costs else None})

        pd.DataFrame(summary_rows).to_excel(writer, sheet_name="Summary", index=False, startrow=0)

        # Breakdown by scenario
        by_scenario = {}
        for r in rows:
            s = r.get("scenario") or "(none)"
            by_scenario.setdefault(s, {"count": 0, "errors": 0, "interrupts": 0, "ticketed": 0})
            by_scenario[s]["count"] += 1
            if r.get("error"):
                by_scenario[s]["errors"] += 1
            if r.get("has_interrupt"):
                by_scenario[s]["interrupts"] += 1
            if r.get("case_number"):
                by_scenario[s]["ticketed"] += 1
        scenario_df = pd.DataFrame([
            {"scenario": k, **v} for k, v in sorted(by_scenario.items())
        ])
        scenario_df.to_excel(writer, sheet_name="Summary", index=False, startrow=len(summary_rows) + 3)

        # Breakdown by escalation outcome
        by_outcome = {}
        for r in rows:
            o = r.get("escalation_outcome") or "(none)"
            by_outcome[o] = by_outcome.get(o, 0) + 1
        outcome_df = pd.DataFrame([{"escalation_outcome": k, "count": v} for k, v in sorted(by_outcome.items())])
        outcome_df.to_excel(
            writer, sheet_name="Summary", index=False,
            startrow=len(summary_rows) + 3 + len(scenario_df) + 3,
        )

        ws2 = writer.sheets["Summary"]
        ws2.column_dimensions["A"].width = 30
        ws2.column_dimensions["B"].width = 18

    print(f"Report saved: {out_path}")


# ── Main ──────────────────────────────────────────────────────────────────
async def main():
    tasks = load_questions()
    print(f"Loaded {len(tasks)} questions from {IN_XLSX.name} | conc={CONC} | {API}{PREFIX}")

    rows = await run_all(tasks)
    print(f"Driven {len(rows)} questions through the agent. Enriching with LangSmith metadata...")

    rows = enrich_all(rows)

    write_report(rows, OUT_XLSX)


if __name__ == "__main__":
    asyncio.run(main())
