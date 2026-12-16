"""
Interactive multi-turn CLI chat session with the LangGraph skills agent.

Connects to the LangGraph dev server (default: http://localhost:2024) and holds
a persistent thread across turns. Supports two modes:

  Non-streaming (default)  — waits for the full response, then prints it.
  Streaming (--stream)     — emits interim status events in real time as the agent
                             thinks, then prints the final answer once complete.

Usage (from backend/agent/ with venv active):
    python3 -m evals.chat
    python3 -m evals.chat --stream
    python3 -m evals.chat --login              # force fresh Okta login
    python3 -m evals.chat --auth-token <tok>   # use explicit bearer token
    python3 -m evals.chat --user-id alice      # set user ID in runtime context
    python3 -m evals.chat --assistant-id okta-one-orchestrator

Via Makefile (from backend/agent/):
    make chat          # non-streaming
    make chat-stream   # streaming with interim status events

Session commands (type at the You> prompt):
    quit / exit   — end the session
    clear         — start a fresh thread (new conversation)
    help          — show available commands

Authentication (same as smoke.py / run_flows.py):
    1. --auth-token flag (explicit token, bypasses Okta)
    2. Cached token from backend/agent/.okta_token_cache.json
    3. Interactive OIDC PKCE browser login (OKTA_CLIENT_ID, OKTA_CLIENT_SECRET, ISSUER)
    Use --login to force a fresh browser login.
"""

import argparse
import asyncio
import os
import sys
import uuid
from pathlib import Path

# ── Resolve agent/ directory and load .env ────────────────────────────────────
# chat.py lives at backend/agent/evals/chat.py → parents[1] = backend/agent/
_agent_dir = Path(__file__).resolve().parents[1]
_env_path = _agent_dir / ".env"

if _env_path.exists():
    from dotenv import load_dotenv
    load_dotenv(dotenv_path=_env_path, override=False)

# Make the agent package importable when run as a script via uv run
if str(_agent_dir) not in sys.path:
    sys.path.insert(0, str(_agent_dir))

# ── Auth (self-contained — no .localdev/ dependency) ─────────────────────────
from evals.auth import ensure_auth_token  # noqa: E402


def _collect_user_meta() -> dict:
    """Build user_meta dict from USER_META_* environment variables.

    Example .env entries:
        USER_META_EMAIL=user@okta.com
        USER_META_COUNTRY=US
        USER_META_DEPARTMENT=Engineering

    Returns e.g. {"email": "user@okta.com", "country": "US", "department": "Engineering"}
    """
    prefix = "USER_META_"
    meta: dict[str, str] = {}
    for key, value in os.environ.items():
        if key.startswith(prefix) and value:
            field = key[len(prefix):].lower()
            meta[field] = value
    return meta

# ─────────────────────────────────────────────────────────────────────────────
# CLI arguments
# ─────────────────────────────────────────────────────────────────────────────
parser = argparse.ArgumentParser(
    description="Interactive multi-turn chat with the skills agent",
    formatter_class=argparse.RawDescriptionHelpFormatter,
    epilog="""
Session commands:
  quit / exit   end the session
  clear         start a new thread (fresh conversation)
  help          show this help

Examples:
  python3 -m evals.chat
  python3 -m evals.chat --stream
  python3 -m evals.chat --login --stream
    """,
)
parser.add_argument(
    "--login",
    action="store_true",
    help="Force a fresh Okta browser login (ignores any cached token)",
)
parser.add_argument(
    "--auth-token",
    default=None,
    help="Explicit bearer token — skips Okta login entirely",
)
parser.add_argument(
    "--user-id",
    default=os.getenv("TEST_USER_ID", "test-user"),
    help="User ID passed in the LangGraph runtime context (default: test-user)",
)
parser.add_argument(
    "--ref-id",
    default=os.getenv("TEST_REF_ID", "test-ref"),
    help="Ref ID passed in the LangGraph runtime context (default: test-ref)",
)
parser.add_argument(
    "--pinned-skill-ids",
    default=os.getenv("TEST_PINNED_SKILL_IDS"),
    help="Comma-separated skill UUIDs to restrict routing (bypasses active filter)",
)
parser.add_argument(
    "--assistant-id",
    default=os.getenv("LANGGRAPH_GRAPH_NAME", "okta-one-orchestrator"),
    help="LangGraph assistant / graph name (default: okta-one-orchestrator)",
)
parser.add_argument(
    "--server-url",
    default=os.getenv("LANGGRAPH_DEV_URL", "http://localhost:2024"),
    help="LangGraph dev server URL (default: http://localhost:2024)",
)
parser.add_argument(
    "--stream",
    action="store_true",
    help="Stream responses; print interim status events as the agent thinks",
)
parser.add_argument(
    "--debug",
    action="store_true",
    help="Print all raw stream events (for diagnosing event structure)",
)
parser.add_argument(
    "--print-response",
    action="store_true",
    help="Print the full API payload for every send and every HITL interrupt/resume",
)
args = parser.parse_args()

