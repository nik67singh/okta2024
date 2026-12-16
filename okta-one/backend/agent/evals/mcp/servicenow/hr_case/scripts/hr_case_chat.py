"""
Interactive HR-case chat driver — manual exploration against the BFF.

Talks to the same endpoint the UI uses (``/api/v1/langgraph/threads/runs/chat``)
over a real Okta login, so you can watch one HR-case conversation unfold turn by
turn: the thinking steps, the ``submit_hr_case`` approval gate, and what the agent
does with your decision.

This is the manual counterpart to the two automated front-ends
(``run_hr_case.py``). Use it when you want to see *why* a row
behaves the way it does; use those when you want a score.

Converted from the former ``test.ipynb`` in this package. Differences worth
knowing: dataset rows load through ``src/offline/dataset.py`` instead of pandas,
the HITL interrupt is rendered rather than dumped as a raw dict, and the thread id
is threaded automatically instead of by hand.

Usage
─────
    # From backend/agent/ with the venv active, against a local BFF on :8000.
    python -m evals.mcp.servicenow.hr_case.scripts.hr_case_chat

    # One-shot question, then exit.
    python -m evals.mcp.servicenow.hr_case.scripts.hr_case_chat \
        -m "create an hr ticket for me requesting a new badge"

    # Start from a dataset row (1-based).
    python -m evals.mcp.servicenow.hr_case.scripts.hr_case_chat --dataset test --row 1

    # Against a deployed API.
    python -m evals.mcp.servicenow.hr_case.scripts.hr_case_chat \
        --api-url https://api.one.dev.atko.ai

Interactive commands
────────────────────
    /help          show these commands
    /new           start a fresh thread
    /rows [N]      list the first N dataset rows (default 20)
    /row N         send dataset row N (1-based) as the next message
    /raw           dump the last raw response payload
    /quit          exit

When the agent pauses on an approval gate, just type your decision — ``approve``,
``reject``, or free text. The API routes it back into the paused run.

**This drives the real agent.** Approving a ``submit_hr_case`` gate creates a real
ServiceNow ticket. The automated evals never approve it; here, you choose.

Exit codes
──────────
    0   clean exit
    2   login/transport failure, or bad arguments
    130 interrupted
"""
from __future__ import annotations

import argparse
import http.server
import json
import sys
import time
import urllib.parse
import webbrowser
from pathlib import Path

# ── Resolve paths and load .env ──────────────────────────────────────────────
_evals_root = next(p for p in Path(__file__).resolve().parents if p.name == "evals")
_agent_dir = _evals_root.parent  # backend/agent/
_env_path = _agent_dir / ".env"

if _env_path.exists():
    from dotenv import load_dotenv
    load_dotenv(dotenv_path=_env_path, override=False)

if str(_agent_dir) not in sys.path:
    sys.path.insert(0, str(_agent_dir))

from evals.mcp.servicenow.hr_case.src.offline.dataset import (  # noqa: E402
    DATASET_ALIASES,
    load_rows,
)

DEFAULT_API_BASE_URL = "http://localhost:8000"
LOGIN_TIMEOUT = 30
CHAT_TIMEOUT = 120
DEFAULT_CALLBACK_URI = "http://localhost:8765/api/auth/callback"


# ── Auth ─────────────────────────────────────────────────────────────────────
def login(api_base_url: str, timeout: int = LOGIN_TIMEOUT) -> str:
    """Run the BFF's CLI login flow and return an access token.

    Asks the BFF for an Okta redirect URL, opens it in a browser, catches the
    OAuth callback on a short-lived local HTTP server, then exchanges the code
    for a token. The callback host/port come from the redirect URL itself, so
    this follows whatever the BFF is configured to use.
    """
    import httpx  # noqa: PLC0415

    base = api_base_url.rstrip("/")
    response = httpx.get(f"{base}/api/v1/auth/login", params={"app": "cli"}, timeout=timeout)
    response.raise_for_status()

    redirect_url = response.json().get("redirect_url")
    if not redirect_url:
        raise RuntimeError("Login response did not include redirect_url.")

    params = dict(urllib.parse.parse_qsl(urllib.parse.urlparse(redirect_url).query))
    state = params.get("state")
    if not state:
        raise RuntimeError("Login redirect URL did not include state.")

    parsed = urllib.parse.urlparse(params.get("redirect_uri", DEFAULT_CALLBACK_URI))
    callback_host = parsed.hostname or "localhost"
    callback_port = parsed.port or 80
    callback_path = parsed.path or "/"
    callback: dict[str, str] = {}

    class _CallbackHandler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):  # noqa: N802 - stdlib API
            request = urllib.parse.urlparse(self.path)
            if request.path != callback_path:
                self.send_response(404)
                self.end_headers()
                return
            callback.update(dict(urllib.parse.parse_qsl(request.query)))
            body = b"Login successful. You may close this tab."
            self.send_response(200)
            self.send_header("Content-Type", "text/plain")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *_args):  # silence the default stderr logging
            pass

    print(f"[chat] Opening browser for Okta login (callback on :{callback_port})…")
    with http.server.HTTPServer((callback_host, callback_port), _CallbackHandler) as server:
        server.timeout = 1
        webbrowser.open(redirect_url)
        deadline = time.monotonic() + timeout
        while not callback:
            if time.monotonic() >= deadline:
                raise TimeoutError(
                    f"Timed out after {timeout}s waiting for the login callback. "
                    f"If the browser didn't open, visit:\n  {redirect_url}"
                )
            server.handle_request()

    if callback.get("state") and callback["state"] != state:
        raise RuntimeError("OAuth state mismatch — aborting.")

    code = callback.get("code")
    if not code:
        raise RuntimeError(
            callback.get("error_description")
            or callback.get("error")
            or "No authorization code received."
        )

    response = httpx.post(
        f"{base}/api/v1/auth/exchange-code",
        json={"code": code, "state": state},
        timeout=timeout,
    )
    response.raise_for_status()
    token = response.json().get("access_token")
    if not token:
        raise RuntimeError("Token exchange did not return an access token.")
    print("[chat] Logged in.")
    return token


