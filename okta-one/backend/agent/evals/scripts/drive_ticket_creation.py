"""
Adaptive multi-turn conversation driver: for each Golden-List question, talk to
the deployed agent (one.dev /api) and DRIVE toward a People Portal case, then
RECORD the natural outcome (ticketed / approved_snow_error / faq / refused /
maxturns).

Hybrid answering:
  - If the agent asks for HR service / Category / Sub-Category -> answer from the
    question's mapping row (Sub-Category inferred from category/routing key).
  - Anything else (dates, names, reasons) -> an LLM user-simulator invents
    plausible values from the original intent + a fixed test persona.
  - On a tool_approval gate -> capture the agent's chosen HR service + Category
    from the gate tool_args (to compare vs the mapping row), then send "approve".

Captured per question:
  - full conversation flow (transcript, untruncated)
  - outcome + (if created) case number, (if not) the exact agent error/refusal text
  - agent's chosen HR service / category + class_match vs the mapping row

Source: "HR Service and Category Mapping" sheet (Golden List), skipping the
"Excluded HR Services" sheet.

Run:
    cd /Users/hrishikesh.kumar/atko/okta-one-evals/backend/agent
    EVAL_SESSION_COOKIE='<okta1_session>' AWS_PROFILE=okta-bt-genai-infra-dev \
    DRIVE_LIMIT=0 DRIVE_CONC=5 \
    ./.venv/bin/python evals/scripts/drive_ticket_creation.py

Prerequisites:
    1. VPN on.
    2. AWS SSO refreshed: aws sso login --profile okta-bt-genai-infra-dev
       (LLM user-simulator uses Bedrock.)
    3. Get a fresh okta1_session cookie from DevTools → Application → Cookies.
    ⚠ WARNING: 'ticketed' outcomes create REAL ServiceNow cases in dev.

Env:
    EVAL_SESSION_COOKIE (required) — okta1_session cookie for the deployed API.
    DRIVE_LIMIT     — 0 = all rows (default), else first N rows
    DRIVE_CONC      — concurrency (default: 3)
    DRIVE_ONLY      — comma-separated routing_key subset to run only specific rows
    DRIVE_OUT       — output xlsx path (default: docs/drive_ticket_results_<ts>.xlsx)
    DRIVE_API       — agent API base (default: https://one.dev.atko.ai)
    DRIVE_PREFIX    — API path prefix (default: /api)
    DRIVE_MAX_TURNS — max conversation turns per question (default: 8)
"""
import os, re, json, asyncio, csv, httpx, openpyxl
import boto3
from langchain_aws import ChatBedrockConverse

_DOCS = os.path.dirname(os.path.abspath(__file__))
API = os.environ.get("DRIVE_API", "https://one.dev.atko.ai")
PREFIX = os.environ.get("DRIVE_PREFIX", "/api")
COOKIE = f"okta1_session={os.environ['EVAL_SESSION_COOKIE']}"
XLSX = os.path.join(_DOCS, "ServiceNow People Portal - Case Fields and Picklist Options for Okta One.xlsx")
OUT = os.environ.get("DRIVE_OUT", os.path.join(_DOCS, "drive_ticket_results.csv"))
CONC = int(os.environ.get("DRIVE_CONC", "3"))
LIMIT = int(os.environ.get("DRIVE_LIMIT", "0"))
ONLY = set(x for x in os.environ.get("DRIVE_ONLY", "").split(",") if x)
MAX_TURNS = int(os.environ.get("DRIVE_MAX_TURNS", "6"))
MODEL = "us.anthropic.claude-sonnet-4-6-20251001-v1:0"
PERSONA = ("you are Hrishikesh Kumar, a full-time Okta employee in the US, employee ID E0099123, "
           "manager deepankar.chanda@okta.com, in BT Engineering Services. For any other person "
           "(colleague, new hire, direct report) invent a realistic name + email. For dates use "
           "specific near-future dates in 2026. Invent any other plausible specifics (amounts, "
           "reasons, IDs) confidently rather than asking the assistant.")
_CASE_RE = re.compile(r"\b(?:INC|RITM|REQ|HRC|CS|TASK)\d{5,}\b")
_TYPE_RE = re.compile(r"\*\*(?:Type|HR Service|Case Type)[:*]*\s*\**\s*([^\n*]+)", re.I)
_SNOW_ERR = ("security constraint", "wasn't created", "was not created", "didn't go through",
             "did not go through", "couldn't be created", "blocked", "declined at the approval")

_llm = ChatBedrockConverse(client=boto3.client("bedrock-runtime", region_name="us-west-2"),
                           model=MODEL, temperature=0.0, max_tokens=500)

# ---- load questions ----
wb = openpyxl.load_workbook(XLSX, data_only=True, read_only=True)
def _excluded():
    out = set()
    for sn in wb.sheetnames:
        if sn.lower().startswith("excluded"):
            for r in wb[sn].iter_rows(values_only=True):
                if r and r[0] and "list of" not in str(r[0]).lower():
                    out.add(str(r[0]).strip().lower())
    return out