# ─────────────────────────────────────────────────────────────────────────────
# Auth & SDK client
# ─────────────────────────────────────────────────────────────────────────────
auth_token = ensure_auth_token(args.auth_token, force_login=args.login)
auth_headers = {"Authorization": f"Bearer {auth_token}"} if auth_token else {}

from langgraph_sdk import get_client  # noqa: E402

client = get_client(url=args.server_url, headers=auth_headers)

# ─────────────────────────────────────────────────────────────────────────────
# Terminal formatting helpers
# ─────────────────────────────────────────────────────────────────────────────
# ANSI codes — degrade gracefully if the terminal doesn't support colour.
_SUPPORTS_COLOUR = sys.stdout.isatty()

def _ansi(code: str, text: str) -> str:
    return f"\033[{code}m{text}\033[0m" if _SUPPORTS_COLOUR else text

def _dim(text: str) -> str:
    return _ansi("2", text)

def _bold(text: str) -> str:
    return _ansi("1", text)

def _cyan(text: str) -> str:
    return _ansi("36", text)

def _green(text: str) -> str:
    return _ansi("32", text)

def _yellow(text: str) -> str:
    return _ansi("33", text)

def _red(text: str) -> str:
    return _ansi("31", text)


# Node-name → emoji prefix so status lines are easy to scan.
_NODE_ICONS: dict[str, str] = {
    "setup": "⚙",
    "summarize": "📝",
    "followup_check": "↩",
    "intent_check": "🔍",
    "reasoner_think": "🧠",
    "skill_execution": "⚡",
    "load_skill": "📦",
    "retrieval_executor": "📚",
    "model_node": "💬",
    "hitl_gate": "🚦",
    "execute_tool": "🔧",
    "collect_result": "✅",
    "fallback": "💡",
    "postprocess": "🔒",
}

def _node_icon(node: str) -> str:
    return _NODE_ICONS.get(node, "▸")


def _print_status(node: str, status: str, agent_name: str = "") -> None:
    """Print a single agent status event on one line, dimmed."""
    icon = _node_icon(node)
    label = f"{icon} {_dim(f'[{node}]')}"
    line = f"  {label} {_dim(status)}"
    if agent_name:
        line += _dim(f"  ({agent_name})")
    print(line)


def _print_sources(sources: list) -> None:
    """Print sources in a compact list."""
    if not sources:
        return
    print(_dim(f"\n  Sources ({len(sources)})"))
    print(_dim("  " + "─" * 38))
    for s in sources:
        title = s.get("title") or s.get("source") or str(s)
        print(_dim(f"  • {title}"))


def _print_skills(skills: list) -> None:
    """Print skills and domains used in the run."""
    if not skills:
        return
    print(_dim(f"\n  Skills ({len(skills)})"))
    print(_dim("  " + "─" * 38))
    for s in skills:
        name = s.get("skill_name") or "unknown"
        domain = s.get("domain") or "unknown"
        print(_dim(f"  • {name}  [{domain}]"))


