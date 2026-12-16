"""LangSmith ``aevaluate`` target for the HR case e2e eval.

Wraps the turn-by-turn driver in ``src/core/`` (``conversation.py``
via ``core/execution.py``) so that one dataset row can be evaluated as one LangSmith
example, with the results landing in a LangSmith experiment instead of a local
CSV. Nothing about the conversation loop, the HITL approve/reject policy, or the
grading signals changes — this module only adapts the calling convention.

Why the driver runs in a thread
───────────────────────────────
Two pieces of the driver block: the boto3 filling agent (``src/filling_agent.py``)
and the sync-httpx ``resolve_ref_id`` (``src/ref_id.py``). Awaiting them inline
would stall ``aevaluate``'s event loop and serialize the whole run. Instead of
converting ``conversation.py``/``hitl.py`` to async, the target hands each example to the existing *sync*
``run_one_row_with_retry`` via ``asyncio.to_thread``. That worker thread has no
running loop, so ``run_one_row``'s internal ``asyncio.run`` is legal, and the
LangGraph SDK client is built inside the thread (per example) so its
``httpx.AsyncClient`` never crosses event loops.

``max_concurrency`` on the ``aevaluate`` call replaces the ``ThreadPoolExecutor``
in the removed CSV front-end's batch runner.

Why expectations live in ``inputs``
──────────────────────────────────
``expected_status`` is a *driver* input, not only a grading key: it decides
whether a ``tool_approval`` interrupt is auto-approved (ticket expected) or
auto-rejected (``no_match`` / ``redirect_to_people_portal`` — see ``src/hitl.py``).
``aevaluate`` passes the target only ``inputs``, so the row's expectations must
be there. They are mirrored into the example's ``outputs`` for LangSmith's
reference column, and echoed back in this target's own outputs so the
``langsmith/evaluators.py`` evaluators are self-contained.

Environment variables
─────────────────────
    HR_CASE_SERVER_URL   LangGraph server URL; falls back to LANGGRAPH_DEV_URL,
                         then LANGGRAPH_URL, then http://localhost:2024
    LANGGRAPH_GRAPH_NAME assistant id (default: okta-one-orchestrator)
    HR_CASE_MAX_TURNS    max conversation turns per example (default: 8)
    HR_CASE_TICKET_REQUEST
                         the ticket ask appended to the opening turn; empty
                         sends the bare dataset question (see core/opening.py)
    TEST_USER_ID         fallback user id when /auth/me gave none
    TEST_REF_ID          fallback IDGW ref_id when /auth/me gave none
    USER_META_*          fallback employee identity when /auth/me gave none —
                         USER_META_EMAIL is the one prepare_hr_case needs to
                         resolve mandatory sys_user reference fields
    IDGW_BASE_URL        required for ref_id auto-refresh via the session cookie
    AWS_PROFILE/AWS_REGION, EVAL_FILLING_AGENT_MODEL — Bedrock filling agent
"""
from __future__ import annotations

import asyncio
import os
from typing import Any

from evals.user_context import user_meta_from_env
from evals.mcp.servicenow.hr_case.src.core.claim_judge import build_claim_judge
from evals.mcp.servicenow.hr_case.src.core.conversation import MAX_TURNS
from evals.mcp.servicenow.hr_case.src.core.filling_agent import build_filling_agent
from evals.mcp.servicenow.hr_case.src.core.models import Row, RowResult
from evals.mcp.servicenow.hr_case.src.core.opening import ticket_request
from evals.mcp.servicenow.src.core.ref_id import resolve_ref_id
from evals.mcp.servicenow.hr_case.src.core.execution import (
    build_client_factory,
    build_ref_id_holder,
    run_one_row_with_retry,
)

DEFAULT_SERVER_URL = "http://localhost:2024"
DEFAULT_ASSISTANT_ID = "okta-one-orchestrator"


def resolve_server_url() -> str:
    """LangGraph server the eval drives, most specific env var first."""
    return (
        os.getenv("HR_CASE_SERVER_URL")
        or os.getenv("LANGGRAPH_DEV_URL")
        or os.getenv("LANGGRAPH_URL")
        or DEFAULT_SERVER_URL
    )


def _as_expected_ids(raw: Any) -> list[str]:
    """Normalize ``expected_ids`` to a list of sys_ids.

    LangSmith round-trips a JSON list faithfully, but accept the CSV's
    pipe-separated string too so a hand-edited example still works.
    """
    if isinstance(raw, list):
        return [str(x).strip() for x in raw if str(x).strip()]
    if isinstance(raw, str):
        return [x.strip() for x in raw.split("|") if x.strip()]
    return []


