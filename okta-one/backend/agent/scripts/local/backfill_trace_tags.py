#!/usr/bin/env python3
"""
Backfill turn-level tags onto historical LangSmith root runs.

Traces recorded before the postprocess tagging change have no turn-level tags,
so they can't be found by `run_type:hybrid`, `is_fastpath:true`, etc. This
script recomputes those tags from the trace's own recorded graph state and
writes them onto the root run AND the postprocess span — the same two places
postprocess.py tags for live traces. LangSmith tag filters only match root runs,
so the root copy is the one that makes traces findable; the span copy is there so
anyone reading tags off the node sees the same thing.

How the write works, because it is not the obvious way: LangSmith accepts only
ONE patch per run, and the tracer already spends it on its own end-of-graph
update, so `PATCH /runs/{id}` on a finished run is dropped — usually silently
behind a 202, sometimes as 409 "payloads already received". The ingest
endpoint's `post` array is a separate one-shot budget that a finished run has
not spent, so the run is re-sent there as a create carrying the merged tags.
Verified non-destructive: inputs, outputs, end_time, token counts and child
spans all survive; only `trace_first_received_at` is bumped. That budget is
also one-shot, so **each run can be tagged exactly once** — a second attempt
returns 409 and nothing can undo a bad write. See write_tags().

Why it reads the postprocess span: the ROOT run's `inputs` is only the graph
input (the user message). Every tag needs graph STATE — `_skills_loaded`,
`reasoning_steps`, `is_fast_path`, `kendra_context`, `last_turn_tool_calls`,
`messages` — which is recorded as the `inputs` of the `postprocess` child span.
So each trace needs the child read and the root write.

Why the tags land on the root: LangSmith tag FILTERS only match root runs. A
tag on a child span is readable in the trace tree but will not surface the
trace in a search — same reason the live implementation targets the root.

Tags produced (mirrors PostprocessNode._tag_root_run):
    skill_count:<n>          is_fastpath:<true|false>
    is_multi_turn:<bool>     multi_turn_count:<n>
    run_type:<tool_call|knowledge_search|hybrid|na>
    skills:<a,b,...>         skill_categories:<x,y,...>

Tags are MERGED, never replaced: existing tags are read and unioned, because the
write overwrites the whole array and would otherwise wipe LangGraph's own
auto-tags. Runs already carrying a managed tag are skipped unless --overwrite is
passed — though note that --overwrite cannot actually rewrite a run this script
already tagged, since the one write per run is spent.

Usage (dry-run is the default — nothing is written without --apply):
    uv run backend/agent/scripts/local/backfill_trace_tags.py
    uv run backend/agent/scripts/local/backfill_trace_tags.py --since 30d
    uv run backend/agent/scripts/local/backfill_trace_tags.py --trace-id <uuid> --apply
    uv run backend/agent/scripts/local/backfill_trace_tags.py --since 7d --apply
    uv run backend/agent/scripts/local/backfill_trace_tags.py \
        --since 2026-08-20T11:00:00 --until 2026-08-20T11:30:00 --apply
    uv run backend/agent/scripts/local/backfill_trace_tags.py --project okta-one-dev --apply
    uv run backend/agent/scripts/local/backfill_trace_tags.py --overwrite --apply
    uv run backend/agent/scripts/local/backfill_trace_tags.py --show-diff

Config from backend/agent/.env (same vars as download_thread_traces.py):
  LANGSMITH_ENDPOINT      - LangSmith base URL
  LANGSMITH_API_KEY       - LangSmith API key
  LANGSMITH_WORKSPACE_ID  - workspace UUID for self-hosted (X-Tenant-Id header)
  BACKFILL_LANGSMITH_PROJECT - project to backfill (default: okta-one-dev)

Resumable: completed root run IDs are checkpointed to
.localdev/agent/backfill_trace_tags_<project>.done.json, so a rate-limit or
timeout mid-run does not restart from zero. Delete that file to start over.

NOTE ON DRIFT: the derivations below are a deliberate re-implementation of the
PostprocessNode._derive_* staticmethods, not an import of them. They cannot be
imported — the live versions run `isinstance(m, HumanMessage)` against real
LangChain objects, while a trace gives serialized dicts. If the live tag logic
changes, change it here too or backfilled traces will disagree with live ones.
"""