def _print_separator(char: str = "─", width: int = 60) -> None:
    print(_dim(char * width))


def _print_api_payload(label: str, payload: object) -> None:
    """Print a labelled JSON payload when --print-response is active."""
    if not args.print_response:
        return
    import json as _json
    print(_dim("┄" * 60))
    print(_cyan(f"  [API] {label}"))
    try:
        text = _json.dumps(payload, indent=2, default=str)
    except Exception:
        text = str(payload)
    for line in text.splitlines():
        print(_dim(f"    {line}"))
    print(_dim("┄" * 60))


# ─────────────────────────────────────────────────────────────────────────────
# Core send helpers
# ─────────────────────────────────────────────────────────────────────────────

async def _last_ai_message_meta(thread_id: str) -> tuple[list, list]:
    """Read sources and skills from the last AIMessage's response_metadata."""
    try:
        state = await client.threads.get_state(thread_id)
        messages = (state.get("values") or {}).get("messages") or []
        for msg in reversed(messages):
            if isinstance(msg, dict) and msg.get("type") == "ai":
                meta = msg.get("response_metadata") or {}
                return meta.get("sources") or [], meta.get("skills") or []
    except Exception:
        pass
    return [], []


async def _send_streaming(
    thread_id: str,
    assistant_id: str,
    *,
    input_state: dict | None = None,
    command: dict | None = None,
    context: dict | None = None,
) -> tuple[str | None, list, list, None]:
    """
    Stream a run (or a HITL resume) and print thinking steps in real time.

    Pass `input_state` for a fresh turn, or `command={"resume": ...}` to resume
    a paused (interrupted) run — exactly one of the two.

    Returns (final_answer, sources, skills, None). The trailing None mirrors
    _send_blocking's raw-result slot; streaming has no single result dict, so
    interrupt detection falls back to thread state.
    Uses stream_mode=["custom", "updates"]:
      - "custom" chunks carry UI events emitted by push_ui_message() inside
        push_thinking_step().  Each event contains the full accumulated steps
        list; we track how many have already been printed and only show new ones.
      - "updates" chunks carry per-node state updates (for final_answer extraction).
    """
    final_answer: str | None = None
    sources: list = []
    # Track how many steps have been printed per UI message ID, PLUS a global
    # set of (node, text) fingerprints.  The per-msg-id counter handles the
    # normal case (incremental step pushes within one msg_id).  The global set
    # catches duplicates introduced when postprocess consolidates branch-
    # specific steps into the main "agent-thinking-steps" card — the
    # consolidation reorders by _seq, shifting previously-shown steps past
    # the per-msg-id watermark.
    _shown_steps: dict[str, int] = {}
    _shown_fingerprints: set[tuple[str, str]] = set()

    print()  # blank line before streaming output starts

    async for chunk in client.runs.stream(
        thread_id=thread_id,
        assistant_id=assistant_id,
        input=input_state,
        command=command,
        context=context,
        stream_mode=["custom", "updates"],
        stream_subgraphs=True,
    ):
        mode = chunk.event   # "custom" | "updates" | "error" | "metadata" | …
        data = chunk.data

        if args.debug:
            if isinstance(data, dict):
                _id = data.get("id", "<none>")
                _type = data.get("type", "<none>")
                _name = data.get("name", "<none>")
                _steps = len(data.get("props", {}).get("steps", []))
                print(_dim(f"  [DEBUG] event={mode} type={_type} name={_name} id={_id} steps={_steps}"))
            else:
                print(_dim(f"  [DEBUG] event={mode} data={str(data)[:120]}"))

        if (mode == "custom" or mode.startswith("custom|")) and isinstance(data, dict):
            # push_ui_message() emits custom events with type="ui".
            # push_thinking_step() sends the full accumulated steps list each
            # time — track shown count per message ID so parallel skill branches
            # (each with a distinct id) don't interfere with each other's offset.
            # With stream_subgraphs=True, subgraph node events arrive with a
            # namespaced event type like "custom|skill_execution" — use startswith.
            if data.get("type") == "ui" and data.get("name") == "thinking":
                msg_id = data.get("id", "agent-thinking-steps")
                steps = data.get("props", {}).get("steps", [])
                already_shown = _shown_steps.get(msg_id, 0)
                for step in steps[already_shown:]:
                    fp = (step.get("node", ""), step.get("text", ""))
                    if fp in _shown_fingerprints:
                        continue
                    _shown_fingerprints.add(fp)
                    _print_status(
                        node=fp[0],
                        status=fp[1],
                    )
                _shown_steps[msg_id] = len(steps)

        elif mode == "updates" and isinstance(data, dict):
            # State update from a specific node — extract final answer when available.
            # Take the LATEST final_answer seen: postprocess runs last and rewrites
            # the fallback/skill answer through the tone wrapper, so earlier values
            # from fallback or reasoner_think would otherwise shadow the toned output.
            for _node_name, node_output in data.items():
                if isinstance(node_output, dict):
                    if node_output.get("final_answer"):
                        final_answer = node_output["final_answer"]
                    if node_output.get("sources"):
                        sources = node_output["sources"]

        elif mode == "error":
            print(_red(f"\n  [error] {data}"))
            return None, [], [], None

    # Always read the last AIMessage's response_metadata for sources and skills —
    # they are stored there by postprocess, not as top-level state fields.
    # Also serves as the final_answer fallback when the run paused on a HITL
    # interrupt (no final_answer in stream events — the interrupt loop detects it).
    if not final_answer:
        try:
            state = await client.threads.get_state(thread_id)
            final_answer = (state.get("values") or {}).get("final_answer")
        except Exception:
            pass
    sources, skills = await _last_ai_message_meta(thread_id)

    return final_answer, sources, skills, None


