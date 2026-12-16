"""Tests for the checklist structuring step (BTGAI-3335).

The step restructures the text a judge already wrote into checklist items for the question detail
drawer. It runs after both judges have returned and never sees a score, so what carries the weight:

* **it never raises and never blocks a row** -- every failure path (empty text, a judge error
  string, no tool call, a model exception, malformed output) returns None, and the row simply has
  no checklist.
* **only well-formed items survive** -- bad status, blank label, non-dict entries are dropped, not
  repaired; labels and notes are trimmed and capped; the list is capped.
* **scoring is untouched** -- the judge call is not involved, and the structuring call sends no
  temperature (the model does not accept one) and its own model id.
"""
from unittest.mock import MagicMock, patch

import eval_routes


def _response(tool_input):
    return {"output": {"message": {"content": [{"toolUse": {"name": "submit_checklist", "input": tool_input}}]}}}


def _bedrock(response=None, error=None):
    client = MagicMock()
    if error is not None:
        client.converse.side_effect = error
    else:
        client.converse.return_value = response
    return client


def _run(client, reasoning="1. Goal\n2. Claims checked", kind="correctness"):
    with patch.object(eval_routes, "get_bedrock_client", return_value=client):
        return eval_routes._structure_reasoning(reasoning, kind)


def test_well_formed_items_are_returned_in_order():
    client = _bedrock(
        _response(
            {
                "items": [
                    {"label": "States the user's goal", "status": "info"},
                    {"label": "Escalation path matches", "status": "pass", "note": "Both route to the People team."},
                    {"label": "Offers a case", "status": "fail"},
                ]
            }
        )
    )

    assert _run(client) == [
        {"label": "States the user's goal", "status": "info"},
        {"label": "Escalation path matches", "status": "pass", "note": "Both route to the People team."},
        {"label": "Offers a case", "status": "fail"},
    ]


def test_malformed_items_are_dropped_not_repaired():
    client = _bedrock(
        _response(
            {
                "items": [
                    {"label": "Kept", "status": "pass"},
                    {"label": "   ", "status": "pass"},
                    {"label": "Bad status", "status": "maybe"},
                    {"status": "pass"},
                    "not an object",
                    None,
                ]
            }
        )
    )

    assert _run(client) == [{"label": "Kept", "status": "pass"}]


def test_labels_and_notes_are_trimmed_and_capped_and_the_list_is_capped():
    items = [{"label": f"  step {n}  ", "status": "pass", "note": "n" * 1000} for n in range(30)]
    client = _bedrock(_response({"items": items}))

    result = _run(client)

    assert len(result) == eval_routes._CHECKLIST_MAX_ITEMS
    assert result[0]["label"] == "step 0"
    assert len(result[0]["note"]) == eval_routes._CHECKLIST_NOTE_MAX


def test_a_blank_note_is_left_out():
    client = _bedrock(_response({"items": [{"label": "A", "status": "pass", "note": "  "}]}))

    assert _run(client) == [{"label": "A", "status": "pass"}]


def test_nothing_usable_returns_none():
    assert _run(_bedrock(_response({"items": []}))) is None
    assert _run(_bedrock(_response({"items": [{"label": "", "status": "pass"}]}))) is None
    assert _run(_bedrock(_response({}))) is None
    assert _run(_bedrock(_response({"items": "not a list"}))) is None


def test_no_tool_call_returns_none():
    client = _bedrock({"output": {"message": {"content": [{"text": "sorry"}]}}})

    assert _run(client) is None


def test_a_model_failure_returns_none_instead_of_raising():
    assert _run(_bedrock(error=RuntimeError("throttled"))) is None


def test_empty_reasoning_and_judge_errors_never_call_the_model():
    client = _bedrock(_response({"items": [{"label": "A", "status": "pass"}]}))

    assert _run(client, reasoning="") is None
    assert _run(client, reasoning="   ") is None
    assert _run(client, reasoning="Judge error: model did not call submit_evaluation") is None
    client.converse.assert_not_called()


def test_the_call_uses_its_own_model_and_sends_no_temperature():
    client = _bedrock(_response({"items": [{"label": "A", "status": "pass"}]}))

    _run(client)

    kwargs = client.converse.call_args.kwargs
    assert kwargs["modelId"] == eval_routes.EVAL_STRUCTURE_MODEL_ID
    assert kwargs["modelId"] != eval_routes.EVAL_JUDGE_MODEL_ID
    assert "temperature" not in kwargs["inferenceConfig"]


def test_the_prompt_carries_the_reasoning_and_the_kind_but_no_score():
    client = _bedrock(_response({"items": [{"label": "A", "status": "pass"}]}))

    _run(client, reasoning="1. Claim one is supported.", kind="hallucination")

    prompt = client.converse.call_args.kwargs["messages"][0]["content"][0]["text"]
    assert "1. Claim one is supported." in prompt
    assert "supported by the reference or the retrieved context" in prompt
    assert "score" not in prompt.lower().replace("scoring", "")


