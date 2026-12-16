"""Chat command — send a message to the Okta One agent via the FastAPI."""

from __future__ import annotations

import json
from importlib.metadata import version, PackageNotFoundError
from typing import Any

import readline  # noqa: F401  # enables arrow-key/line editing for console.input()
import httpx
from rich.console import Console
from rich.markdown import Markdown
from rich.markup import escape
from rich.panel import Panel

from okta_one_cli.helpers.config_file import OktaOneConfig
from okta_one_cli.helpers.token import load_access_token


_THREAD_IDS_KEY = "chat_thread_ids"
APP_NAME = "Okta One CLI"

console = Console()


# ── Config / thread persistence ───────────────────────────────────────────────

def _load_chat_context():
    access_token = load_access_token()
    if not access_token:
        console.print("Not logged in. Please run 'okta-one login' first.")
        return None, None, None

    config = OktaOneConfig()
    api_base = config.require_current_url()
    if not api_base:
        return None, None, None

    return config, access_token, api_base.rstrip("/")


def _get_saved_thread_id(config: OktaOneConfig, api_base: str) -> str | None:
    thread_ids = config.load().get(_THREAD_IDS_KEY, {})
    if not isinstance(thread_ids, dict):
        return None
    thread_id = thread_ids.get(api_base)
    return thread_id if isinstance(thread_id, str) and thread_id else None


def _save_thread_id(config: OktaOneConfig, api_base: str, thread_id: str | None) -> None:
    cfg = config.load()
    thread_ids = cfg.get(_THREAD_IDS_KEY, {})
    if not isinstance(thread_ids, dict):
        thread_ids = {}

    if thread_id:
        thread_ids[api_base] = thread_id
    else:
        thread_ids.pop(api_base, None)

    if thread_ids:
        cfg[_THREAD_IDS_KEY] = thread_ids
    else:
        cfg.pop(_THREAD_IDS_KEY, None)

    config.save(cfg)


# ── Error helpers ─────────────────────────────────────────────────────────────

def _print_auth_error(resp: httpx.Response) -> None:
    try:
        error_payload = resp.json()
    except ValueError:
        error_payload = {}

    if isinstance(error_payload, dict):
        if error_payload.get("error") == "user_not_linked":
            console.print(
                "Authentication failed: the saved bearer token was not linked to API-side auth state. "
                "Run 'okta-one login' again so the CLI can complete the /auth/exchange-code flow."
            )
            return
        detail = str(error_payload.get("detail") or "")
        if detail:
            console.print(f"Authentication failed: {escape(detail)}")
            return

    console.print("Authentication failed. Please run 'okta-one login' again.")


def _looks_like_html_response(resp: httpx.Response, body_text: str) -> bool:
    content_type = resp.headers.get("content-type", "").lower()
    snippet = body_text.lstrip().lower()
    return (
        "text/html" in content_type
        or "application/xhtml+xml" in content_type
        or snippet.startswith("<!doctype html")
        or snippet.startswith("<html")
    )


def _summarize_error_response(resp: httpx.Response, body_text: str | None = None) -> str:
    text = (resp.text if body_text is None else body_text).strip()

    if _looks_like_html_response(resp, text):
        if resp.status_code == 404:
            return "This URL returned an HTML 404 page instead of an Okta One API response."
        return "This URL returned an HTML page instead of an Okta One API response."

    content_type = resp.headers.get("content-type", "").lower()
    if "application/json" in content_type:
        try:
            payload = resp.json() if body_text is None else json.loads(text)
        except ValueError:
            payload = None
        if isinstance(payload, dict):
            detail = payload.get("detail") or payload.get("error")
            if detail:
                return str(detail)

    if text:
        single_line = " ".join(text.split())
        if len(single_line) > 180:
            return f"{single_line[:177]}..."
        return single_line

    return resp.reason_phrase or "The request failed."


def _print_request_error(api_base: str, resp: httpx.Response, body_text: str | None = None) -> None:
    reason = resp.reason_phrase or "Request failed"
    summary = _summarize_error_response(resp, body_text)
    console.print(f"Tried to interact with {escape(api_base)}.")
    console.print(f"[red]Error: {resp.status_code} {escape(reason)}. {escape(summary)}[/red]")


# ── Display helpers ───────────────────────────────────────────────────────────

def _print_agent_message(message: str) -> None:
    console.print(Panel(Markdown(message), title="[bold]Agent[/bold]", border_style="blue", padding=(1, 2)))


