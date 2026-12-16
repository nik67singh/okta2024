"""
Multi-turn HITL conversation evaluation pipeline.

Reads docs/hitl_context_annotated_dataset.xlsx, drives each multi-turn
conversation through the deployed agent N epochs, then uses Claude Opus
(via Bedrock) to judge:
  1. Behaviour match  — did the agent behave as described in expected_response?
  2. Form match       — did the agent trigger the expected HITL form (or correctly not trigger one)?

Results are written to docs/hitl_eval_results.csv.

Run:
    cd /Users/hrishikesh.kumar/atko/okta-one-evals/backend/agent
    EVAL_SESSION_COOKIE='<okta1_session>' AWS_PROFILE=okta-bt-genai-infra-dev \
    EPOCHS=5 CONC=3 \
    ./.venv/bin/python evals/scripts/run_hitl_evals.py

Prerequisites:
    1. VPN on.
    2. AWS SSO refreshed: aws sso login --profile okta-bt-genai-infra-dev
       (Bedrock Opus judge requires this.)
    3. Get a fresh okta1_session cookie from DevTools → Application → Cookies.
    4. Input xlsx: docs/hitl_context_annotated_dataset.xlsx (must exist).
"""

import asyncio, csv, json, os, re, sys
import boto3, httpx, openpyxl

# ── Config ────────────────────────────────────────────────────────────────────
API              = os.environ.get("DRIVE_API", "https://one.dev.atko.ai")
PREFIX           = os.environ.get("DRIVE_PREFIX", "/api/v2")
LANGGRAPH_PREFIX = os.environ.get("DRIVE_LANGGRAPH_PREFIX", "/api/langgraph")
COOKIE   = f"okta1_session={os.environ['EVAL_SESSION_COOKIE']}"
EPOCHS   = int(os.environ.get("EPOCHS", "5"))
CONC     = int(os.environ.get("CONC", "3"))
XLSX     = os.environ.get("HITL_XLSX", os.path.join(
           os.path.dirname(os.path.abspath(__file__)),
           "hitl_context_annotated_dataset (2).xlsx"))
OUT      = os.environ.get("HITL_OUT", os.path.join(
           os.path.dirname(os.path.abspath(__file__)), "hitl_eval_results.csv"))

MODEL = "us.anthropic.claude-opus-4-7"

_session = boto3.Session(profile_name=os.environ.get("AWS_PROFILE", "okta-bt-genai-infra-dev"))
_bedrock = _session.client("bedrock-runtime", region_name="us-west-2")

def _invoke_opus(system: str, human: str) -> str:
    resp = _bedrock.converse(
        modelId=MODEL,
        system=[{"text": system}],
        messages=[{"role": "user", "content": [{"text": human}]}],
        inferenceConfig={"maxTokens": 400},
    )
    return resp["output"]["message"]["content"][0]["text"]

# ── Load conversations from xlsx ──────────────────────────────────────────────
def load_conversations() -> list[dict]:
    wb = openpyxl.load_workbook(XLSX, data_only=True, read_only=True)
    sheet_name = os.environ.get("HITL_SHEET", wb.sheetnames[0])
    ws = wb[sheet_name]
    rows = list(ws.iter_rows(values_only=True))

    grouped: dict[float, list] = {}
    for r in rows[1:]:
        rid = r[0]
        if rid is None:
            continue
        grouped.setdefault(rid, []).append(r)

    conversations = []
    for rid, turns in grouped.items():
        turns_sorted = sorted(turns, key=lambda r: r[2] or 0)
        conversations.append({
            "request_id": rid,
            "turns": [
                {
                    "turn": int(t[2]),
                    "question": str(t[1]).strip(),
                    "expected_response": str(t[3]).strip() if t[3] else "",
                    "expected_form": str(t[4]).strip() if t[4] else "NA",
                }
                for t in turns_sorted if t[1]
            ],
        })
    return conversations

