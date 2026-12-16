"""
Skill-routing check: drive a set of questions through the deployed agent and
record which skill actually handled each one (from the LangSmith trace tags),
compared against an expected_skill column if the source dataset has one.

Source of questions: a LangSmith dataset (e.g. PopsRouting / PopsRouting).
Target: any environment via env vars — defaults to UAT.

Writes an xlsx with one row per question: the question text, expected_skill
(if present in the dataset), the actual routed skill + full skill path from
the trace, thread_id, and a clickable LangSmith trace URL.

Run:
    cd /Users/hrishikesh.kumar/atko/okta-one-evals/backend/agent
    EVAL_SESSION_COOKIE='<okta1_session for the target env>' \
    ./.venv/bin/python evals/scripts/run_routing_check.py

Prerequisites:
    1. VPN on.
    2. LangSmith open and logged in in the browser (for the target env).
    3. Get a fresh okta1_session cookie for the target environment
       (DevTools → Application → Cookies on one.uat.atko.ai or one.dev.atko.ai).

Env:
    EVAL_SESSION_COOKIE (required) — okta1_session cookie for ROUTING_API's environment.
    ROUTING_DATASET   — LangSmith dataset name to read questions from (default: PopsRouting)
    ROUTING_API       — agent frontend-proxy base (default: https://one.uat.atko.ai)
    ROUTING_PREFIX    — API path prefix on ROUTING_API (default: /api)
    ROUTING_ENV_FILE  — env file to source LangSmith creds from if not already set
                        (default: docs/newenv.uat.env)
    ROUTING_PROJECT   — LangSmith project to pull routing traces from (default: Okta_one_People)
    ROUTING_CONC      — concurrency (default: 5)
    ROUTING_LIMIT     — 0 = all rows (default), else first N rows
    ROUTING_OUT       — output xlsx (default: docs/routing_check_results_<ts>.xlsx)
"""

import asyncio
import datetime as dt
import json
import os
import sys
from pathlib import Path

import httpx
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter

_AGENT_DIR = Path(__file__).resolve().parent.parent.parent  # evals/scripts/ -> evals/ -> agent/
_DOCS = _AGENT_DIR / "docs"

# ── Load LangSmith creds from an env file if not already in the environment ──
if not os.environ.get("LANGSMITH_API_KEY"):
    env_file = os.environ.get("ROUTING_ENV_FILE", str(_DOCS / "newenv.uat.env"))
    env_path = Path(env_file)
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
API = os.environ.get("ROUTING_API", "https://one.uat.atko.ai")
PREFIX = os.environ.get("ROUTING_PREFIX", "/api")
COOKIE = f"okta1_session={os.environ['EVAL_SESSION_COOKIE']}"

DATASET_NAME = os.environ.get("ROUTING_DATASET", "PopsRouting")
CONC = int(os.environ.get("ROUTING_CONC", "5"))
LIMIT = int(os.environ.get("ROUTING_LIMIT", "0"))

def _next_versioned_path(dir_: Path, stem: str, suffix: str = ".xlsx") -> Path:
    """Return dir_/{stem}_v{N}.xlsx for the smallest N whose file doesn't exist yet."""
    n = 1
    while True:
        candidate = dir_ / f"{stem}_v{n}{suffix}"
        if not candidate.exists():
            return candidate
        n += 1


OUT_XLSX = Path(os.environ["ROUTING_OUT"]) if os.environ.get("ROUTING_OUT") else \
    _next_versioned_path(_DOCS, "routing_check_results")

LS_ENDPOINT = os.environ.get("LANGSMITH_ENDPOINT") or os.environ.get("LANGCHAIN_ENDPOINT")
LS_API_KEY = os.environ.get("LANGSMITH_API_KEY")
LS_TENANT_ID = os.environ.get("LANGSMITH_WORKSPACE_ID", "")
LS_HOST = (LS_ENDPOINT or "").split("/api")[0]

