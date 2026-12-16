from unittest.mock import MagicMock

import pytest

from app.catalog import Category, CategoryCache
from app.discovery import FormClassification
from app.schema import FormField, FormSchema
from app.tools.prepare_case import ExtractedValues, PrepareCaseTools, PrepareResult

GEN = "27c78de49f331200d9011977677fcfb3"
BADGE = "f686522347898e905448f597536d43fd"
_CATS = [
    Category(id=GEN, name="General Inquiry", short_description="ask"),
    Category(id=BADGE, name="Badge Request", short_description="badge"),
]


def _catalog():
    return CategoryCache(config=MagicMock(ttl_seconds=86400), fetch_fn=lambda _c: _CATS)


class _FakeSchemaCache:
    def __init__(self, schema):
        self._schema = schema
        self.calls = []

    def get(self, form_id):
        self.calls.append(form_id)
        return self._schema


def _schema(fields):
    return FormSchema(form_id=BADGE, name="Badge Request", short_description="b", fields=fields)


def _extract(values: dict):
    r = MagicMock()
    r.invoke.return_value = ExtractedValues(values=values)
    return r


def _tools(disc_runnable, extract_runnable, schema):
    return PrepareCaseTools(
        discovery_runnable=disc_runnable,
        extraction_runnable=extract_runnable,
        catalog=_catalog(),
        schema_cache=_FakeSchemaCache(schema),
    )


def test_discovery_no_match_short_circuits():
    disc = MagicMock()
    disc.invoke.return_value = FormClassification(status="no_match", confidence="low")
    tools = _tools(disc, _extract({}), _schema([]))
    out = tools.prepare_hr_case("gibberish", user_context={})
    assert out.status == "no_match"
    assert out.suggestions


def test_discovery_ambiguous_short_circuits_to_needs_clarification():
    disc = MagicMock()
    disc.invoke.return_value = FormClassification(
        status="ambiguous", confidence="low",
        candidates=[{"form_id": GEN, "reason": "a"}, {"form_id": BADGE, "reason": "b"}],
        clarifying_question="Which one?")
    tools = _tools(disc, _extract({}), _schema([]))
    out = tools.prepare_hr_case("something", user_context={})
    assert out.status == "needs_clarification"
    assert out.clarifying_question == "Which one?"
    assert {o.form_id for o in out.options} == {GEN, BADGE}


def test_form_id_given_skips_discovery_and_fetches_schema():
    disc = MagicMock()
    fields = [FormField(name="num", type="string", mandatory=False)]
    tools = _tools(disc, _extract({}), _schema(fields))
    out = tools.prepare_hr_case("x", user_context={}, form_id=BADGE)
    disc.invoke.assert_not_called()
    assert tools._schema_cache.calls == [BADGE]
    assert out.form_id == BADGE


def test_all_required_present_ready_to_submit():
    fields = [FormField(name="num", label="Number", type="string", mandatory=True)]
    tools = _tools(MagicMock(), _extract({"num": "123"}), _schema(fields))
    out = tools.prepare_hr_case("my number is 123", user_context={}, form_id=BADGE)
    assert out.status == "ready_to_submit"
    assert out.collected_data == {"num": "123"}
    assert {"label": "Number", "value": "123"} in out.summary


def test_missing_required_returns_needs_info_with_question():
    fields = [FormField(name="num", label="Number", type="string", mandatory=True)]
    tools = _tools(MagicMock(), _extract({}), _schema(fields))
    out = tools.prepare_hr_case("hello", user_context={}, form_id=BADGE)
    assert out.status == "needs_info"
    assert [m.name for m in out.missing_fields] == ["num"]
    assert out.missing_fields[0].question


def test_collected_data_wins_over_extraction():
    fields = [FormField(name="num", type="string", mandatory=True)]
    tools = _tools(MagicMock(), _extract({"num": "FROM_MODEL"}), _schema(fields))
    out = tools.prepare_hr_case("x", user_context={}, form_id=BADGE, collected_data={"num": "FROM_USER"})
    assert out.status == "ready_to_submit"
    assert out.collected_data["num"] == "FROM_USER"


def test_invalid_value_folds_into_missing():
    fields = [FormField(name="flag", label="Flag", type="boolean", mandatory=True)]
    tools = _tools(MagicMock(), _extract({"flag": "maybe"}), _schema(fields))
    out = tools.prepare_hr_case("x", user_context={}, form_id=BADGE)
    assert out.status == "needs_info"
    assert [m.name for m in out.missing_fields] == ["flag"]


def test_masked_value_hidden_in_summary():
    fields = [FormField(name="pw", label="Password", type="string", type_sn="masked", mandatory=True)]
    tools = _tools(MagicMock(), _extract({"pw": "secret"}), _schema(fields))
    out = tools.prepare_hr_case("x", user_context={}, form_id=BADGE)
    assert out.status == "ready_to_submit"
    assert "Password" not in [s["label"] for s in out.summary]


def test_optional_field_absent_still_ready():
    fields = [FormField(name="opt", label="Opt", type="string", mandatory=False)]
    tools = _tools(MagicMock(), _extract({}), _schema(fields))
    out = tools.prepare_hr_case("x", user_context={}, form_id=BADGE)
    assert out.status == "ready_to_submit"


def test_unknown_extracted_field_dropped():
    fields = [FormField(name="num", type="string", mandatory=False)]
    tools = _tools(MagicMock(), _extract({"bogus": "x", "num": "5"}), _schema(fields))
    out = tools.prepare_hr_case("x", user_context={}, form_id=BADGE)
    assert out.collected_data == {"num": "5"}


def test_discovery_match_then_schema_end_to_end():
    # form_id None + exact-match discovery → schema fetch → ready_to_submit
    fields = [FormField(name="opt", label="Opt", type="string", mandatory=False)]
    tools = _tools(MagicMock(), _extract({}), _schema(fields))
    out = tools.prepare_hr_case("I need a Badge Request", user_context={})
    tools._discovery.invoke.assert_not_called()  # exact match skips the model
    assert tools._schema_cache.calls == [BADGE]   # discovery resolved BADGE → schema fetched
    assert out.status == "ready_to_submit"
    assert out.form_id == BADGE


def test_extract_short_circuits_when_only_binary_fields():
    # all askable fields excluded (binary) → no extraction call, no LLM
    extract = _extract({"should": "not be used"})
    fields = [FormField(name="doc", label="Doc", type="binary", mandatory=False)]
    tools = _tools(MagicMock(), extract, _schema(fields))
    out = tools.prepare_hr_case("x", user_context={}, form_id=BADGE)
    extract.invoke.assert_not_called()
    assert out.status == "ready_to_submit"


def test_optional_field_with_invalid_value_blocks_submit():
    # a non-mandatory field with a bad value still folds into needs_info (don't submit garbage)
    fields = [FormField(name="flag", label="Flag", type="boolean", mandatory=False)]
    tools = _tools(MagicMock(), _extract({"flag": "maybe"}), _schema(fields))
    out = tools.prepare_hr_case("x", user_context={}, form_id=BADGE)
    assert out.status == "needs_info"
    assert [m.name for m in out.missing_fields] == ["flag"]