# ── Chat ─────────────────────────────────────────────────────────────────────
def chat(
    api_base_url: str,
    token: str,
    message: str,
    thread_id: str | None = None,
    timeout: int = CHAT_TIMEOUT,
) -> tuple[dict, str | None]:
    """Send one message; return ``(payload, thread_id)``.

    Passing the returned ``thread_id`` back continues the same checkpointed
    conversation — including resuming a run that is paused on an approval gate.
    """
    import httpx  # noqa: PLC0415

    body: dict = {"message": message}
    if thread_id:
        body["thread_id"] = thread_id

    response = httpx.post(
        f"{api_base_url.rstrip('/')}/api/v1/langgraph/threads/runs/chat",
        json=body,
        headers={"Authorization": f"Bearer {token}"},
        timeout=timeout,
    )
    response.raise_for_status()
    payload = response.json()
    return payload, payload.get("thread_id", thread_id)


def interrupt_of(payload: dict) -> dict | None:
    """The pending HITL interrupt's value dict, if the run is paused."""
    raw = payload.get("__interrupt__") or []
    if not raw:
        return None
    first = raw[0]
    return (first.get("value") or {}) if isinstance(first, dict) else None


def render(payload: dict, *, show_steps: bool = True) -> None:
    """Print an agent response: thinking steps, answer, and any approval gate."""
    if show_steps:
        for block in payload.get("ui") or []:
            steps = ((block or {}).get("props") or {}).get("steps") or []
            for step in steps:
                print(f"    · [{step.get('node', '?')}] {step.get('text', '')}")

    answer = (payload.get("final_answer") or "").strip()
    if answer:
        print(f"\n  agent: {answer}")

    pending = interrupt_of(payload)
    if pending:
        print("\n  ┌─ APPROVAL GATE " + "─" * 46)
        print(f"  │ tool     : {pending.get('tool_name', '?')}")
        print(f"  │ reason   : {pending.get('reason', '?')}")
        if pending.get("summary"):
            print(f"  │ summary  : {pending['summary']}")
        args = pending.get("tool_args") or {}
        if args:
            for line in json.dumps(args, indent=2).splitlines():
                print(f"  │   {line}")
        decisions = pending.get("decisions") or ["approve", "reject"]
        print(f"  └─ reply with one of: {', '.join(decisions)} (or free text)")
        print("     NOTE: approving submit_hr_case creates a REAL ServiceNow ticket.")
    elif not answer:
        print("\n  agent: (no final answer and no interrupt — see /raw)")


# ── Dataset helpers ──────────────────────────────────────────────────────────
def _load_questions(dataset: str | None) -> list[str]:
    if not dataset:
        return []
    path = DATASET_ALIASES.get(dataset, Path(dataset))
    try:
        return [row.question for row in load_rows(Path(path))]
    except (FileNotFoundError, ValueError) as exc:
        print(f"[chat] Could not load dataset {path}: {exc}")
        return []


def _print_rows(questions: list[str], limit: int = 20) -> None:
    if not questions:
        print("[chat] No dataset loaded — pass --dataset train|test.")
        return
    for i, question in enumerate(questions[:limit], start=1):
        preview = question if len(question) <= 96 else question[:95] + "…"
        print(f"  {i:>3}. {preview}")
    if len(questions) > limit:
        print(f"  … {len(questions) - limit} more of {len(questions)}")