# A turn's platform trace lands in the main "okta-one-{env}" project; each
# skill execution is detached into its own trace in an "Okta_one_{category}"
# project (see agent_core/core/tracing.py). LS_PROJECTS holds the known
# defaults; the orchestration step adds every Okta_one_* project found in
# LangSmith, so a routing miss to any category is still found.
CATEGORY_PROJECT_PREFIX = "Okta_one_"
_ROUTING_ENV = os.environ.get("ROUTING_ENV", "uat")
LS_PROJECTS = [
    os.environ.get("ROUTING_PROJECT", "Okta_one_People"),
    os.environ.get("ROUTING_MAIN_PROJECT", f"okta-one-{_ROUTING_ENV}"),
]


# ── Read questions from a LangSmith dataset ─────────────────────────────────
def load_questions_from_dataset(client: Client) -> list[dict]:
    ds = client.read_dataset(dataset_name=DATASET_NAME)
    examples = list(client.list_examples(dataset_id=ds.id))
    tasks = []
    for i, ex in enumerate(examples, 1):
        inputs = ex.inputs or {}
        messages = inputs.get("messages") or []
        question = (messages[0].get("content") if messages else "") or ""
        outputs = ex.outputs or {}
        expected_skill = (outputs.get("metadata") or {}).get("expected_skill", "")
        if not question:
            continue
        tasks.append({
            "row_num": i,
            "question": question.strip(),
            "expected_skill": expected_skill,
            "example_id": str(ex.id),
        })
    if LIMIT > 0:
        tasks = tasks[:LIMIT]
    return tasks


# ── Agent streaming I/O ──────────────────────────────────────────────────────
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