import argparse
import json
import os
import re
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlparse, urlunparse

# ── Load env from backend/agent/.env ──────────────────────────────────────────
_script_dir = Path(__file__).resolve().parent
_agent_env = (_script_dir / "../../.env").resolve()

try:
    from dotenv import load_dotenv
    if _agent_env.exists():
        load_dotenv(dotenv_path=_agent_env, override=False)
except ImportError:
    pass  # env vars must already be exported

try:
    import requests
except ImportError:
    sys.exit("ERROR: 'requests' not installed.  Run: uv pip install requests")

# ── Constants ─────────────────────────────────────────────────────────────────
POSTPROCESS_NODE = "postprocess"  # graph_builder.py: graph.add_node("postprocess", ...)
_KNOWLEDGE_TOOL_MARKERS = ("kendra", "search_knowledge_base")  # keep in sync with postprocess.py

# Tag prefixes this script owns. Used to detect "already tagged" and, under
# --overwrite, to strip stale copies before re-adding. Anything not in this
# list is left strictly alone.
MANAGED_PREFIXES = (
    "skill_count:", "is_fastpath:", "is_multi_turn:", "multi_turn_count:",
    "run_type:", "skills:", "skill_categories:",
)

PAGE_SIZE = 100
_REL_TIME_RE = re.compile(r"^(\d+)([dh])$")

# Writes go through the async ingest queue; observed lag is a few seconds. Wait
# this long before reading runs back to check the tags actually landed.
VERIFY_DELAY_SECONDS = 25


# ── Serialized-message helpers ────────────────────────────────────────────────
# A trace stores messages as JSON, in one of two shapes depending on how the
# state was serialized:
#   plain:       {"type": "human", "content": "...", "id": "<uuid>"}
#   constructor: {"lc": 1, "type": "constructor",
#                 "id": ["langchain","schema","messages","HumanMessage"], ...}
# The constructor form puts the CLASS PATH in "id" (a list) where the plain
# form puts the message UUID (a string) — hence the isinstance check below.

_KIND_ALIASES = {
    "human": "human", "user": "human", "humanmessage": "human",
    "ai": "ai", "assistant": "ai", "aimessage": "ai",
    "tool": "tool", "toolmessage": "tool",
    "system": "system", "systemmessage": "system",
}


def _msg_kind(msg) -> str:
    """Classify a serialized message as human / ai / tool / system / ""."""
    if not isinstance(msg, dict):
        return ""
    raw = msg.get("type") or msg.get("role") or ""
    if isinstance(raw, str):
        hit = _KIND_ALIASES.get(raw.lower())
        if hit:
            return hit
    # Constructor form — the class name is the last element of the id path.
    lc_id = msg.get("id")
    if isinstance(lc_id, list) and lc_id:
        return _KIND_ALIASES.get(str(lc_id[-1]).lower(), "")
    return ""


def _msg_field(msg, field: str):
    """Read a message field from either shape (constructor nests under kwargs)."""
    if not isinstance(msg, dict):
        return None
    if field in msg:
        return msg[field]
    kwargs = msg.get("kwargs")
    if isinstance(kwargs, dict):
        return kwargs.get(field)
    return None


def _messages(state: dict) -> list:
    msgs = state.get("messages")
    return msgs if isinstance(msgs, list) else []


def _unwrap_state(inputs) -> dict:
    """Pull the AgentState dict out of a node run's recorded inputs.

    Normally a LangGraph node run records the state dict directly. Occasionally
    it is nested one level (e.g. {"input": {...}}), so descend once if the top
    level carries none of the keys we need.
    """
    if not isinstance(inputs, dict):
        return {}
    markers = ("messages", "reasoning_steps", "is_fast_path", "router_result",
               "active_skill", "final_answer")
    if any(k in inputs for k in markers):
        return inputs
    for value in inputs.values():
        if isinstance(value, dict) and any(k in value for k in markers):
            return value
    return inputs