async def _send_blocking(
    thread_id: str,
    assistant_id: str,
    *,
    input_state: dict | None = None,
    command: dict | None = None,
    context: dict | None = None,
) -> tuple[str | None, list, list, dict | None]:
    """
    Wait for the full response (non-streaming).

    Pass `input_state` for a fresh turn, or `command={"resume": ...}` to resume
    a paused run — exactly one of the two.

    Returns (final_answer, sources, skills, raw_result). The raw result is returned
    so the caller can detect a `__interrupt__` (HITL pause) without a second call.
    sources and skills are read from the last AIMessage's response_metadata.
    """
    result = await client.runs.wait(
        thread_id=thread_id,
        assistant_id=assistant_id,
        input=input_state,
        command=command,
        context=context,
    )
    final_answer = result.get("final_answer") if isinstance(result, dict) else None
    sources, skills = await _last_ai_message_meta(thread_id)
    return final_answer, sources, skills, result


# ─────────────────────────────────────────────────────────────────────────────
# HITL (human-in-the-loop) interrupt handling
# ─────────────────────────────────────────────────────────────────────────────

def _interrupt_value(intr) -> dict | None:
    """Pull the payload dict out of an Interrupt record (dict or object form)."""
    if isinstance(intr, dict):
        val = intr.get("value")
    else:
        val = getattr(intr, "value", None)
    return val if isinstance(val, dict) else None


async def _pending_interrupt(thread_id: str, blocking_result: dict | None = None) -> dict | None:
    """Return the payload of a pending HITL interrupt, or None if the run isn't paused.

    Checks the blocking wait result's `__interrupt__` first (cheap), then falls
    back to thread state (the only signal available after streaming).
    """
    if isinstance(blocking_result, dict):
        intrs = blocking_result.get("__interrupt__")
        if intrs:
            val = _interrupt_value(intrs[0])
            if val:
                return val

    try:
        state = await client.threads.get_state(thread_id)
    except Exception:
        return None

    interrupts = state.get("interrupts")
    if isinstance(interrupts, dict):
        for lst in interrupts.values():
            if lst:
                val = _interrupt_value(lst[0])
                if val:
                    return val
    elif isinstance(interrupts, list) and interrupts:
        val = _interrupt_value(interrupts[0])
        if val:
            return val

    for task in state.get("tasks", []) or []:
        tints = task.get("interrupts") if isinstance(task, dict) else None
        if tints:
            val = _interrupt_value(tints[0])
            if val:
                return val
    return None