# ── Agent API helpers ─────────────────────────────────────────────────────────
async def _post(c: httpx.AsyncClient, tid: str, msg: str, form_values: dict | None = None) -> dict | None:
    """Stream a message and return the last 'values' SSE payload."""
    last = None; cur = ""; buf = ""
    body = {"message": msg}
    if form_values:
        body["form_values"] = form_values
    async with c.stream(
        "POST",
        f"{API}{LANGGRAPH_PREFIX}/threads/{tid}/runs/stream",
        headers={"Cookie": COOKIE, "Content-Type": "application/json"},
        json=body, timeout=300,
    ) as s:
        async for ln in s.aiter_lines():
            if ln.startswith("event: "):   cur = ln[7:].strip(); buf = ""
            elif ln.startswith("data: "):  buf += ln[6:]
            elif ln == "" and cur == "values" and buf:
                last = buf
    return json.loads(last) if last else None

def _extract_interrupt(vv: dict) -> dict | None:
    """Extract __interrupt__ from the last SSE values payload, if present."""
    items = vv.get("__interrupt__")
    if not items:
        return None
    # Each item has {"value": {...}, "id": "..."}
    return items[0].get("value") if items else None

import datetime as _dt

def _auto_form_values(form: dict) -> dict:
    """Generate placeholder answers for ask_user form fields so the agent can continue."""
    vals = {}
    for field in form.get("fields", []):
        fid = field.get("id")
        if not fid or field.get("readonly"):
            continue
        ct = field.get("component_type", "")
        if ct == "date_picker":
            vals[fid] = (_dt.date.today() + _dt.timedelta(days=7)).isoformat()
        elif ct in ("input_text", "textarea"):
            vals[fid] = "N/A"
        elif ct == "select":
            opts = field.get("options") or []
            vals[fid] = opts[0].get("value", "option1") if opts else "option1"
        elif ct == "checkbox":
            vals[fid] = "true"
    return vals

async def _create_thread(c: httpx.AsyncClient) -> str:
    r = await c.post(
        f"{API}{LANGGRAPH_PREFIX}/threads",
        headers={"Cookie": COOKIE, "Content-Type": "application/json"},
        json={}, timeout=30,
    )
    if r.status_code not in (200, 201):
        raise RuntimeError(f"Thread create failed HTTP {r.status_code}")
    return r.json()["thread_id"]

_FORM_RE = re.compile(
    r"\b(?:form|case|ticket|request)\b.{0,60}?(?:\"([^\"]+)\"|'([^']+)'|:\s*([A-Z][A-Za-z &/-]{3,60}))",
    re.I,
)
_CASE_RE = re.compile(r"\b(?:INC|RITM|REQ|HRC|CS|TASK)\d{5,}\b")

def _extract_form(text: str) -> str:
    """Best-effort extraction of form name from agent response."""
    m = _FORM_RE.search(text)
    if m:
        return (m.group(1) or m.group(2) or m.group(3) or "").strip()
    return ""

# ── Opus judge ────────────────────────────────────────────────────────────────
_JUDGE_SYS = (
    "You are an evaluator for an HR/IT assistant agent. "
    "Given a conversation turn, the EXPECTED BEHAVIOUR description, "
    "the EXPECTED FORM (or NA if no form expected), and the ACTUAL AGENT RESPONSE, "
    "score two dimensions and write a detailed report:\n"
    "1. behaviour_match (0-3): 0=completely off, 1=partially, 2=mostly, 3=exactly matches the described behaviour\n"
    "2. form_match: 'yes' if the agent triggered/mentioned the expected form (or correctly gave no form when NA), "
    "'no' otherwise, 'na' if expected_form is NA and no form was expected\n"
    "3. report: 2-4 sentences covering — what the agent did well, what it missed, "
    "whether the HITL form was triggered correctly, and one concrete suggestion to improve.\n"
    "Return STRICT JSON only: "
    '{"behaviour_match": <0-3>, "form_match": "yes|no|na", "reasoning": "<one sentence summary>", '
    '"report": "<2-4 sentence detailed analysis>"}'
)