# ── Tag derivation (mirrors PostprocessNode — see NOTE ON DRIFT above) ────────

def _is_knowledge_tool(tool_name: str) -> bool:
    lowered = (tool_name or "").lower()
    return any(marker in lowered for marker in _KNOWLEDGE_TOOL_MARKERS)


def derive_run_type(state: dict) -> str:
    """Classify what the turn actually DID, not what the skill was typed as."""
    did_knowledge = bool(state.get("kendra_context"))
    did_tool = False
    for entry in (state.get("last_turn_tool_calls") or []):
        if not isinstance(entry, dict):
            continue
        if _is_knowledge_tool(entry.get("name", "")):
            did_knowledge = True
        else:
            did_tool = True

    if did_tool and did_knowledge:
        return "hybrid"
    if did_tool:
        return "tool_call"
    if did_knowledge:
        return "knowledge_search"
    return "na"


def derive_is_multi_turn(state: dict) -> bool:
    """True when this turn had prior conversation history (turn 2+)."""
    human_msgs = [m for m in _messages(state) if _msg_kind(m) == "human"]
    prev_skill = state.get("previous_skill")
    prev_skill_id = prev_skill.get("skill_id") if isinstance(prev_skill, dict) else None
    return bool(
        prev_skill_id
        or state.get("previous_skills")
        or len(human_msgs) >= 2
        or state.get("summary")
    )


def derive_turn_count(state: dict, is_multi_turn: bool) -> int:
    """User turns so far, current one included.

    Undercounts past SUMMARIZE_THRESHOLD_TOKENS exactly as the live version
    does — SummarizeNode had already replaced `messages` with the compressed
    list before postprocess ran, so the trace only ever recorded the compressed
    list. The floor keeps this from contradicting is_multi_turn; it does not
    recover the true count.
    """
    count = max(sum(1 for m in _messages(state) if _msg_kind(m) == "human"), 1)
    if is_multi_turn and count < 2:
        count = 2
    return count


def derive_skills(state: dict) -> tuple[list[dict], list[dict]]:
    """Rebuild (skills_loaded, skills_with_domain) — only what actually RAN."""
    reasoning_steps = state.get("reasoning_steps") or []
    if reasoning_steps:
        router_result = state.get("router_result")
        admitted = (router_result or {}).get("admitted_skills") or [] \
            if isinstance(router_result, dict) else []
        skill_domain_map = {
            s["skill_name"]: (s.get("category_name") or "unknown")
            for s in admitted
            if isinstance(s, dict) and s.get("skill_name")
        }
        skills_loaded: list[dict] = []
        skills_with_domain: list[dict] = []
        seen: set[str] = set()
        for step in reasoning_steps:
            if not isinstance(step, dict):
                continue
            name = step.get("skill", "unknown")
            skills_loaded.append({"skill_name": name, "status": step.get("status", "unknown")})
            if name and name not in seen:
                seen.add(name)
                skills_with_domain.append({
                    "skill_name": name,
                    "domain": skill_domain_map.get(name, "unknown"),
                })
        return skills_loaded, skills_with_domain

    active = state.get("active_skill") or {}
    if not isinstance(active, dict) or not active:
        return [], []
    skills_loaded = [{"skill_name": active.get("skill_name", "unknown")}]
    if active.get("skill_name"):
        return skills_loaded, [{
            "skill_name": active["skill_name"],
            "domain": (active.get("category_name") or "unknown"),
        }]
    return skills_loaded, []


def _sanitize(name: str) -> str:
    return "".join(ch if ch.isalnum() or ch in "-_" else "_" for ch in name)