def _prompt_for_resume(intr: dict) -> dict | None:
    """Render the HITL pause and collect the user's resume payload.

    Returns the resume payload dict (passed verbatim as command={"resume": ...}),
    or None if the user aborts (EOF / Ctrl-C / empty at an ask_user prompt).
    """
    itype = intr.get("type")
    tool_call_id = intr.get("tool_call_id", "")
    print()

    if itype == "clarification":
        # Pre-routing clarification (no tool_call_id) — free-text answer; the
        # agent merges it and re-routes in the same run.
        print(_yellow("  ⏸  The agent needs to clarify before it can route this:"))
        print(f"     {_bold(intr.get('question') or '(no question provided)')}")
        try:
            reply = input(_bold("You (answer)> ")).strip()
        except (EOFError, KeyboardInterrupt):
            return None
        return {"answer": reply}

    if itype == "ask_user":
        print(_yellow("  ⏸  The agent needs a clarification before it can continue:"))
        print(f"     {_bold(intr.get('question') or '(no question provided)')}")
        try:
            reply = input(_bold("You (answer)> ")).strip()
        except (EOFError, KeyboardInterrupt):
            return None
        # Free-text answer → fed back to the LLM as the ask_user tool result.
        return {"answer": reply, "tool_call_id": tool_call_id}

    if itype == "tool_approval":
        decisions = intr.get("decisions") or ["approve", "reject"]
        print(_yellow("  ⏸  The agent wants to run a tool and needs your approval:"))
        print(f"     tool   : {_bold(intr.get('tool_name') or '?')}")
        if intr.get("tool_args"):
            print(f"     args   : {intr.get('tool_args')}")
        if intr.get("reason"):
            print(f"     reason : {intr.get('reason')}")
        print(_dim(f"     options: {', '.join(decisions)}  "
                   f"(approve / reject, or type free-text feedback to 'respond')"))
        try:
            reply = input(_bold("You (decision)> ")).strip()
        except (EOFError, KeyboardInterrupt):
            return None
        low = reply.lower()
        if low in ("approve", "approved", "yes", "y", "ok"):
            return {"decision": "approve", "tool_call_id": tool_call_id}
        if low in ("reject", "rejected", "deny", "no", "n", ""):
            return {"decision": "reject", "tool_call_id": tool_call_id}
        # Anything else is guidance — "respond" steers the LLM without running the tool.
        return {"decision": "respond", "text": reply, "tool_call_id": tool_call_id}

    # Unknown interrupt type — show the raw payload and forward a plain message.
    print(_yellow(f"  ⏸  The agent paused (type={itype!r}):"))
    print(f"     {intr}")
    try:
        reply = input(_bold("You> ")).strip()
    except (EOFError, KeyboardInterrupt):
        return None
    return {"message": reply, "tool_call_id": tool_call_id}


async def _drive_turn(
    thread_id: str,
    assistant_id: str,
    input_state: dict,
    context: dict,
) -> tuple[str | None, list, list]:
    """Send a turn and resolve any HITL interrupts until the run completes.

    Loops: send → if the run paused on an interrupt, prompt the user and resume
    with their decision → repeat until a final answer (or an aborted pause).
    """
    _print_api_payload("→ send input_state", input_state)
    _print_api_payload("→ send context", context)
    if args.stream:
        final_answer, sources, skills, raw = await _send_streaming(
            thread_id, assistant_id, input_state=input_state, context=context)
    else:
        final_answer, sources, skills, raw = await _send_blocking(
            thread_id, assistant_id, input_state=input_state, context=context)
    _print_api_payload("← final_answer", {"final_answer": final_answer, "sources": sources, "skills": skills})

    while True:
        intr = await _pending_interrupt(thread_id, raw)
        if not intr:
            break
        _print_api_payload("← HITL interrupt payload", intr)
        payload = _prompt_for_resume(intr)
        if payload is None:
            print(_dim("\n  (HITL aborted — run left paused; send another message to resume later)"))
            return None, sources, skills
        command = {"resume": payload}
        _print_api_payload("→ HITL resume command", command)
        if args.stream:
            final_answer, sources, skills, raw = await _send_streaming(
                thread_id, assistant_id, command=command, context=context)
        else:
            final_answer, sources, skills, raw = await _send_blocking(
                thread_id, assistant_id, command=command, context=context)
        _print_api_payload("← final_answer (post-resume)", {"final_answer": final_answer, "sources": sources, "skills": skills})

    return final_answer, sources, skills