def judge(question: str, expected_response: str, expected_form: str, actual_response: str) -> dict:
    human = (
        f"QUESTION: {question}\n"
        f"EXPECTED BEHAVIOUR: {expected_response}\n"
        f"EXPECTED FORM: {expected_form}\n"
        f"ACTUAL AGENT RESPONSE: {actual_response}"
    )
    try:
        out = _invoke_opus(_JUDGE_SYS, human)
        j = json.loads(out[out.find("{"):out.rfind("}")+1])
        return {
            "behaviour_match": j.get("behaviour_match", 0),
            "form_match": j.get("form_match", "no"),
            "reasoning": j.get("reasoning", ""),
            "report": j.get("report", ""),
        }
    except Exception as e:
        return {"behaviour_match": 0, "form_match": "error", "reasoning": str(e)[:100], "report": ""}

# ── Drive one conversation epoch ──────────────────────────────────────────────
async def drive_epoch(c: httpx.AsyncClient, conv: dict, epoch: int) -> list[dict]:
    tid = await _create_thread(c)
    results = []
    run_ts = __import__("datetime").datetime.now(__import__("datetime").timezone.utc).isoformat(timespec="seconds")
    for turn in conv["turns"]:
        q        = turn["question"]
        exp      = turn["expected_response"]
        exp_form = turn["expected_form"]

        vv = await _post(c, tid, q)
        actual = (vv or {}).get("final_answer") or ""
        form_triggered = ""
        hitl_triggered = False
        interrupt      = None

        # __interrupt__ is embedded in the last SSE values payload when the agent pauses
        interrupt = _extract_interrupt(vv or {})
        if interrupt:
            int_type = interrupt.get("type") or ""
            form     = interrupt.get("form") or {}

            if int_type == "ask_user":
                # Agent is collecting clarifying info — auto-answer and continue the turn loop
                fv = _auto_form_values(form)
                vv2 = await _post(c, tid, interrupt.get("question") or "proceed", form_values=fv or None)
                # The resumed stream may itself trigger tool_approval
                interrupt2 = _extract_interrupt(vv2 or {})
                if interrupt2 and interrupt2.get("type") == "tool_approval":
                    interrupt = interrupt2
                    int_type  = "tool_approval"
                    form      = interrupt2.get("form") or {}
                    actual    = (vv2 or {}).get("final_answer") or actual
                else:
                    actual = (vv2 or {}).get("final_answer") or actual

            if int_type == "tool_approval":
                # Agent is about to submit a ticket — capture all details and stop
                hitl_triggered = True
                form_triggered = form.get("title") or interrupt.get("tool_name") or int_type
                actual = (
                    f"[HITL tool_approval: tool={interrupt.get('tool_name','')} "
                    f"form_title={form.get('title','')} "
                    f"summary={interrupt.get('summary','')!r}] | agent_answer={actual}"
                )
                # Auto-approve/submit to let the conversation continue
                # await _post(c, tid, "approve")
                scores = judge(q, exp, exp_form, actual)
                results.append({
                    "request_id":      conv["request_id"],
                    "thread_id":       tid,
                    "epoch":           epoch,
                    "turn":            turn["turn"],
                    "total_turns":     len(conv["turns"]),
                    "question":        q,
                    "expected_response": exp,
                    "expected_form":   exp_form,
                    "actual_response": actual.replace("\n", " ").strip(),
                    "form_triggered":  form_triggered,
                    "behaviour_match": scores["behaviour_match"],
                    "form_match":      scores["form_match"],
                    "reasoning":       scores["reasoning"],
                    "report":          scores["report"],
                    "metadata": json.dumps({
                        "run_timestamp":       run_ts,
                        "judge_model":         MODEL,
                        "api_endpoint":        f"{API}{PREFIX}",
                        "epochs_total":        EPOCHS,
                        "concurrency":         CONC,
                        "hitl_gate_triggered": hitl_triggered,
                        "interrupt_type":      int_type,
                        "interrupt_detail":    interrupt,
                        "empty_response":      actual.strip() == "",
                    }),
                })
                break  # stop processing further turns once tool_approval is hit
            elif int_type not in ("ask_user", "tool_approval"):
                # Unknown interrupt type — record and stop
                hitl_triggered = True
                form_triggered = form.get("title") or int_type
                actual = (
                    f"[HITL interrupt: type={int_type} form_title={form.get('title','')} "
                    f"question={interrupt.get('question','')!r}] | agent_answer={actual}"
                )

        if not form_triggered:
            form_triggered = _extract_form(actual)

        scores = judge(q, exp, exp_form, actual)
        results.append({
            "request_id":      conv["request_id"],
            "thread_id":       tid,
            "epoch":           epoch,
            "turn":            turn["turn"],
            "total_turns":     len(conv["turns"]),
            "question":        q,
            "expected_response": exp,
            "expected_form":   exp_form,
            "actual_response": actual.replace("\n", " ").strip(),
            "form_triggered":  form_triggered,
            "behaviour_match": scores["behaviour_match"],
            "form_match":      scores["form_match"],
            "reasoning":       scores["reasoning"],
            "report":          scores["report"],
            "metadata": json.dumps({
                "run_timestamp":    run_ts,
                "judge_model":      MODEL,
                "api_endpoint":     f"{API}{PREFIX}",
                "epochs_total":     EPOCHS,
                "concurrency":      CONC,
                "hitl_gate_triggered": hitl_triggered,
                "interrupt_type": interrupt.get("type") if interrupt else None,
                "interrupt_detail": interrupt,
                "empty_response":   actual.strip() == "",
            }),
        })

    return results