def _joined(values: list[str]) -> str:
    """Comma-join after sanitizing. Safe because _sanitize maps ',' to '_'."""
    deduped = list(dict.fromkeys(_sanitize(v) for v in values if v))
    return ",".join(deduped)


def build_tags(state: dict) -> list[str]:
    """Compute the full managed tag list for one turn's recorded state."""
    skills_loaded, skills_with_domain = derive_skills(state)
    is_multi_turn = derive_is_multi_turn(state)

    tags = [
        f"skill_count:{len(skills_loaded)}",
        f"is_fastpath:{'true' if bool(state.get('is_fast_path', False)) else 'false'}",
        f"is_multi_turn:{'true' if is_multi_turn else 'false'}",
        f"multi_turn_count:{derive_turn_count(state, is_multi_turn)}",
        f"run_type:{derive_run_type(state)}",
    ]
    # skills / skill_categories are single comma-joined tags, and are omitted
    # entirely when nothing ran — skill_count:0 already carries that signal.
    names = _joined([str(s.get("skill_name", "")).strip() for s in skills_loaded])
    if names:
        tags.append(f"skills:{names}")
    categories = _joined([str(s.get("domain", "")).strip() for s in skills_with_domain])
    if categories:
        tags.append(f"skill_categories:{categories}")
    return tags


# ── CLI ───────────────────────────────────────────────────────────────────────
def _parse_timestamp(raw: str, flag: str) -> str:
    """'7d' / '24h' / ISO-8601 → ISO-8601 UTC string.

    Relative forms are always measured BACK from now, for both bounds — so
    ``--since 7d --until 1d`` is "the window from seven days ago to one day ago",
    not "seven days after some anchor".

    A naive ISO timestamp (no offset) is read as UTC, matching the timestamps
    LangSmith stores. Pass an explicit offset if you mean local time.

    The result is always converted to UTC before being formatted: LangSmith's
    filter DSL silently matches nothing when handed a non-UTC offset such as
    ``+05:30``, so an IST bound has to reach the query already shifted.
    """
    match = _REL_TIME_RE.match(raw.strip())
    if match:
        amount, unit = int(match.group(1)), match.group(2)
        delta = timedelta(days=amount) if unit == "d" else timedelta(hours=amount)
        return (datetime.now(timezone.utc) - delta).replace(microsecond=0).isoformat()
    try:
        parsed = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError:
        raise SystemExit(f"ERROR: {flag} '{raw}' is not '<N>d', '<N>h', or an ISO-8601 timestamp")
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc).replace(microsecond=0).isoformat()


parser = argparse.ArgumentParser(
    description="Backfill turn-level tags onto historical LangSmith root runs.",
)
parser.add_argument("--project", default=os.environ.get("BACKFILL_LANGSMITH_PROJECT", "okta-one-dev"),
                    help="LangSmith project to backfill (default: okta-one-dev)")
parser.add_argument("--since", default="7d",
                    help="Window start, INCLUSIVE: '7d', '24h', or ISO-8601 (default: 7d). "
                         "Relative values count back from now.")
parser.add_argument("--until", default="",
                    help="Window end, EXCLUSIVE: '1d', '6h', or ISO-8601 (default: now). "
                         "Half-open so consecutive windows never reprocess the boundary run — "
                         "'--since 14d --until 7d' then '--since 7d' covers 14 days with no overlap.")
parser.add_argument("--trace-id", default="",
                    help="Backfill a single trace instead of a window — use this for the first verification run. "
                         "Overrides --since/--until.")
parser.add_argument("--limit", type=int, default=0,
                    help="Stop after N root runs (0 = no limit)")
parser.add_argument("--apply", action="store_true",
                    help="Actually write the tags. Without this the script only reports what it "
                         "would do. Each run can be written only once, so dry-run first.")
parser.add_argument("--overwrite", action="store_true",
                    help="Recompute and replace managed tags on runs that already have them. "
                         "Only useful for runs tagged by some other means: a run this script "
                         "already wrote has spent its one write and will fail with 409.")