# ─────────────────────────────────────────────────────────────────────────────
# Main REPL
# ─────────────────────────────────────────────────────────────────────────────

_HELP_TEXT = """
  Commands:
    quit / exit   — end the session
    clear         — start a new thread (fresh conversation)
    help          — show this help
"""


async def _new_thread() -> str:
    thread = await client.threads.create()
    return thread["thread_id"]


async def main() -> None:
    thread_id = await _new_thread()
    mode_label = _cyan("streaming") if args.stream else _cyan("blocking")
    user_meta = _collect_user_meta()
    pinned_skill_ids = (
        [s.strip() for s in args.pinned_skill_ids.split(",") if s.strip()]
        if args.pinned_skill_ids else None
    )

    _print_separator("═")
    print(f"  {_bold('Interactive Agent Chat')}")
    print(f"  Server    : {args.server_url}")
    print(f"  Assistant : {args.assistant_id}")
    print(f"  Mode      : {mode_label}")
    print(f"  Auth      : {'Bearer token' if auth_token else _yellow('None (unauthenticated)')}")
    if user_meta:
        print(f"  User Meta : {user_meta}")
    if pinned_skill_ids:
        print(f"  Pinned    : {_yellow(', '.join(pinned_skill_ids))}")
    print(f"  Thread    : {_dim(thread_id)}")
    print(f"  {_dim('Type help for commands, quit to exit')}")
    _print_separator("═")
    print()

    while True:
        # ── Prompt ────────────────────────────────────────────────────────────
        try:
            question = input(_bold("You> ")).strip()
        except (EOFError, KeyboardInterrupt):
            print(f"\n{_dim('Session ended.')}")
            break

        if not question:
            continue

        # ── Built-in commands ─────────────────────────────────────────────────
        if question.lower() in ("quit", "exit"):
            print(_dim("Session ended."))
            break

        if question.lower() == "clear":
            thread_id = await _new_thread()
            print(_dim(f"  New thread: {thread_id}"))
            print()
            continue

        if question.lower() == "help":
            print(_HELP_TEXT)
            continue

        # ── Send to agent ─────────────────────────────────────────────────────
        input_state: dict = {
            "messages": [{"role": "user", "content": question}],
            "session_id": thread_id,
        }
        if pinned_skill_ids:
            input_state["_pinned_skill_ids"] = pinned_skill_ids
        context: dict = {"user_id": args.user_id, "ref_id": args.ref_id}
        if user_meta:
            context["user_meta"] = user_meta

        if not args.stream:
            print(_dim("  Waiting for agent..."), end="", flush=True)

        # _drive_turn runs the turn and resolves any HITL pauses (ask_user /
        # tool_approval) by prompting inline and resuming until completion.
        final_answer, sources, skills = await _drive_turn(
            thread_id, args.assistant_id, input_state, context)

        if not args.stream:
            print("\r", end="")  # clear the waiting line
        elif final_answer:
            print()

        if final_answer:
            _print_separator()
            print(_bold("Agent> ") + final_answer)
            _print_skills(skills)
            _print_sources(sources)
            _print_separator()
        else:
            print(_red("  [!] No final answer received."))

        print()


if __name__ == "__main__":
    asyncio.run(main())