# ── Main ─────────────────────────────────────────────────────────────────────
async def go():
    convs = load_conversations()
    print(f"Loaded {len(convs)} conversations | epochs={EPOCHS} | conc={CONC} | {API}{PREFIX}")

    fields = [
        "request_id", "thread_id", "epoch", "turn", "total_turns", "question",
        "expected_response", "expected_form", "actual_response",
        "form_triggered", "behaviour_match", "form_match",
        "reasoning", "report", "metadata",
    ]

    sem   = asyncio.Semaphore(CONC)
    lock  = asyncio.Lock()
    all_results: list[dict] = []
    done  = 0
    total = len(convs) * EPOCHS

    async def run_one(conv, epoch):
        nonlocal done
        async with sem:
            try:
                async with httpx.AsyncClient() as c:
                    rows = await drive_epoch(c, conv, epoch)
            except Exception as e:
                rows = [{
                    "request_id": conv["request_id"], "epoch": epoch,
                    "turn": 0, "question": "", "expected_response": "",
                    "expected_form": "", "actual_response": str(e)[:200],
                    "form_triggered": "", "behaviour_match": 0,
                    "form_match": "error", "reasoning": "run failed",
                }]
        async with lock:
            all_results.extend(rows)
            done += 1
            with open(OUT, "w", newline="", encoding="utf-8") as f:
                w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
                w.writeheader()
                w.writerows(all_results)
            print(f"  {done}/{total} (conv={conv['request_id']} epoch={epoch})", flush=True)

    tasks = [run_one(conv, ep) for conv in convs for ep in range(1, EPOCHS + 1)]
    await asyncio.gather(*tasks)

    # Summary
    print("\n===== SUMMARY =====")
    for conv in convs:
        rid = conv["request_id"]
        rows = [r for r in all_results if r["request_id"] == rid]
        for turn_num in sorted({r["turn"] for r in rows}):
            turn_rows = [r for r in rows if r["turn"] == turn_num]
            avg_bm    = sum(r["behaviour_match"] for r in turn_rows) / len(turn_rows)
            form_yes  = sum(1 for r in turn_rows if r["form_match"] == "yes")
            print(f"  conv={rid} turn={turn_num} | behaviour_match avg={avg_bm:.1f}/3 "
                  f"| form_match={form_yes}/{len(turn_rows)}")
    print(f"\nWrote {OUT}")

asyncio.run(go())