parser.add_argument("--show-diff", action="store_true",
                    help="Print the tags computed for every run, not just the ones being changed")
parser.add_argument("--sleep", type=float, default=0.05,
                    help="Seconds to pause between writes, to stay under rate limits (default: 0.05)")
parser.add_argument("--no-checkpoint", action="store_true",
                    help="Ignore and do not write the resume checkpoint")
args = parser.parse_args()

SINCE = _parse_timestamp(args.since, "--since")
UNTIL = _parse_timestamp(args.until, "--until") if args.until else ""

# Catch an inverted window here rather than letting it query an empty range and
# report "0 runs found", which reads identically to "already backfilled".
# Compared as datetimes, not strings: an explicit non-UTC offset ("...+05:30")
# sorts wrong lexicographically against a "+00:00" bound.
if UNTIL and datetime.fromisoformat(UNTIL) <= datetime.fromisoformat(SINCE):
    sys.exit(
        f"ERROR: empty window — --since ({SINCE}) is not before --until ({UNTIL}).\n"
        "       Both relative forms count BACK from now, so the larger value is the "
        "start: use '--since 14d --until 7d', not '--since 7d --until 14d'."
    )

LANGSMITH_ENDPOINT = os.environ.get("LANGSMITH_ENDPOINT", "").rstrip("/")
LANGSMITH_API_KEY = os.environ.get("LANGSMITH_API_KEY", "")
LANGSMITH_WORKSPACE_ID = os.environ.get("LANGSMITH_WORKSPACE_ID", "")

if not LANGSMITH_ENDPOINT:
    sys.exit("ERROR: LANGSMITH_ENDPOINT is not set (check backend/agent/.env)")
if not LANGSMITH_API_KEY:
    sys.exit("ERROR: LANGSMITH_API_KEY is not set (check backend/agent/.env)")

_parsed_endpoint = urlparse(LANGSMITH_ENDPOINT)
_base = urlunparse(_parsed_endpoint._replace(path="", query="", fragment="")).rstrip("/")
API_V1 = f"{_base}/api/v1"

HEADERS: dict[str, str] = {
    "X-Api-Key": LANGSMITH_API_KEY,
    "Content-Type": "application/json",
}
if LANGSMITH_WORKSPACE_ID:
    HEADERS["X-Tenant-Id"] = LANGSMITH_WORKSPACE_ID

# ── Checkpoint (.localdev/agent/ at repo root — gitignored) ───────────────────
_repo_root = (_script_dir / "../../../../").resolve()
_output_dir = _repo_root / ".localdev" / "agent"
_output_dir.mkdir(parents=True, exist_ok=True)
CHECKPOINT = _output_dir / f"backfill_trace_tags_{_sanitize(args.project)}.done.json"


def load_checkpoint() -> set[str]:
    if args.no_checkpoint or not CHECKPOINT.exists():
        return set()
    try:
        return set(json.loads(CHECKPOINT.read_text(encoding="utf-8")))
    except Exception as exc:
        print(f"  ! Ignoring unreadable checkpoint {CHECKPOINT.name}: {exc}")
        return set()


def save_checkpoint(done: set[str]) -> None:
    if args.no_checkpoint:
        return
    CHECKPOINT.write_text(json.dumps(sorted(done)), encoding="utf-8")


# ── API helpers ───────────────────────────────────────────────────────────────
def get_project_id(name: str) -> str:
    """Resolve project name → session UUID."""
    resp = requests.get(f"{API_V1}/sessions", headers=HEADERS,
                        params={"name": name}, timeout=30)
    resp.raise_for_status()
    sessions = resp.json()
    match = next((s for s in sessions if s["name"] == name), None)
    if not match:
        raise ValueError(f"Project '{name}' not found. Available: {[s['name'] for s in sessions]}")
    return match["id"]