def _print_interrupt(interrupt: dict[str, Any]) -> None:
    """Render a HITL interrupt with type-specific compact formatting."""
    itype = interrupt.get("type", "")
    raw_prompt = str(interrupt.get("prompt") or "The agent is waiting for your input.")
    raw_title = interrupt.get("title")
    raw_summary = interrupt.get("summary")

    console.print()
    if itype == "tool_approval":
        display = raw_title or raw_prompt
        console.print(f"  [yellow]⏸  Approval needed[/yellow] — {escape(display)}")
        if raw_summary and raw_summary.strip() != display.strip():
            console.print(f"     [dim]{escape(raw_summary)}[/dim]")
    elif itype == "clarification":
        console.print("  [yellow]⏸  Clarification needed before routing:[/yellow]")
        console.print(f"     {escape(raw_prompt)}")
    elif itype == "ask_user":
        console.print("  [yellow]⏸  The agent needs more information:[/yellow]")
        console.print(f"     {escape(raw_prompt)}")
    else:
        console.print(f"  [yellow]⏸  Agent paused (type={escape(itype) or 'unknown'}):[/yellow]")
        console.print(f"     {escape(raw_prompt)}")


# ── API helpers ───────────────────────────────────────────────────────────────

def _get_interrupt(api_base: str, access_token: str, thread_id: str) -> dict[str, Any] | None:
    try:
        resp = httpx.get(
            f"{api_base}/api/v1/langgraph/threads/{thread_id}/interrupt",
            headers={"Authorization": f"Bearer {access_token}"},
            timeout=30,
        )
    except httpx.ConnectError:
        console.print(f"Could not connect to the API at {escape(api_base)}. Is it running?")
        return None
    except Exception as exc:
        console.print(f"Request failed: {escape(str(exc))}")
        return None

    if resp.status_code in (401, 403):
        _print_auth_error(resp)
        return None
    if resp.status_code == 404:
        return None
    if not resp.is_success:
        _print_request_error(api_base, resp)
        return None

    data = resp.json()
    return data if isinstance(data, dict) else None


def _get_last_ai_message(api_base: str, access_token: str, thread_id: str) -> dict[str, Any] | None:
    try:
        resp = httpx.get(
            f"{api_base}/api/v1/langgraph/threads/{thread_id}/history",
            headers={"Authorization": f"Bearer {access_token}"},
            timeout=30,
        )
    except httpx.ConnectError:
        console.print(f"Could not connect to the API at {escape(api_base)}. Is it running?")
        return None
    except Exception as exc:
        console.print(f"Request failed: {escape(str(exc))}")
        return None

    if resp.status_code == 401:
        _print_auth_error(resp)
        return None
    if not resp.is_success:
        _print_request_error(api_base, resp)
        return None

    data = resp.json()
    messages = data.get("messages", []) if isinstance(data, dict) else []
    if not isinstance(messages, list):
        return None

    for item in reversed(messages):
        if isinstance(item, dict) and item.get("role") == "ai":
            return item
    return None


def _resume_paused_thread(
    api_base: str,
    access_token: str,
    thread_id: str,
    message: str,
) -> bool:
    try:
        with httpx.stream(
            "POST",
            f"{api_base}/api/v1/langgraph/threads/{thread_id}/runs/stream",
            json={"message": message},
            headers={
                "Authorization": f"Bearer {access_token}",
                "Accept": "text/event-stream",
            },
            timeout=300,
        ) as resp:
            if resp.status_code == 401:
                _print_auth_error(resp)
                return False
            if not resp.is_success:
                error_body = resp.read().decode("utf-8", errors="replace")
                _print_request_error(api_base, resp, error_body)
                return False

            current_event = ""
            error_detail = ""
            for raw_line in resp.iter_lines():
                line = raw_line.strip()
                if not line:
                    current_event = ""
                    continue
                if line.startswith("event:"):
                    current_event = line[6:].strip()
                    continue
                if current_event == "error" and line.startswith("data:"):
                    payload = line[5:].strip()
                    try:
                        data = json.loads(payload)
                    except ValueError:
                        data = {"detail": payload}
                    if isinstance(data, dict):
                        error_detail = str(data.get("detail") or payload)

            if error_detail:
                console.print(f"[red]Error: {escape(error_detail)}[/red]")
                return False
            return True
    except httpx.ConnectError:
        console.print(f"Could not connect to the API at {escape(api_base)}. Is it running?")
        return False
    except Exception as exc:
        console.print(f"Request failed: {escape(str(exc))}")
        return False


# ── HITL loop ─────────────────────────────────────────────────────────────────