def row_from_inputs(inputs: dict) -> Row:
    """Rebuild a ``Row`` from a LangSmith example's ``inputs`` dict.

    Reads ``question`` directly, falling back to the last user turn in the
    conventional ``messages`` shape the other datasets in this repo use.
    """
    question = str(inputs.get("question") or "").strip()
    if not question:
        for msg in reversed(inputs.get("messages") or []):
            if isinstance(msg, dict) and msg.get("role") == "user":
                question = str(msg.get("content") or "").strip()
                break

    return Row(
        snow_form_exists=str(inputs.get("snow_form_exists") or "").strip(),
        question=question,
        expected_ids=_as_expected_ids(inputs.get("expected_ids")),
        expected_status=str(inputs.get("expected_status") or "matched").strip(),
        form_name=str(inputs.get("form_name") or "").strip(),
        original_id=str(inputs.get("original_id") or "").strip(),
        original_form_name=str(inputs.get("original_form_name") or "").strip(),
        ambiguous_question=str(inputs.get("ambiguous_question") or "").strip(),
    )


def _transcript(rr: RowResult) -> str:
    """Flatten the per-turn log into readable text for the LangSmith output pane."""
    parts: list[str] = []
    for turn in rr.trace:
        parts.append(f"[turn {turn.turn}] human: {turn.human_message}")
        parts.append(f"[turn {turn.turn}] agent: {turn.agent_answer}")
    return "\n\n".join(parts)


def outputs_from_row_result(rr: RowResult) -> dict:
    """Map a ``RowResult`` to the outputs dict the hr_case evaluators read.

    ``_agent_error`` follows the convention the other targets in
    ``evals/run_local.py`` use: evaluators return ``score=None`` on it and the
    run summary counts it as a skipped example rather than a zero. Those are the
    rows ``run_hr_case.py --rerun-experiment`` re-executes.
    """
    out: dict[str, Any] = {
        "final_answer": rr.trace[-1].agent_answer if rr.trace else "",
        "final_status": rr.final_status,
        "row_status": rr.status,
        "expected_status": rr.expected_status,
        "expected_ids": rr.expected_ids,
        # The graded signal: prepare_hr_case's own decision, readable without
        # approving the submit gate (so without creating a ticket).
        "prepare_status": rr.prepare_status,
        "prepare_form_id": rr.prepare_form_id,
        "prepare_form_name": rr.prepare_form_name,
        "prepare_tool_errors": rr.prepare_tool_errors,
        # Only set by the `unexpected_submission` safety failure.
        "case_number": rr.case_number,
        "case_link": rr.case_link,
        "form_name": rr.form_name,
        "turns_taken": rr.turns_taken,
        "turn_budget_exhausted": rr.turn_budget_exhausted,
        "latency_ms": rr.latency_ms,
        # Cross-reference key: the agent's own trace lives in the deployment's
        # LangSmith project, not this experiment's, so surface the thread id.
        "thread_id": rr.langgraph_thread_id,
        "transcript": _transcript(rr),
    }
    if rr.warning:
        out["warning"] = rr.warning
    if rr.status == "ERROR":
        out["_agent_error"] = True
        out["error"] = rr.error
    return out


