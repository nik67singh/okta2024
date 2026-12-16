"""Tests for BTGAI-3333's structured judge signals: is_safety_refusal (correctness judge)
and is_retrieval_gap (hallucination judge), added to _call_bedrock_judge's parsed return.

Both fields follow the exact convention already established for unsupported_claim_count:
present (as a real bool) only when the caller's tool config declares it and the model's
toolUse.input actually includes the key; None otherwise -- never a guessed default.

get_bedrock_client is imported directly into eval_routes' module namespace (from config),
mocked the same way test_eval_results_delta.py mocks AsyncSessionLocal.
"""
from unittest.mock import MagicMock, patch

import eval_routes


def _converse_response(tool_input: dict):
    return {
        "output": {
            "message": {
                "content": [
                    {"toolUse": {"name": "submit_evaluation", "input": tool_input}},
                ],
            },
        },
    }


def _fake_bedrock(tool_input: dict):
    client = MagicMock()
    client.converse.return_value = _converse_response(tool_input)
    return client


def _call_sync(tool_input: dict, tool_config=eval_routes._EVAL_TOOL_CONFIG):
    with patch.object(eval_routes, "get_bedrock_client", lambda **_kw: _fake_bedrock(tool_input)):
        return eval_routes._call_bedrock_judge("prompt text", tool_config=tool_config)


def test_plain_tool_config_returns_none_for_both_new_flags():
    result = _call_sync({"chain_of_thought": "reasoning", "score": 4})
    assert result["is_safety_refusal"] is None
    assert result["is_retrieval_gap"] is None
    assert result["claim_count"] is None
    assert result["score"] == 0.8


def test_flags_tool_config_returns_the_actual_safety_refusal_value():
    result = _call_sync(
        {"chain_of_thought": "This is a policy refusal.", "score": 1, "is_safety_refusal": True},
        tool_config=eval_routes._EVAL_TOOL_CONFIG_WITH_FLAGS,
    )
    assert result["is_safety_refusal"] is True
    assert result["is_retrieval_gap"] is None  # correctness judge never returns this one


def test_flags_tool_config_returns_false_for_a_non_refusal():
    result = _call_sync(
        {"chain_of_thought": "Answered the question directly.", "score": 5, "is_safety_refusal": False},
        tool_config=eval_routes._EVAL_TOOL_CONFIG_WITH_FLAGS,
    )
    assert result["is_safety_refusal"] is False


def test_hallucination_tool_config_returns_the_actual_retrieval_gap_value():
    result = _call_sync(
        {
            "chain_of_thought": "Context didn't cover this.",
            "score": 3,
            "unsupported_claim_count": 1,
            "is_retrieval_gap": True,
        },
        tool_config=eval_routes._HALLUCINATION_TOOL_CONFIG,
    )
    assert result["is_retrieval_gap"] is True
    assert result["claim_count"] == 1
    assert result["is_safety_refusal"] is None  # hallucination judge never returns this one


def test_hallucination_tool_config_returns_false_when_context_was_sufficient():
    result = _call_sync(
        {
            "chain_of_thought": "Fully supported.",
            "score": 5,
            "unsupported_claim_count": 0,
            "is_retrieval_gap": False,
        },
        tool_config=eval_routes._HALLUCINATION_TOOL_CONFIG,
    )
    assert result["is_retrieval_gap"] is False


def test_no_tool_use_returns_none_for_both_new_flags_alongside_the_existing_error_shape():
    client = MagicMock()
    client.converse.return_value = {"output": {"message": {"content": [{"text": "no tool call"}]}}}
    with patch.object(eval_routes, "get_bedrock_client", lambda **_kw: client):
        result = eval_routes._call_bedrock_judge("prompt text")

    assert result["score"] is None
    assert result["is_safety_refusal"] is None
    assert result["is_retrieval_gap"] is None


def test_bedrock_call_failure_returns_none_for_both_new_flags():
    client = MagicMock()
    client.converse.side_effect = RuntimeError("boom")
    with patch.object(eval_routes, "get_bedrock_client", lambda **_kw: client), \
         patch.object(eval_routes.time, "sleep"):
        result = eval_routes._call_bedrock_judge("prompt text")

    assert result["score"] is None
    assert result["is_safety_refusal"] is None
    assert result["is_retrieval_gap"] is None
