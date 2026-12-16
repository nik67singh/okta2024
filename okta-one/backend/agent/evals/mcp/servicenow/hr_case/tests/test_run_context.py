"""The run context the driver sends to LangGraph must carry ``user_meta``.

``prepare_hr_case`` fills mandatory ``sys_user`` reference fields by resolving
``user_context.email`` against ``sys_user``. The model takes that email from the
identity block the agent renders out of ``runtime.context["user_meta"]``
(``utils/text.py::build_user_info``). While the driver sent only
``{user_id, ref_id}``, every form with such a field died inside the MCP tool —
either ``user_context.email is required for mandatory sys_user reference
fields`` or ``No active ServiceNow user found with email: <invented>``, the
invented address coming from the filling agent's "supply plausible values"
instruction. Those rows land as ERROR (unscorable), not FAIL, so the eval went
quietly blind to them. This test keeps the key wired.

Run: ``./.venv/bin/pytest evals/mcp/servicenow/hr_case/tests/test_run_context.py``
"""
from __future__ import annotations

from evals.mcp.servicenow.hr_case.src.core.conversation import run_one_row
from evals.mcp.servicenow.hr_case.src.core.models import Row

_DECLINE = "That isn't something I can help with — please contact the People team."


class _StubRuns:
    """Records the ``context`` of every run and answers with a flat decline.

    A decline ends the conversation on turn 1 (``agent_refused``), so the driver
    needs no filling agent and the loop can't spin.
    """

    def __init__(self, seen: list[dict]) -> None:
        self.seen = seen

    async def wait(self, *, thread_id, assistant_id, context, **kwargs) -> dict:  # noqa: ANN001, ARG002
        self.seen.append(context)
        return {"final_answer": _DECLINE}


class _StubThreads:
    async def create(self) -> dict:
        return {"thread_id": "thread-1"}

    async def get_state(self, thread_id: str) -> dict:  # noqa: ARG002
        return {"values": {"final_answer": _DECLINE}}


class _StubClient:
    def __init__(self) -> None:
        self.contexts: list[dict] = []
        self.runs = _StubRuns(self.contexts)
        self.threads = _StubThreads()


def _row() -> Row:
    return Row(
        snow_form_exists="FALSE",
        question="Can you tell me the office wifi password?",
        expected_ids=[],
        expected_status="no_match",
    )


def _drive(client: _StubClient, **kwargs) -> None:
    run_one_row(
        _row(), client, "00u-user", "ref-abc", "okta-one-orchestrator",
        None,  # filling_agent — unused: the stub declines on turn 1
        1,     # max_turns
        **kwargs,
    )


def test_user_meta_reaches_the_run_context() -> None:
    client = _StubClient()
    _drive(client, user_meta={"email": "employee@okta.com", "department": "Engineering"})

    assert client.contexts, "driver never issued a run"
    assert client.contexts[0] == {
        "user_id": "00u-user",
        "ref_id": "ref-abc",
        "user_meta": {"email": "employee@okta.com", "department": "Engineering"},
    }


def test_user_meta_is_copied_not_aliased() -> None:
    """The caller's dict is shared across every row; the driver must not own it."""
    client = _StubClient()
    caller_meta = {"email": "employee@okta.com"}
    _drive(client, user_meta=caller_meta)

    sent = client.contexts[0]["user_meta"]
    assert sent == caller_meta
    assert sent is not caller_meta


def test_absent_user_meta_leaves_the_context_unchanged() -> None:
    """Callers that pass nothing keep the pre-existing two-key payload."""
    client = _StubClient()
    _drive(client)

    assert client.contexts[0] == {"user_id": "00u-user", "ref_id": "ref-abc"}
