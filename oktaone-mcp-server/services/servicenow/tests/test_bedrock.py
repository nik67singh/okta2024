from unittest.mock import MagicMock

import pytest

from app.bedrock import BedrockStructuredRunnable, _deref
from app.discovery import FormClassification
from app.tools.prepare_case import ExtractedValues

GEN = "27c78de49f331200d9011977677fcfb3"


def _converse_response(tool_input: dict, name: str = "classify_form") -> dict:
    return {"output": {"message": {"content": [{"toolUse": {"name": name, "input": tool_input}}]}}}


def _runnable(client, model=FormClassification, name="classify_form"):
    return BedrockStructuredRunnable(client, "model-x", model, tool_name=name, max_tokens=42)


def test_deref_inlines_nested_defs():
    # FormClassification has candidates: list[Candidate] -> pydantic emits $defs/$ref.
    schema = _deref(FormClassification.model_json_schema())
    assert "$defs" not in schema
    items = schema["properties"]["candidates"]["items"]
    assert "$ref" not in items
    assert items["type"] == "object"  # Candidate inlined
    assert "form_id" in items["properties"]


def test_invoke_returns_validated_model_and_builds_request():
    client = MagicMock()
    client.converse.return_value = _converse_response(
        {"status": "matched", "selected_form_id": GEN, "confidence": "high"}
    )
    out = _runnable(client).invoke([("system", "sys"), ("human", "hi")])

    assert isinstance(out, FormClassification)
    assert out.status == "matched" and out.selected_form_id == GEN

    kwargs = client.converse.call_args.kwargs
    assert kwargs["modelId"] == "model-x"
    assert kwargs["system"] == [{"text": "sys"}]
    assert kwargs["messages"] == [{"role": "user", "content": [{"text": "hi"}]}]
    assert kwargs["inferenceConfig"] == {"maxTokens": 42}
    assert kwargs["toolConfig"]["toolChoice"] == {"tool": {"name": "classify_form"}}
    assert "$defs" not in kwargs["toolConfig"]["tools"][0]["toolSpec"]["inputSchema"]["json"]


def test_invoke_omits_system_when_no_system_message():
    client = MagicMock()
    client.converse.return_value = _converse_response({"values": {}}, name="extract_values")
    out = _runnable(client, ExtractedValues, "extract_values").invoke([("human", "x")])
    assert isinstance(out, ExtractedValues)
    assert "system" not in client.converse.call_args.kwargs


def test_invoke_raises_when_no_matching_tool_use():
    client = MagicMock()
    client.converse.return_value = {"output": {"message": {"content": [{"text": "no tool here"}]}}}
    with pytest.raises(ValueError, match="no 'classify_form' tool use"):
        _runnable(client).invoke([("human", "x")])


def test_invoke_errors_propagate():
    client = MagicMock()
    client.converse.side_effect = RuntimeError("bedrock down")
    with pytest.raises(RuntimeError, match="bedrock down"):
        _runnable(client).invoke([("human", "x")])


def test_warmup_swallows_errors_and_reports_false():
    client = MagicMock()
    client.converse.side_effect = RuntimeError("cold")
    assert _runnable(client).warmup() is False


def test_warmup_true_on_success():
    client = MagicMock()
    client.converse.return_value = _converse_response(
        {"status": "no_match", "confidence": "low"}
    )
    assert _runnable(client).warmup() is True