EXCL = _excluded()
ws = wb["HR Service and Category Mapping"]
rows = list(ws.iter_rows(values_only=True)); hdr = [str(c) if c else "" for c in rows[0]]
def col(name):
    for i, h in enumerate(hdr):
        if name.lower() in h.lower(): return i
    return None
SV, CA, GL, RK = col("HR Service"), col("Category"), col("Golden"), col("Routing")
def g(r, i): return (str(r[i]).strip() if i is not None and i < len(r) and r[i] is not None else "")
tasks = []; cur = ""
for r in rows[1:]:
    if g(r, SV): cur = g(r, SV)
    q = g(r, GL)
    if not q or not cur: continue
    if cur.strip().lower() in EXCL: continue
    q = q.split("\n")[0].strip()
    tasks.append({"hr_service": cur, "category": g(r, CA), "routing_key": g(r, RK), "question": q})
if ONLY: tasks = [t for t in tasks if t["routing_key"] in ONLY]
if LIMIT > 0: tasks = tasks[:LIMIT]
print(f"driving {len(tasks)} questions | conc={CONC} | max_turns={MAX_TURNS} | {API}{PREFIX}", flush=True)

# ---- agent I/O ----
def itval(vv):
    it = (vv or {}).get("__interrupt__") or []
    return (it[0].get("value", {}) or {}) if it and isinstance(it[0], dict) else None

async def post(c, tid, m):
    last = None; cur = ""; buf = ""
    async with c.stream("POST", f"{API}{PREFIX}/langgraph/threads/{tid}/runs/stream",
                        headers={"Cookie": COOKIE, "Content-Type": "application/json"},
                        json={"message": m}, timeout=300) as s:
        async for ln in s.aiter_lines():
            if ln.startswith("event: "): cur = ln[7:].strip(); buf = ""
            elif ln.startswith("data: "): buf += ln[6:]
            elif ln == "" and cur == "values" and buf: last = buf
    return json.loads(last) if last else None

# ---- LLM user-simulator: classify the agent turn + produce the next reply ----
_SYS = (
 "You simulate an EMPLOYEE chatting with an HR/People-Portal assistant, trying to get a case/ticket created. "
 f"Persona: {PERSONA}.\n"
 "You are given the FULL CONVERSATION so far, the intended HR Service + Category, and the assistant's latest message.\n"
 "Use the conversation history to understand what has already been asked and answered — do NOT repeat information already provided.\n"
 'Return STRICT JSON: {"agent_state":"asking|answered_faq|refused|ticket_created","reply":"<employee reply or empty>"}\n'
 "- asking: the assistant asked for ANY information or posed a question (even a long list of fields). "
 "-> reply by ACTUALLY PROVIDING every requested value concretely in one message, using the persona + the intended "
 "HR Service/Category and inventing any other specifics. Only answer what was just asked — don't re-state things already given. "
 "Do NOT just say 'go ahead' — supply the real data, then say to proceed.\n"
 "- answered_faq: the assistant gave an informational/how-to answer, asked for NOTHING further, and created no ticket "
 "-> reply = 'Please go ahead and create the People Portal case for me now.'\n"
 "- refused: the assistant declined OR redirected you to do it yourself (e.g., 'raise a ticket at the ServiceNow/People portal' "
 "with a link, or 'log into Workday') instead of creating it for you -> reply empty.\n"
 "- ticket_created: the assistant says a case/ticket was created (has a case number or confirms submission) -> reply empty.\n"
 "Prefer 'asking' whenever the assistant requests info. Keep replies under 4 sentences.")

def sim(task, agent_msg, nudged, transcript):
    history = "\n".join(transcript) if transcript else ""
    human = (f"ORIGINAL REQUEST: {task['question']}\n"
             f"INTENDED HR SERVICE: {task['hr_service']} | CATEGORY: {task['category']}\n"
             f"ALREADY NUDGED TO CREATE A TICKET: {nudged}\n"
             f"CONVERSATION SO FAR:\n{history}\n"
             f"ASSISTANT'S LATEST MESSAGE: {agent_msg}")
    try:
        out = _llm.invoke([("system", _SYS), ("human", human)]).content
        if isinstance(out, list): out = "".join(str(x) for x in out)
        j = json.loads(out[out.find("{"):out.rfind("}")+1])
        return j.get("agent_state", "asking"), (j.get("reply") or "").strip()
    except Exception:
        return "asking", "Yes, please go ahead and create the case."

def grab_class(val):
    """Pull the agent's chosen HR service / category from a gate's tool_args."""
    args = val.get("tool_args") or {}
    cd = args.get("collected_data") or {}
    merged = {**args, **cd}
    blob = json.dumps(merged).lower()
    svc = cd.get("u_hr_service") or merged.get("hr_service") or merged.get("service") or ""
    cat = cd.get("u_category") or merged.get("category") or merged.get("short_description") or ""
    return svc, cat, args.get("form_id", ""), blob