def _normalize_decision(reply: str, decisions: list[str]) -> str:
    """Expand single-letter shortcuts and common aliases to canonical decision words.

    'a' → 'approve', 'r' → 'reject', 'y'/'yes' → 'approve', 'n'/'no' → 'reject'.
    Free-text (anything that doesn't match) is passed through unchanged so the
    agent can classify it as feedback / guidance.
    """
    low = reply.lower().strip()
    for d in decisions:
        if d and low == d[0].lower():
            return d
    if low in ("yes", "y", "ok", "approved"):
        return "approve"
    if low in ("no", "n", "denied", "rejected", "deny"):
        return "reject"
    return reply


def _show_hitl_loading(message: str = "Agent is working..."):
    """Render a loading indicator after a HITL response is submitted."""
    return console.status(message)


def _drive_hitl_loop(api_base: str, access_token: str, thread_id: str) -> bool:
    """Prompt the user for each pending interrupt and resume until resolved.

    Loops until no interrupt remains or the user aborts (EOF / Ctrl-C).
    For tool_approval interrupts the decisions are rendered inline with a
    '›' prompt so single-letter shortcuts ('a', 'r') are accepted.
    Returns False only if the user aborted.
    """
    while True:
        intr = _get_interrupt(api_base, access_token, thread_id)
        if not intr:
            return True

        _print_interrupt(intr)
        decisions = [str(d) for d in (intr.get("decisions") or []) if d]

        if decisions:
            opts = "  ".join(
                f"[bold]\\[{escape(d[0])}][/bold]{escape(d[1:])}" for d in decisions
            )
            input_prompt = (
                f"     {opts}  [dim](free-text to respond)[/dim]\n     [bold]›[/bold] "
            )
        else:
            input_prompt = "\n     [bold]You (answer)>[/bold] "

        try:
            reply = console.input(input_prompt).strip()
        except (EOFError, KeyboardInterrupt):
            console.print()
            return False

        if decisions:
            reply = _normalize_decision(reply, decisions)

        with _show_hitl_loading():
            success = _resume_paused_thread(api_base, access_token, thread_id, reply)
        if not success:
            return False


# ── Core turn driver ──────────────────────────────────────────────────────────

def _send_turn(
    config: OktaOneConfig,
    api_base: str,
    access_token: str,
    message: str,
    thread_id: str | None,
    debug: bool = False,
    show_thread_id: bool = False,
) -> str | None:
    # ── Resume path: thread is already paused on an interrupt ─────────────
    if thread_id:
        intr = _get_interrupt(api_base, access_token, thread_id)
        if intr:
            decisions = [str(d) for d in (intr.get("decisions") or []) if d]
            resume_message = _normalize_decision(message, decisions) if decisions else message
            with _show_hitl_loading():
                success = _resume_paused_thread(api_base, access_token, thread_id, resume_message)
            if not success:
                return thread_id
            _save_thread_id(config, api_base, thread_id)

            if not _drive_hitl_loop(api_base, access_token, thread_id):
                return thread_id

            ai_msg = _get_last_ai_message(api_base, access_token, thread_id)
            content = str(ai_msg.get("content") or "") if ai_msg else ""
            if content:
                _print_agent_message(content)
            else:
                console.print("[red]  [!] No final answer received.[/red]")

            if show_thread_id:
                console.print(f"\n[dim]Thread id: {escape(thread_id)}[/dim]")
            return thread_id

    # ── Fresh turn ────────────────────────────────────────────────────────
    body: dict[str, Any] = {"message": message}
    if thread_id:
        body["thread_id"] = thread_id

    try:
        with console.status("Waiting for agent..."):
            resp = httpx.post(
                f"{api_base}/api/v1/langgraph/threads/runs/chat",
                json=body,
                headers={"Authorization": f"Bearer {access_token}"},
                timeout=120,
            )
    except httpx.ConnectError:
        console.print(f"Could not connect to the API at {escape(api_base)}. Is it running?")
        return thread_id
    except Exception as exc:
        console.print(f"Request failed: {escape(str(exc))}")
        return thread_id

    if resp.status_code == 401:
        _print_auth_error(resp)
        return thread_id
    if not resp.is_success:
        _print_request_error(api_base, resp)
        return thread_id

    data = resp.json()
    next_thread_id = data.get("thread_id") if isinstance(data, dict) else None
    next_thread_id = next_thread_id if isinstance(next_thread_id, str) and next_thread_id else thread_id
    if next_thread_id:
        _save_thread_id(config, api_base, next_thread_id)

    if debug:
        console.print_json(json.dumps(data))
        if show_thread_id and next_thread_id:
            console.print(f"\n[dim]Thread id: {escape(next_thread_id)}[/dim]")
        return next_thread_id

    if data.get("__interrupt__") and next_thread_id:
        if _drive_hitl_loop(api_base, access_token, next_thread_id):
            ai_msg = _get_last_ai_message(api_base, access_token, next_thread_id)
            content = str(ai_msg.get("content") or "") if ai_msg else ""
            if content:
                _print_agent_message(content)
            else:
                console.print("[red]  [!] No final answer received.[/red]")
    else:
        final_answer = data.get("final_answer") if isinstance(data, dict) else None
        if isinstance(final_answer, str) and final_answer:
            _print_agent_message(final_answer)
        else:
            console.print("[red]  [!] No final answer received.[/red]")

    if show_thread_id and next_thread_id:
        console.print(f"\n[dim]Thread id: {escape(next_thread_id)}[/dim]")

    return next_thread_id


