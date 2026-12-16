"""Regression coverage for BTGAI-3195: evals bleeding into the HITL flow.

_run_eval_background's turn-1 call went through _send_turn for every eval_type, and
_send_turn unconditionally auto-answered any ask_user/clarification interrupt with a
canned "Yes, please go ahead and proceed." before returning. That auto-resume is the
correct behavior for hitl_2turn (the eval literally exists to walk the agent toward the
tool_approval gate), but routing_quality/full_quality are not HITL-aware: when the agent
asked a clarifying question on turn 1, the eval silently answered it on the agent's
behalf and scored the *post-clarification* response as if it were the agent's answer to
the original dataset question — the HITL flow "bled" into a non-HITL eval run.

These tests drive _run_eval_background directly (not through the HTTP layer — the
run-routing/status tests in test_eval_chat.py already cover that surface and just stub
this function out). httpx.AsyncClient is replaced with a fake that dispatches by URL, so
we can assert exactly how many times the BFF endpoint was called per eval_type.
"""
import uuid
from contextlib import asynccontextmanager
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

import eval_routes


SKILL_ID = uuid.uuid4()
DATASET_ID = str(uuid.uuid4())
EXAMPLE_ID = str(uuid.uuid4())
THREAD_ID = str(uuid.uuid4())

ASK_USER_RESULT = {
    "thread_id": THREAD_ID,
    "__interrupt__": [{"value": {"type": "ask_user", "question": "Which environment do you mean?"}}],
    "active_skill": {"skill_name": "IT Support"},
}

RESUMED_RESULT = {
    "thread_id": THREAD_ID,
    "final_answer": "Here's your answer after clarification.",
    "messages": [{"role": "assistant", "content": "Here's your answer after clarification."}],
    "response_metadata": {"skills": [{"skill_name": "IT Support"}]},
}


def _example(question="How do I reset my VPN?", expected_skill="IT Support"):
    return {
        "id": EXAMPLE_ID,
        "inputs": {"question": question},
        "outputs": {},
        "metadata": {"expected_skill": expected_skill},
    }


class _FakeResponse:
    def __init__(self, *, status_code=200, json_body=None):
        self.status_code = status_code
        self._json_body = json_body or {}
        self.text = ""

    def json(self):
        return self._json_body

    def raise_for_status(self):
        pass


class _FakeHttpClient:
    """Dispatches on URL substring — enough to route the handful of distinct calls
    _run_eval_background makes (LangSmith examples/sessions/runs, and the BFF chat
    endpoint) without needing a real HTTP layer."""

    def __init__(self, bff_responses, *_args, **_kwargs):
        self._bff_responses = list(bff_responses)
        self.bff_calls = []

    async def __aenter__(self):
        return self

    async def __aexit__(self, *_exc):
        return False

    async def aclose(self):
        pass

    async def get(self, url, **kwargs):
        if "/examples" in url:
            return _FakeResponse(json_body=[_example()] if "offset" in kwargs.get("params", {}) and kwargs["params"]["offset"] == 0 else [])
        raise AssertionError(f"unexpected GET {url}")

    async def post(self, url, **kwargs):
        # /threads/runs/eval (the BFF chat call) contains "/runs" as a substring, so it
        # must be checked before the bare "/runs" (LangSmith run-logging) branch.
        if "/threads/runs/eval" in url:
            self.bff_calls.append(kwargs.get("json"))
            resp = self._bff_responses[min(len(self.bff_calls) - 1, len(self._bff_responses) - 1)]
            return _FakeResponse(json_body=resp)
        if "/sessions" in url:
            return _FakeResponse(json_body={"id": str(uuid.uuid4())})
        if "/runs" in url:
            return _FakeResponse(json_body={})
        raise AssertionError(f"unexpected POST {url}")

    async def patch(self, url, **kwargs):
        return _FakeResponse(json_body={})