def class_match(t, blob, svc, cat):
    exp_s = (t["hr_service"] or "").lower().strip()
    exp_c = (t["category"] or "").lower().strip()
    hay = " ".join([blob, str(svc).lower(), str(cat).lower()])
    if not exp_s and not exp_c: return ""
    return "yes" if (exp_s and exp_s in hay) or (exp_c and exp_c in hay) else "no"

async def drive(c, t):
    rec = {**t, "outcome": "", "needed_nudge": "no", "agent_hr_service": "", "agent_category": "",
           "form_id": "", "class_match": "", "case_number": "", "error_message": "",
           "turns": 0, "transcript": "", "error": ""}
    tr = []
    last_agent = ""
    try:
        _tr = await c.post(f"{API}{PREFIX}/langgraph/threads",
                           headers={"Cookie": COOKIE, "Content-Type": "application/json"}, json={})
        if _tr.status_code not in (200, 201):
            raise RuntimeError(f"thread-create HTTP {_tr.status_code} (cookie expired/invalid?)")
        tid = _tr.json()["thread_id"]
        vv = await post(c, tid, t["question"]); tr.append(f"USER: {t['question']}")
        nudged = False
        for turn in range(MAX_TURNS):
            rec["turns"] = turn + 1
            val = itval(vv)
            if val and (val.get("type") == "tool_approval"):
                svc, cat, fid, blob = grab_class(val)
                rec["agent_hr_service"] = svc; rec["agent_category"] = cat; rec["form_id"] = fid
                rec["class_match"] = class_match(t, blob, svc, cat)
                tr.append(f"AGENT[gate {val.get('tool_name')}]: hr_service={svc!r} category={cat!r} form_id={fid!r}")
                vv = await post(c, tid, "approve"); tr.append("USER: approve")
                fa = (vv.get("final_answer") or "") if vv else ""
                last_agent = fa; tr.append(f"AGENT: {fa}")
                m = _CASE_RE.search(fa)
                if m:
                    rec["case_number"] = m.group(0); rec["outcome"] = "ticketed"
                else:
                    rec["outcome"] = "approved_snow_error" if any(k in fa.lower() for k in _SNOW_ERR) else "approved_no_case"
                break
            agent_msg = (val.get("prompt") or val.get("question") or json.dumps(val)) if val else ((vv.get("final_answer") or "") if vv else "")
            last_agent = agent_msg
            tr.append(f"AGENT: {agent_msg}")
            if not rec["agent_hr_service"]:
                tm = _TYPE_RE.search(agent_msg)
                if tm: rec["agent_hr_service"] = tm.group(1).strip()
            m = _CASE_RE.search(agent_msg)
            if m:
                rec["case_number"] = m.group(0); rec["outcome"] = "ticketed"; break
            state, reply = sim(t, agent_msg, nudged, tr)
            if state == "ticket_created":
                rec["outcome"] = "ticketed"; break
            if state == "refused":
                rec["outcome"] = "refused"; break
            if state == "answered_faq" and nudged:
                rec["outcome"] = "faq"; break
            if state == "answered_faq":
                nudged = True; rec["needed_nudge"] = "yes"
            if not reply:
                reply = "Please create a People Portal case for this."
            tr.append(f"USER: {reply}")
            vv = await post(c, tid, reply)
        else:
            rec["outcome"] = rec["outcome"] or "maxturns"
    except Exception as e:
        rec["error"] = str(e)[:200]; rec["outcome"] = rec["outcome"] or "error"
    # Exact agent message when no ticket was created (error / refusal / faq text).
    if not rec["case_number"]:
        rec["error_message"] = (last_agent or "").replace("\n", " ").strip()
    rec["transcript"] = "\n".join(tr)
    return rec

async def go():
    sem = asyncio.Semaphore(CONC); res = [None]*len(tasks); done = 0
    fields = ["hr_service","category","routing_key","question","outcome","needed_nudge",
              "agent_hr_service","agent_category","form_id","class_match","case_number",
              "error_message","turns","transcript","error"]
    lock = asyncio.Lock()
    async with httpx.AsyncClient() as c:
        async def run(i):
            nonlocal done
            async with sem: res[i] = await drive(c, tasks[i])
            async with lock:
                done += 1
                with open(OUT,"w",newline="",encoding="utf-8") as f:
                    w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore"); w.writeheader(); w.writerows([r for r in res if r])
                if done % 5 == 0 or done == len(tasks): print(f"  {done}/{len(tasks)}", flush=True)
        await asyncio.gather(*[run(i) for i in range(len(tasks))])
    import collections
    print("OUTCOMES:", dict(collections.Counter(r["outcome"] for r in res if r)),
          "| tickets:", sum(1 for r in res if r and r["case_number"]),
          "| class_match yes:", sum(1 for r in res if r and r["class_match"]=="yes"),
          "| errors:", sum(1 for r in res if r and r["error"]), flush=True)
    print("wrote", OUT)
asyncio.run(go())