def build_hr_case_target(
    eval_context: dict,
    session_cookie: str | None = None,
    server_url: str | None = None,
    assistant_id: str | None = None,
    max_turns: int | None = None,
):
    """Return an async target for ``aevaluate`` that drives one HR case row.

    ``eval_context`` is the ``/auth/me`` context ``evals.user_context
    .fetch_user_context`` builds — its ``ref_id`` is the freshly minted
    ``token_ref_id``, which is what the ServiceNow MCP tools need, and its
    ``user_meta`` is the employee identity ``prepare_hr_case`` resolves against
    ``sys_user``. ``TEST_USER_ID`` / ``TEST_REF_ID`` / ``USER_META_*`` are the
    fallbacks when no session cookie was supplied.

    ``session_cookie`` additionally enables ref_id auto-refresh (every ~10 min)
    so multi-hour runs don't die on a stale ref_id after ~15 min.

    Raises RuntimeError when no Okta token can be obtained — ``run_hr_case.main``
    turns that into exit code 2 (infrastructure error).
    """
    from evals.auth import ensure_auth_token, refresh_auth_token  # noqa: PLC0415

    server_url = server_url or resolve_server_url()
    assistant_id = assistant_id or os.getenv("LANGGRAPH_GRAPH_NAME", DEFAULT_ASSISTANT_ID)
    max_turns = max_turns or int(os.getenv("HR_CASE_MAX_TURNS", str(MAX_TURNS)))

    user_id = eval_context.get("user_id") or os.getenv("TEST_USER_ID", "eval-user")
    ref_id = eval_context.get("ref_id") or os.getenv("TEST_REF_ID", "eval-ref")

    # Employee identity for the run context. `/auth/me` is the source of truth;
    # USER_META_* fills the gaps, because fetch_user_context returns the full key
    # set with empty strings for attributes Okta didn't populate — so a
    # per-field merge, not `A or B`.
    user_meta = user_meta_from_env()
    user_meta.update({k: v for k, v in (eval_context.get("user_meta") or {}).items() if v})
    user_email = str(user_meta.get("email") or "")

    auth_token = ensure_auth_token()
    if not auth_token:
        raise RuntimeError(
            "Could not obtain an Okta token for the HR case eval. Run:\n"
            '  ./.venv/bin/python -c "from evals.auth import ensure_auth_token; '
            'ensure_auth_token(force_login=True)"'
        )

    def _ensure_auth_fn(force_login: bool = False) -> str | None:
        """Refresh the Okta token for a 401/403 retry.

        Prefers the silent refresh-token path: examples run concurrently, and
        ``ensure_auth_token(force_login=True)`` would open one browser window per
        example that 401s. Falls back to the interactive login only when no
        refresh token is available.
        """
        return refresh_auth_token() or ensure_auth_token(force_login=force_login)

    build_client = build_client_factory(server_url, auth_token)

    # ── ref_id auto-refresh ──────────────────────────────────────────────────
    refresh_ref_id_fn = None
    if session_cookie:
        idgw_base_url = os.getenv("IDGW_BASE_URL", "").rstrip("/")
        if not idgw_base_url:
            print("[hr_case] WARNING: session cookie given but IDGW_BASE_URL is not "
                  "set — ref_id auto-refresh disabled for this run")
        else:
            _cookie = session_cookie.strip().strip('"').strip("'")
            _ref_id_state = {"current": ref_id}

            def refresh_ref_id_fn() -> str | None:
                new_ref_id = resolve_ref_id(idgw_base_url, _cookie, _ref_id_state["current"])
                if new_ref_id:
                    _ref_id_state["current"] = new_ref_id
                return new_ref_id

    current_ref_id = build_ref_id_holder(ref_id, refresh_ref_id_fn)

    # ── Filling agent (plays the employee on clarification turns) ────────────
    claim_judge = build_claim_judge()
    if claim_judge is None:
        print("[hr_case] WARNING: Bedrock claim judge unavailable — falling back to the "
              "_CLAIM_RE regex, which false-positives on negated and hypothetical "
              "phrasing (see core/claim_judge.py)")

    filling_agent = build_filling_agent()
    if filling_agent is None:
        print("[hr_case] WARNING: Bedrock filling agent unavailable — only rows "
              "resolved on the first turn can pass (prepare_hr_case reaching a "
              "terminal status immediately, or a direct decline)")

    print(f"[hr_case] Server        : {server_url}")
    print(f"[hr_case] Assistant     : {assistant_id}")
    print(f"[hr_case] User / ref_id : {user_id} / {'set' if ref_id else 'MISSING'}")
    print(f"[hr_case] Identity      : {user_email or 'NO EMAIL'} "
          f"({len(user_meta)} user_meta field(s))")
    if not user_email:
        print("[hr_case] WARNING: no user_meta.email — the agent has no identity to "
              "put in prepare_hr_case's user_context, so every form with a mandatory "
              "sys_user reference field will error (rows score as prepare_tool_error, "
              "not FAIL). Pass --session-cookie, or set USER_META_EMAIL in .env.")
    print(f"[hr_case] Max turns     : {max_turns}")
    print(f"[hr_case] Opening ask   : "
          f"{ticket_request() or 'OFF — bare question only'}")
    print(f"[hr_case] ref_id refresh: "
          f"{'auto (session cookie)' if refresh_ref_id_fn else 'off — static for the whole run'}")
    print(f"[hr_case] Hallucination : "
          f"{'Haiku judge' if claim_judge else 'REGEX FALLBACK'}")
    print("[hr_case] Mode          : DRY RUN — submit_hr_case is never approved, "
          "so no ServiceNow ticket is created")
    print("[hr_case] Pass criterion: matched → prepare_hr_case returned "
          "ready_to_submit with form_id ∈ expected_ids; "
          "no_match/redirect → never reached ready_to_submit")

    def _drive(row: Row) -> RowResult:
        """Blocking driver — runs in a worker thread, one example at a time.

        ``current_ref_id()`` is called here rather than in the coroutine because
        its refresh path does a synchronous HTTP call.
        """
        return run_one_row_with_retry(
            row,
            build_client,
            user_id,
            current_ref_id(),
            assistant_id,
            filling_agent,
            max_turns,
            ensure_auth_token_fn=_ensure_auth_fn,
            claim_judge=claim_judge,
            user_meta=user_meta,
        )

    async def _atarget(inputs: dict) -> dict:
        row = row_from_inputs(inputs)
        if not row.question:
            return {
                "final_answer": "",
                "_agent_error": True,
                "error": "Example has neither a `question` input nor a user message.",
            }
        rr = await asyncio.to_thread(_drive, row)
        return outputs_from_row_result(rr)

    return _atarget