def _run_background(eval_type: str, bff_responses: list):
    """Run _run_eval_background for one example, with every external dependency
    (DB, LangSmith, the BFF) faked. Returns (fake_client, final_results, all_updates) — the
    fake client to inspect how many BFF calls were made, the result rows from the job's final
    "completed" update (empty if that update never lands), and every _update_eval_job call
    made along the way (this file's own tests only look at the first two; all_updates backs
    test_experiment_name_is_persisted_locally_too below, a different concern reusing this
    same fake rather than duplicating it)."""
    fake_client = _FakeHttpClient(bff_responses)
    completed_updates = []
    all_updates = []

    mock_skill = MagicMock()
    mock_skill.skill_id = SKILL_ID
    mock_skill.skill_name = "IT Support"

    mock_db = AsyncMock()
    skill_result = MagicMock()
    skill_result.scalar_one_or_none.return_value = mock_skill
    mock_db.execute = AsyncMock(return_value=skill_result)

    @asynccontextmanager
    async def _fake_session_local():
        yield mock_db

    async def _capturing_update_eval_job(_eval_id, **kwargs):
        all_updates.append(kwargs)
        if kwargs.get("status") == "completed":
            completed_updates.append(kwargs.get("results") or [])

    async def _noop_get_eval_job(*_args, **_kwargs):
        return {"status": "running"}

    with (
        patch.object(eval_routes, "AsyncSessionLocal", _fake_session_local),
        patch.object(eval_routes, "_update_eval_job", _capturing_update_eval_job),
        patch.object(eval_routes, "_get_eval_job", _noop_get_eval_job),
        patch.object(eval_routes.httpx, "AsyncClient", lambda *a, **k: fake_client),
    ):
        import asyncio

        asyncio.run(
            eval_routes._run_eval_background(
                eval_id=str(uuid.uuid4()),
                skill_ids=[SKILL_ID],
                dataset_id=DATASET_ID,
                okta_one_session="fake-session",
                eval_type=eval_type,
            )
        )

    return fake_client, (completed_updates[0] if completed_updates else []), all_updates


def test_routing_quality_does_not_auto_resume_an_ask_user_interrupt():
    """The bug: turn 1 pauses on ask_user, routing_quality is not HITL-aware, so the
    eval must NOT answer on the agent's behalf. Exactly one BFF call should be made —
    no auto-resume round trip — and the row must report the interrupt rather than
    silently scoring a fabricated post-clarification answer."""
    client, results, _updates = _run_background("routing_quality", [ASK_USER_RESULT])
    assert len(client.bff_calls) == 1
    assert results[0]["hitl_interrupted"] is True
    assert results[0]["hitl_response"] == "Which environment do you mean?"


def test_full_quality_does_not_auto_resume_an_ask_user_interrupt():
    client, results, _updates = _run_background("full_quality", [ASK_USER_RESULT])
    assert len(client.bff_calls) == 1
    assert results[0]["hitl_interrupted"] is True


def test_hitl_2turn_still_auto_resumes_ask_user_towards_the_gate():
    """hitl_2turn is the one eval type this loop exists for — must be unchanged.
    No followup_message on this example, so eval_type alone must be what triggers
    the resume attempt (the gate must not silently depend on the metadata column
    too, or a hitl_2turn row missing it would regress back to this bug)."""
    client, _results, _updates = _run_background("hitl_2turn", [ASK_USER_RESULT, RESUMED_RESULT])
    assert len(client.bff_calls) == 2


def test_experiment_name_is_persisted_locally_too():
    """BTGAI-3313, fixed after review: EvalJob.name was added specifically to hold the
    generated experiment name locally, but the write path only ever pushed it to LangSmith
    as the session name — the local column stayed NULL forever. The name and experiment_id
    must land in the SAME _update_eval_job call, since that's the one that fires right after
    the LangSmith session is created."""
    _client, _results, updates = _run_background("routing_quality", [ASK_USER_RESULT])

    name_updates = [u for u in updates if "name" in u]
    assert len(name_updates) == 1, "expected exactly one _update_eval_job call to set name"
    assert name_updates[0]["name"].startswith("routing-eval-")
    assert "experiment_id" in name_updates[0], "name and experiment_id should be set together"


def test_each_row_records_the_thread_it_ran_on():
    """BTGAI-3309: the question detail drawer shows (and copies) the thread id, so the row has to
    keep the one the agent returned."""
    result = dict(ASK_USER_RESULT, thread_id="thread-abc")
    _client, results, _updates = _run_background("routing_quality", [result])
    assert results[0]["thread_id"] == "thread-abc"



def test_a_hitl_run_cancelled_mid_clarification_sends_no_more_resumes():
    """A queued hitl_2turn question: once the run is cancelled, the ask_user resume loop stops."""
    import asyncio

    calls = []

    class Client:
        async def post(self, url, **kwargs):
            calls.append(kwargs["json"])
            return _FakeResponse(json_body=ASK_USER_RESULT)

    async def cancelled():
        return True

    ctx = eval_routes._RunContext(
        eval_id="e", eval_type="hitl_2turn", pinned_skill_ids=[], bff_auth={},
        bff_chat_url="https://bff/threads/runs/eval", bff_http=Client(), ls_http=None,
        experiment_id=None, total=1, is_cancelled=cancelled,
    )
    with pytest.raises(eval_routes._RunCancelled):
        asyncio.run(eval_routes._send_turn(ctx, "hi", None))
    assert len(calls) == 1