def query_runs(session_id: str, filter_expr: str, *, is_root: bool = False,
               label: str = "runs", cap: int = 0) -> list[dict]:
    """Paginate POST /runs/query until exhausted (or `cap` runs collected)."""
    collected: list[dict] = []
    cursor = None
    while True:
        body: dict = {"session": [session_id], "filter": filter_expr, "limit": PAGE_SIZE}
        if is_root:
            body["is_root"] = True
        if cursor:
            body["cursor"] = cursor
        try:
            resp = requests.post(f"{API_V1}/runs/query", headers=HEADERS, json=body, timeout=60)
            resp.raise_for_status()
            data = resp.json()
        except Exception as exc:
            sys.exit(f"ERROR querying {label}: {exc}")

        batch = data.get("runs", []) if isinstance(data, dict) else data
        collected.extend(batch)
        print(f"  ... {len(collected)} {label} fetched", flush=True)

        if cap and len(collected) >= cap:
            return collected[:cap]
        cursor = (data.get("cursors") or {}).get("next") if isinstance(data, dict) else None
        if not cursor or len(batch) < PAGE_SIZE:
            return collected


# Fields echoed back when re-sending a run. Everything else on the record is
# server-derived (total_tokens, latency, the s3 pointers) and survives untouched.
ECHO_FIELDS = ("id", "trace_id", "dotted_order", "parent_run_id", "session_id",
               "name", "start_time", "end_time", "run_type", "inputs", "outputs",
               "error", "extra", "events", "serialized")


def write_tags(run_id: str, computed: list[str]) -> list[str]:
    """Attach tags to a finished run by re-sending it as a *create*.

    ``PATCH /runs/{id}`` cannot be used: LangSmith accepts exactly one patch per
    run and the tracer spends it on its own end-of-graph update, so a later patch
    is dropped (silently, with a 202, or loudly with 409 "payloads already
    received"). The ingest endpoint's ``post`` array is a separate budget that a
    finished run has not spent, and re-sending the row with an extra tag is
    accepted. That budget is also one-shot, so each run can be written once.

    A 202 only means "queued" — it is not proof of a write. The caller verifies.

    Works on child spans as well as root runs: parent_run_id and dotted_order are
    echoed back, so the run keeps its place in the trace tree.

    Merges against the tags on the freshly-read record rather than trusting a
    value the caller read earlier, and returns the tag list actually sent.
    """
    run = requests.get(f"{API_V1}/runs/{run_id}", headers=HEADERS, timeout=60)
    run.raise_for_status()
    record = run.json()

    merged = merge_tags(record.get("tags") or [], computed)
    row = {k: record[k] for k in ECHO_FIELDS if record.get(k) is not None}
    row["tags"] = merged
    resp = requests.post(f"{API_V1}/runs/batch", headers=HEADERS,
                         json={"post": [row]}, timeout=60)
    resp.raise_for_status()
    return merged


def verify_tags(run_ids: list[str]) -> tuple[int, list[str]]:
    """Re-read the runs and report which ones actually carry managed tags."""
    missing: list[str] = []
    for run_id in run_ids:
        try:
            resp = requests.get(f"{API_V1}/runs/{run_id}", headers=HEADERS, timeout=60)
            resp.raise_for_status()
            tags = resp.json().get("tags") or []
        except Exception:
            missing.append(run_id)
            continue
        if not any(t.startswith(MANAGED_PREFIXES) for t in tags):
            missing.append(run_id)
    return len(run_ids) - len(missing), missing


# ── Main ──────────────────────────────────────────────────────────────────────
def merge_tags(existing: list[str], computed: list[str]) -> list[str]:
    """Union computed into existing, preserving order and unmanaged tags.

    The write replaces the whole tags array, so the full merged list must be sent
    — anything dropped here (LangGraph's own auto-tags included) is lost.
    """
    if args.overwrite:
        kept = [t for t in existing if not t.startswith(MANAGED_PREFIXES)]
    else:
        kept = list(existing)
    seen = set(kept)
    merged = list(kept)
    for tag in computed:
        if tag not in seen:
            merged.append(tag)
            seen.add(tag)
    return merged