HELP = """\
  /help          show these commands
  /new           start a fresh thread
  /rows [N]      list the first N dataset rows (default 20)
  /row N         send dataset row N (1-based)
  /raw           dump the last raw response payload
  /quit          exit
  anything else  sent to the agent (or used as your gate decision when paused)"""


def _repl(api_url: str, token: str, questions: list[str], thread_id: str | None,
          last: dict | None, chat_timeout: int) -> None:
    print("\n[chat] Interactive session. /help for commands, /quit to exit.")
    while True:
        try:
            line = input("\nyou> ").strip()
        except EOFError:
            print()
            return
        if not line:
            continue

        command, _, rest = line.partition(" ")
        command, rest = command.lower(), rest.strip()

        if command in ("/quit", "/exit", "/q"):
            return
        if command == "/help":
            print(HELP)
            continue
        if command == "/new":
            thread_id = None
            print("[chat] New thread — next message starts a fresh conversation.")
            continue
        if command == "/rows":
            _print_rows(questions, int(rest) if rest.isdigit() else 20)
            continue
        if command == "/raw":
            print(json.dumps(last, indent=2) if last else "[chat] Nothing sent yet.")
            continue
        if command == "/row":
            if not rest.isdigit() or not (1 <= int(rest) <= len(questions)):
                print(f"[chat] /row needs 1..{len(questions) or '?'} "
                      "(load a dataset with --dataset).")
                continue
            line = questions[int(rest) - 1]
            print(f"you> {line}")
        elif command.startswith("/"):
            print(f"[chat] Unknown command {command!r}. /help for the list.")
            continue

        try:
            last, thread_id = chat(api_url, token, line, thread_id, chat_timeout)
        except KeyboardInterrupt:
            raise
        except Exception as exc:  # noqa: BLE001 - keep the session alive
            print(f"[chat] Request failed: {exc}")
            continue
        render(last)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Interactive HR-case chat driver against the BFF.",
    )
    parser.add_argument(
        "--api-url", default=DEFAULT_API_BASE_URL,
        help=f"BFF base URL (default: {DEFAULT_API_BASE_URL})",
    )
    parser.add_argument(
        "-m", "--message", default=None,
        help="Send one message and exit instead of starting the REPL.",
    )
    parser.add_argument(
        "--dataset", default=None,
        help=f"Load questions for /row and /rows: the alias "
             f"{'/'.join(sorted(DATASET_ALIASES))}, or a path to a CSV.",
    )
    parser.add_argument(
        "--row", type=int, default=None, metavar="N",
        help="Send dataset row N (1-based) as the opening message. Requires --dataset.",
    )
    parser.add_argument(
        "--token", default=None,
        help="Existing access token — skips the browser login.",
    )
    parser.add_argument(
        "--thread-id", dest="thread_id", default=None,
        help="Continue an existing thread instead of starting a new one.",
    )
    parser.add_argument(
        "--no-steps", action="store_true",
        help="Hide the agent's intermediate thinking steps.",
    )
    parser.add_argument(
        "--chat-timeout", type=int, default=CHAT_TIMEOUT, metavar="SECONDS",
        help=f"Per-message timeout (default: {CHAT_TIMEOUT}).",
    )
    cli = parser.parse_args()

    if cli.row is not None and not cli.dataset:
        print("[chat] --row requires --dataset.")
        sys.exit(2)

    questions = _load_questions(cli.dataset)
    if cli.row is not None and not (1 <= cli.row <= len(questions)):
        print(f"[chat] --row {cli.row} is out of range (loaded {len(questions)} rows).")
        sys.exit(2)

    try:
        token = cli.token or login(cli.api_url)
    except Exception as exc:  # noqa: BLE001 - CLI boundary
        print(f"[chat] Login failed: {exc}")
        sys.exit(2)

    print(f"[chat] API: {cli.api_url}")
    thread_id = cli.thread_id
    last: dict | None = None

    opening = cli.message
    if opening is None and cli.row is not None:
        opening = questions[cli.row - 1]

    if opening:
        print(f"\nyou> {opening}")
        try:
            last, thread_id = chat(cli.api_url, token, opening, thread_id, cli.chat_timeout)
        except Exception as exc:  # noqa: BLE001 - CLI boundary
            print(f"[chat] Request failed: {exc}")
            sys.exit(2)
        render(last, show_steps=not cli.no_steps)
        if thread_id:
            print(f"\n[chat] thread_id: {thread_id}")
        # -m is one-shot; --row seeds an interactive session so you can answer
        # the approval gate it usually triggers.
        if cli.message:
            sys.exit(0)

    _repl(cli.api_url, token, questions, thread_id, last, cli.chat_timeout)
    if thread_id:
        print(f"[chat] thread_id: {thread_id}")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n[chat] Interrupted.")
        sys.exit(130)