# --------------------------------------------------------------------------------------------
# The pipeline: the checklist reaches the result row, and cannot touch a score.
# --------------------------------------------------------------------------------------------
import asyncio
import uuid
from contextlib import asynccontextmanager
from unittest.mock import AsyncMock

from tests import test_eval_hitl_bleed as harness

_FINAL = {
    "thread_id": harness.THREAD_ID,
    "final_answer": "Open account settings.",
    "messages": [{"role": "assistant", "content": "Open account settings."}],
    "response_metadata": {"skills": [{"skill_name": "IT Support"}]},
}


def _run_row(structure, *, eval_type="routing_quality"):
    """Run one example that HAS a reference answer, so both judges fire, with the judges and the
    structuring step faked. Returns the final result row."""
    example = {
        "id": harness.EXAMPLE_ID,
        "inputs": {"question": "How do I reset my password?"},
        "outputs": {"expected_answer": "Use account settings."},
        "metadata": {"expected_skill": "IT Support"},
    }
    client = harness._FakeHttpClient([_FINAL])
    original_get = client.get

    async def get(url, **kwargs):
        if "/examples" in url:
            offset = kwargs.get("params", {}).get("offset")
            return harness._FakeResponse(json_body=[example] if offset == 0 else [])
        return await original_get(url, **kwargs)

    client.get = get

    skill = MagicMock()
    skill.skill_id = harness.SKILL_ID
    skill.skill_name = "IT Support"
    db = AsyncMock()
    result = MagicMock()
    result.scalar_one_or_none.return_value = skill
    db.execute = AsyncMock(return_value=result)
    completed = []

    @asynccontextmanager
    async def session_local():
        yield db

    async def update(_eval_id, **kwargs):
        if kwargs.get("status") == "completed":
            completed.append(kwargs.get("results") or [])

    async def no_job(*_a, **_k):
        return {"status": "running"}

    judged = {"score": 0.8, "reason": "1. Goal ok\n2. Claim supported", "claim_count": 0,
              "is_safety_refusal": False, "is_retrieval_gap": False}
    with (
        patch.object(eval_routes, "AsyncSessionLocal", session_local),
        patch.object(eval_routes, "_update_eval_job", update),
        patch.object(eval_routes, "_get_eval_job", no_job),
        patch.object(eval_routes.httpx, "AsyncClient", lambda *a, **k: client),
        patch.object(eval_routes, "_score_correctness", return_value=dict(judged)),
        patch.object(eval_routes, "_score_hallucination", return_value=dict(judged)),
        patch.object(eval_routes, "_structure_reasoning", structure),
    ):
        asyncio.run(
            eval_routes._run_eval_background(
                eval_id=str(uuid.uuid4()),
                skill_ids=[harness.SKILL_ID],
                dataset_id=harness.DATASET_ID,
                okta_one_session="fake-session",
                eval_type=eval_type,
            )
        )
    return completed[0][0] if completed and completed[0] else None


def test_each_row_carries_both_checklists():
    calls = []

    def structure(reasoning, kind):
        calls.append((reasoning, kind))
        return [{"label": f"{kind} item", "status": "pass"}]

    row = _run_row(structure)

    assert row["correctness_checklist"] == [{"label": "correctness item", "status": "pass"}]
    assert row["hallucination_checklist"] == [{"label": "hallucination item", "status": "pass"}]
    # Each checklist is built from that judge's own reasoning.
    assert [kind for _, kind in calls] == ["correctness", "hallucination"]
    assert all(reasoning == "1. Goal ok\n2. Claim supported" for reasoning, _ in calls)


def test_a_failed_structuring_leaves_the_scores_and_reasons_exactly_as_the_judges_gave_them():
    with_checklist = _run_row(lambda reasoning, kind: [{"label": "x", "status": "pass"}])
    without_checklist = _run_row(lambda reasoning, kind: None)

    assert without_checklist["correctness_checklist"] is None
    assert without_checklist["hallucination_checklist"] is None
    for field in (
        "correctness_score",
        "correctness_reason",
        "hallucination_score",
        "hallucination_reason",
        "unsupported_claim_count",
        "is_retrieval_gap",
        "is_safety_refusal",
        "match",
    ):
        assert without_checklist[field] == with_checklist[field], field
    assert without_checklist["correctness_score"] == 0.8


def test_a_two_turn_hitl_row_has_no_checklist_because_no_judge_runs():
    called = []
    row = _run_row(lambda reasoning, kind: called.append(kind), eval_type="hitl_2turn")

    assert called == []
    assert row["correctness_checklist"] is None


# --------------------------------------------------------------------------------------------
# BTGAI-3366: the judges run together, within a shared limit, and give the same results.
# --------------------------------------------------------------------------------------------
import time


def _judge_result(score, reason="r", claim_count=None, refusal=None, gap=None):
    return {"score": score, "reason": reason, "claim_count": claim_count,
            "is_safety_refusal": refusal, "is_retrieval_gap": gap}