# ── Entry points ──────────────────────────────────────────────────────────────

def chat_main(args) -> None:
    message = getattr(args, "message", None)
    if not message:
        continuous_chat_main(args)
        return

    config, access_token, api_base = _load_chat_context()
    if not config or not access_token or not api_base:
        return

    thread_id = getattr(args, "thread_id", None) or _get_saved_thread_id(config, api_base)
    if thread_id:
        interrupt = _get_interrupt(api_base, access_token, thread_id)
        if interrupt:
            _print_interrupt(interrupt)

    _send_turn(
        config,
        api_base,
        access_token,
        message,
        thread_id,
        debug=getattr(args, "debug", False),
        show_thread_id=True,
    )


def continuous_chat_main(args) -> None:
    config, access_token, api_base = _load_chat_context()
    if not config or not access_token or not api_base:
        return

    # Explicit --thread-id flag wins; otherwise always start fresh by default.
    thread_id: str | None = getattr(args, "thread_id", None)
    saved_thread_id = _get_saved_thread_id(config, api_base)

    try:
        _version = version("okta-one-cli")
    except PackageNotFoundError:
        _version = "unknown"

    banner_raw = r"""
  ___  _  _______  _       ___  _   _ _____
 / _ \| |/ /_   _|/ \     / _ \| \ | | ____|
| | | | ' /  | | / _ \   | | | |  \| |  _|
| |_| | . \  | |/ ___ \  | |_| | |\  | |___
 \___/|_|\_\ |_/_/   \_\  \___/|_| \_|_____|"""
    

    banner_panel = Panel(
        banner_raw.strip('\n'),       # Strip newlines so the box fits snugly
        style="bold #1662DD",         # The text inside the box
        border_style="cyan",          # A contrasting border color
        title=f"[white]{APP_NAME}[/white]", # Adds a title to the top border
        subtitle=f"[dim]v{_version}[/dim]", # Adds a subtitle to the bottom border
        expand=False                  # Keeps the box wrapped tight to the text
    )
    console.print(banner_panel)
    if saved_thread_id and not thread_id:
        console.print("[dim]Type /resume to continue your previous conversation, /new to clear it, or /exit to quit.[/dim]")
    else:
        console.print("[dim]Type /new to start a fresh conversation. Type /exit to quit. Type /resume to continue a previous conversation if available.[/dim]")

    if thread_id:
        console.print("[dim]Resuming specified conversation.[/dim]")
        interrupt = _get_interrupt(api_base, access_token, thread_id)
        if interrupt:
            _print_interrupt(interrupt)

    while True:
        try:
            message = console.input("\n[bold]You>[/bold] ").strip()
        except (EOFError, KeyboardInterrupt):
            console.print()
            return

        if not message:
            continue

        lowered = message.lower()
        if lowered in {"/exit", "/quit", "exit", "quit"}:
            return

        if lowered == "/new":
            thread_id = None
            saved_thread_id = None
            _save_thread_id(config, api_base, None)
            console.print("[dim]Started a new conversation. Your next message will create a new thread.[/dim]")
            continue

        if lowered == "/resume":
            if saved_thread_id:
                thread_id = saved_thread_id
                console.print("[dim]Resuming previous conversation.[/dim]")
                interrupt = _get_interrupt(api_base, access_token, thread_id)
                if interrupt:
                    _print_interrupt(interrupt)
            else:
                console.print("[dim]No previous conversation to resume.[/dim]")
            continue

        thread_id = _send_turn(config, api_base, access_token, message, thread_id)