def main() -> None:
    mode = "APPLY (writes tags)" if args.apply else "DRY-RUN (no writes)"
    print("=" * 68)
    print("  LangSmith Turn-Tag Backfill")
    print("=" * 68)
    print(f"  Project    : {args.project}")
    print(f"  Endpoint   : {LANGSMITH_ENDPOINT}")
    print(f"  Mode       : {mode}")
    if args.trace_id:
        print(f"  Trace      : {args.trace_id} (single trace)")
    elif UNTIL:
        print(f"  Window     : {SINCE}  ->  {UNTIL}  (start inclusive, end exclusive)")
    else:
        print(f"  Since      : {SINCE}  (no end bound — up to now)")
    if args.overwrite:
        print("  Overwrite  : managed tags will be recomputed and replaced")
    print()

    print("Resolving project ID...", end=" ", flush=True)
    try:
        session_id = get_project_id(args.project)
    except Exception as exc:
        sys.exit(f"\nERROR: {exc}")
    print(f"OK ({session_id})")

    # Clause LIST, not a pre-joined string: the node sweep below wraps the scope
    # in and(eq(name, ...), ...) and the window is itself two clauses, so joining
    # early would nest and(...) inside and(...). Splatting keeps it flat.
    if args.trace_id:
        scope_clauses = [f'eq(trace_id, "{args.trace_id}")']
    else:
        scope_clauses = [f'gte(start_time, "{SINCE}")']
        if UNTIL:
            # lt, not lte — the window is half-open so chunked runs don't
            # reprocess the run sitting exactly on the boundary.
            scope_clauses.append(f'lt(start_time, "{UNTIL}")')

    def _and(*clauses: str) -> str:
        flat = [c for c in clauses if c]
        return flat[0] if len(flat) == 1 else f'and({", ".join(flat)})'

    scope = _and(*scope_clauses)

    # Two sweeps, not one query per trace: pull every postprocess span in scope
    # and index it by trace_id, then walk the root runs against that index.
    print(f"\nFetching {POSTPROCESS_NODE} spans...")
    node_runs = query_runs(
        session_id,
        _and(f'eq(name, "{POSTPROCESS_NODE}")', *scope_clauses),
        label=f"{POSTPROCESS_NODE} spans",
    )
    state_by_trace: dict[str, dict] = {}
    # The span's own id, so it can be tagged too — postprocess.py tags both the
    # root run and this span, and a backfill that skipped it would leave the two
    # inconsistent for anyone reading tags off the node.
    node_id_by_trace: dict[str, str] = {}
    node_tags_by_trace: dict[str, list[str]] = {}
    for run in node_runs:
        trace_id = run.get("trace_id")
        if trace_id and trace_id not in state_by_trace:
            state_by_trace[trace_id] = _unwrap_state(run.get("inputs"))
            if run.get("id"):
                node_id_by_trace[trace_id] = run["id"]
                node_tags_by_trace[trace_id] = list(run.get("tags") or [])
    print(f"  Indexed state for {len(state_by_trace)} traces")

    print("\nFetching root runs...")
    root_runs = query_runs(session_id, scope, is_root=True, label="root runs",
                           cap=args.limit)
    # The API's is_root is belt; run["id"] == run["trace_id"] is braces. Tags on
    # a child span are invisible to LangSmith tag filters, so a non-root write
    # would be silently useless.
    root_runs = [r for r in root_runs if r.get("id") and r.get("id") == r.get("trace_id")]
    print(f"  {len(root_runs)} root runs in scope")

    done = load_checkpoint()
    if done:
        print(f"  Resuming — {len(done)} runs already completed (from {CHECKPOINT.name})")

    tagged = skipped_done = skipped_tagged = skipped_nostate = failed = 0
    node_failed = 0
    written: list[str] = []
    written_nodes: list[str] = []

    for run in root_runs:
        run_id = run["id"]
        if run_id in done:
            skipped_done += 1
            continue

        state = state_by_trace.get(run_id)
        if not state:
            skipped_nostate += 1
            print(f"  - {run_id}  no {POSTPROCESS_NODE} span / no state recorded — skipped")
            continue

        computed = build_tags(state)
        node_id = node_id_by_trace.get(run_id)
        node_existing = node_tags_by_trace.get(run_id) or []

        # Root and span are separate runs with separate one-shot write budgets, so
        # decide them separately. An earlier pass may well have written the root
        # and not the span (the span mirroring was added later); skipping the span
        # because the root is done would leave that permanently half-tagged.
        def _needs(existing: list[str]) -> bool:
            if not args.overwrite and any(t.startswith(MANAGED_PREFIXES) for t in existing):
                return False
            return merge_tags(existing, computed) != existing

        existing = run.get("tags") or []
        root_needs = _needs(existing)
        node_needs = bool(node_id) and _needs(node_existing)

        if not root_needs and not node_needs:
            skipped_tagged += 1
            if args.show_diff:
                print(f"  = {run_id}  root and span already tagged — skipped")
            continue

        added = [t for t in merge_tags(existing, computed) if t not in existing]
        where = "root+span" if root_needs and node_needs else ("root" if root_needs else "span")
        print(f"  {'+' if args.apply else '?'} {run_id}  [{where}]  "
              f"{' '.join(added) or ' '.join(computed)}")

        if args.apply:
            root_ok = not root_needs
            if root_needs:
                try:
                    write_tags(run_id, computed)
                    written.append(run_id)
                    root_ok = True
                except Exception as exc:
                    failed += 1
                    print(f"    ! root write failed: {exc}")

            # Mirror onto the postprocess span, as postprocess.py does for live
            # traces. Not fatal if it fails: tag filters only match the root run,
            # so the root copy is the one that makes the trace findable.
            node_ok = not node_needs
            if node_needs:
                try:
                    write_tags(node_id, computed)
                    written_nodes.append(node_id)
                    node_ok = True
                except Exception as exc:
                    node_failed += 1
                    print(f"    ! postprocess span write failed: {exc}")

            # Checkpoint only once BOTH copies are done, so an interrupted or
            # half-successful pass is retried rather than skipped next time.
            if root_ok and node_ok:
                done.add(run_id)
                save_checkpoint(done)

            if args.sleep:
                time.sleep(args.sleep)
        tagged += 1

    # The ingest queue accepts writes asynchronously, so a 202 above proves only
    # that the payload was queued. Read the runs back before claiming success.
    landed = missing = node_landed = None
    if written or written_nodes:
        print(f"\n  Verifying {len(written)} root + {len(written_nodes)} span write(s)...")
        time.sleep(VERIFY_DELAY_SECONDS)
        if written:
            landed, missing = verify_tags(written)
        if written_nodes:
            node_landed, _ = verify_tags(written_nodes)

    print("\n" + "-" * 68)
    print(f"  {'Tagged' if args.apply else 'Would tag'} : {tagged}")
    print(f"  Skipped (already tagged) : {skipped_tagged}")
    print(f"  Skipped (no state)       : {skipped_nostate}")
    if done and not args.no_checkpoint:
        print(f"  Skipped (checkpointed)   : {skipped_done}")
    if failed:
        print(f"  FAILED                   : {failed}")
    if node_failed:
        print(f"  FAILED (postprocess span): {node_failed}")
    if landed is not None:
        print(f"  Verified on root run     : {landed} / {len(written)}")
    if node_landed is not None:
        print(f"  Verified on pp span      : {node_landed} / {len(written_nodes)}")
        if missing:
            print("  NOT PERSISTED (a run accepts only one such write, so these\n"
                  "  cannot be retried — investigate before re-running):")
            for run_id in missing[:10]:
                print(f"    x {run_id}")
            if len(missing) > 10:
                print(f"    ... and {len(missing) - 10} more")
    if not args.apply and tagged:
        print("\n  Dry-run — nothing was written. Re-run with --apply to commit.")
    print("-" * 68)


if __name__ == "__main__":
    main()