def _patched_judges(order=None):
    """Every judge faked with distinct, recognisable results; optionally records call order."""
    def make(name, result):
        def fn(*_args):
            if order is not None:
                order.append(name)
            return result
        return fn

    return (
        patch.object(eval_routes, "_score_correctness", make("c", _judge_result(0.8, "c-why", refusal=False))),
        patch.object(eval_routes, "_score_hallucination", make("h", _judge_result(1.0, "h-why", claim_count=2, gap=True))),
        patch.object(eval_routes, "_score_relevance", make("rel", _judge_result(0.6, "rel-why"))),
        patch.object(eval_routes, "_score_specificity", make("spec", _judge_result(0.4, "spec-why"))),
        patch.object(eval_routes, "_structure_reasoning", lambda reason, kind: [{"label": f"{kind}:{reason}", "status": "pass"}]),
    )


def _judge(full_quality):
    import contextlib

    with contextlib.ExitStack() as stack:
        for p in _patched_judges():
            stack.enter_context(p)
        return asyncio.run(
            eval_routes._judge_question(
                question="q", reference_answer="ref", agent_answer="ans",
                kendra_payload=None, citations=[], category="", full_quality=full_quality,
            )
        )


def test_every_judge_result_lands_in_the_right_field():
    judged = _judge(full_quality=True)

    assert judged["correctness_score"] == 0.8 and judged["correctness_reason"] == "c-why"
    assert judged["is_safety_refusal"] is False
    assert judged["hallucination_score"] == 1.0 and judged["hallucination_reason"] == "h-why"
    assert judged["unsupported_claim_count"] == 2 and judged["is_retrieval_gap"] is True
    assert judged["relevance_score"] == 0.6 and judged["specificity_score"] == 0.4
    # Each checklist is built from its own judge's reasoning.
    assert judged["correctness_checklist"] == [{"label": "correctness:c-why", "status": "pass"}]
    assert judged["hallucination_checklist"] == [{"label": "hallucination:h-why", "status": "pass"}]


def test_routing_quality_skips_the_full_quality_judges():
    judged = _judge(full_quality=False)

    assert judged["relevance_score"] is None and judged["specificity_score"] is None
    assert judged["format_compliance_score"] is None
    assert judged["correctness_score"] == 0.8


def test_the_judges_of_one_question_run_at_the_same_time_not_one_after_another():
    """Two judges that each take 0.3 s finish in about 0.3 s together, not 0.6 s in a row."""
    def slow(*_args):
        time.sleep(0.3)
        return _judge_result(0.5)

    import contextlib

    with contextlib.ExitStack() as stack:
        stack.enter_context(patch.object(eval_routes, "_score_correctness", slow))
        stack.enter_context(patch.object(eval_routes, "_score_hallucination", slow))
        stack.enter_context(patch.object(eval_routes, "_structure_reasoning", lambda *_a: None))
        started = time.monotonic()
        asyncio.run(
            eval_routes._judge_question(
                question="q", reference_answer="r", agent_answer="a", kendra_payload=None,
                citations=[], category="", full_quality=False,
            )
        )
        elapsed = time.monotonic() - started

    assert elapsed < 0.55, f"judges ran in sequence ({elapsed:.2f}s)"


def test_a_failed_judge_does_not_stop_the_others_or_the_row():
    failed = _judge_result(None, reason="Judge error: boom")
    import contextlib

    with contextlib.ExitStack() as stack:
        stack.enter_context(patch.object(eval_routes, "_score_correctness", lambda *_a: failed))
        stack.enter_context(patch.object(eval_routes, "_score_hallucination", lambda *_a: _judge_result(0.9, "ok")))
        stack.enter_context(patch.object(eval_routes, "_structure_reasoning", lambda reason, kind: None))
        judged = asyncio.run(
            eval_routes._judge_question(
                question="q", reference_answer="r", agent_answer="a", kendra_payload=None,
                citations=[], category="", full_quality=False,
            )
        )

    assert judged["correctness_score"] is None
    assert judged["hallucination_score"] == 0.9
    assert judged["correctness_checklist"] is None


def test_the_checklists_are_built_after_both_reasons_exist():
    seen = []

    def structure(reason, kind):
        seen.append((kind, reason))
        return None

    import contextlib

    with contextlib.ExitStack() as stack:
        stack.enter_context(patch.object(eval_routes, "_score_correctness", lambda *_a: _judge_result(0.8, "C reason")))
        stack.enter_context(patch.object(eval_routes, "_score_hallucination", lambda *_a: _judge_result(0.9, "H reason")))
        stack.enter_context(patch.object(eval_routes, "_structure_reasoning", structure))
        asyncio.run(
            eval_routes._judge_question(
                question="q", reference_answer="r", agent_answer="a", kendra_payload=None,
                citations=[], category="", full_quality=False,
            )
        )

    assert sorted(seen) == [("correctness", "C reason"), ("hallucination", "H reason")]