async def _post(c: httpx.AsyncClient, tid: str, msg: str) -> dict | None:
    last = None
    cur = ""
    buf = ""
    async with c.stream(
        "POST", f"{API}{PREFIX}/langgraph/threads/{tid}/runs/stream",
        headers={"Cookie": COOKIE, "Content-Type": "application/json"},
        json={"message": msg}, timeout=300,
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


async def drive_question(c: httpx.AsyncClient, task: dict) -> dict:
    rec = {**task, "thread_id": "", "final_answer": "", "had_interrupt": False, "error": ""}
    try:
        tid = await _create_thread(c)
        rec["thread_id"] = tid
        vv = await _post(c, tid, task["question"])
        val = _itval(vv)
        rec["had_interrupt"] = bool(val)
        rec["final_answer"] = ((vv or {}).get("final_answer") or "").strip()
    except Exception as e:
        rec["error"] = str(e)[:300]
    return rec


# ── LangSmith enrichment: which skill actually handled the turn ─────────────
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


def fetch_routed_skill(client: Client, project_ids: dict, thread_id: str) -> dict:
    """Look up a thread's routing trace within UAT LangSmith.

    The turn's platform trace is in the main "okta-one-{env}" project and each
    skill execution is a detached trace in its Okta_one_{category} project. All
    live in the same UAT LangSmith instance/creds, so every project in
    ``project_ids`` is searched; a routing miss to any category is still found.
    """
    meta = {
        "trace_found": False,
        "trace_project": "",
        "actual_skill": "",
        "skill_path": "",
        "run_status": "",
        "total_latency_s": None,
        "trace_url": "",
        "langsmith_error": "",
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
            meta["langsmith_error"] = " | ".join(errors)[:300]
        return meta

    meta["trace_found"] = True
    # Status/latency come from the turn's platform root, not a detached skill root.
    roots = [r for r in runs if r.parent_run_id is None]
    turn_roots = [r for r in roots if r.name != "skill_execution"] or roots
    root = min(turn_roots or runs, key=lambda r: r.start_time)
    meta["trace_project"] = run_project[root.id]

    meta["run_status"] = root.status or ""
    if root.start_time and root.end_time:
        meta["total_latency_s"] = round((root.end_time - root.start_time).total_seconds(), 2)
    meta["trace_url"] = _trace_url(project_ids.get(meta["trace_project"], ""), str(root.id))

    skills_in_order = []
    for r in sorted(runs, key=lambda r: r.start_time):
        for t in (r.tags or []):
            if t.startswith("skill:"):
                name = t.split(":", 1)[1]
                if not skills_in_order or skills_in_order[-1] != name:
                    skills_in_order.append(name)
    meta["actual_skill"] = skills_in_order[-1] if skills_in_order else ""
    meta["skill_path"] = " -> ".join(skills_in_order)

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
            if done % 10 == 0 or done == len(tasks):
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
        meta = fetch_routed_skill(client, project_ids, row["thread_id"]) if row["thread_id"] else {}
        row.update(meta)
        if i % 20 == 0 or i == len(rows):
            print(f"  enriched {i}/{len(rows)}", flush=True)
    return rows


# ── Excel output ─────────────────────────────────────────────────────────────
RESULT_COLUMNS = [
    ("row_num", "Row #"),
    ("question", "Question"),
    ("expected_skill", "Expected Skill"),
    ("actual_skill", "Actual Skill (routed)"),
    ("skill_match", "Skill Match"),
    ("skill_path", "Skill Path (from trace)"),
    ("final_answer", "Agent Final Answer"),
    ("had_interrupt", "Had Interrupt"),
    ("run_status", "Run Status"),
    ("total_latency_s", "Total Latency (s)"),
    ("error", "Driver Error"),
    ("langsmith_error", "LangSmith Error"),
    ("thread_id", "Thread ID"),
    ("trace_found", "Trace Found in LangSmith"),
    ("trace_project", "Trace Project"),
    ("trace_url", "LangSmith Trace URL"),
]

_HEADER_FILL = PatternFill(start_color="1F4E78", end_color="1F4E78", fill_type="solid")
_HEADER_FONT = Font(color="FFFFFF", bold=True)


def write_report(rows: list[dict], out_path: Path) -> None:
    import pandas as pd

    for r in rows:
        exp = (r.get("expected_skill") or "").strip().lower()
        act = (r.get("actual_skill") or "").strip().lower()
        r["skill_match"] = "" if not exp else ("yes" if exp.replace(" ", "_") == act or exp == act else "no")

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

        total = len(rows)
        n_error = sum(1 for r in rows if r.get("error"))
        n_trace_found = sum(1 for r in rows if r.get("trace_found"))
        n_match_yes = sum(1 for r in rows if r.get("skill_match") == "yes")
        n_match_no = sum(1 for r in rows if r.get("skill_match") == "no")

        summary_rows = [
            {"metric": "Total questions", "value": total},
            {"metric": "Driver errors", "value": n_error},
            {"metric": "LangSmith trace found", "value": f"{n_trace_found}/{total}"},
            {"metric": "Skill match = yes", "value": n_match_yes},
            {"metric": "Skill match = no", "value": n_match_no},
        ]
        pd.DataFrame(summary_rows).to_excel(writer, sheet_name="Summary", index=False)

        by_skill = {}
        for r in rows:
            s = r.get("actual_skill") or "(none)"
            by_skill[s] = by_skill.get(s, 0) + 1
        skill_df = pd.DataFrame([{"actual_skill": k, "count": v} for k, v in sorted(by_skill.items())])
        skill_df.to_excel(writer, sheet_name="Summary", index=False, startrow=len(summary_rows) + 3)

        ws2 = writer.sheets["Summary"]
        ws2.column_dimensions["A"].width = 30
        ws2.column_dimensions["B"].width = 18

    print(f"Report saved: {out_path}")


# ── Main ──────────────────────────────────────────────────────────────────
async def main():
    client = _get_ls_client()
    tasks = load_questions_from_dataset(client)
    print(f"Loaded {len(tasks)} questions from dataset '{DATASET_NAME}' | conc={CONC} | {API}{PREFIX}")

    rows = await run_all(tasks)
    print(f"Driven {len(rows)} questions through the agent. Enriching with LangSmith routing metadata...")

    rows = enrich_all(rows)

    write_report(rows, OUT_XLSX)


if __name__ == "__main__":
    asyncio.run(main())
