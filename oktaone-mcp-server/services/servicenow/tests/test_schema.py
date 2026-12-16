from unittest.mock import MagicMock, patch

import pytest

from app.auth.config import CatalogConfig
from app.schema import FormField, FormSchema, fetch_form_schema

CFG = CatalogConfig(base_url="https://x.service-now.com", username="u", password="p")

_ITEM = {
    "result": {
        "item": {
            "sys_id": "F1",
            "name": "401k Form",
            "short_description": "sd",
            "description": "<p>desc</p>",
            "variables": [
                {"name": "has_401k", "label": "Has 401k?", "type": "boolean", "mandatory": True, "order": 0.0, "type_sn": "8"},
                {"name": "subject_person", "label": "Full Name", "type": "reference", "mandatory": False, "order": 100.0, "reference": "sys_user", "type_sn": "8"},
                {"name": "sep", "label": None, "type": "void", "mandatory": False, "order": 250.0, "type_sn": "11"},
                {"name": "amount", "label": "Amount", "type": "string", "mandatory": False, "order": 300.0, "type_sn": "6"},
            ],
        }
    }
}


def _resp(status=200, data=None):
    r = MagicMock()
    r.status_code = status
    r.json.return_value = data if data is not None else _ITEM
    r.text = "err"
    return r


@patch("app.schema.requests.get")
def test_fetch_parses_and_drops_void(mock_get):
    mock_get.return_value = _resp()
    schema = fetch_form_schema(CFG, "F1")
    assert schema.form_id == "F1"
    assert schema.name == "401k Form"
    names = [f.name for f in schema.fields]
    assert "sep" not in names
    assert names == ["has_401k", "subject_person", "amount"]


@patch("app.schema.requests.get")
def test_fetch_captures_type_metadata(mock_get):
    mock_get.return_value = _resp()
    schema = fetch_form_schema(CFG, "F1")
    ref = next(f for f in schema.fields if f.name == "subject_person")
    assert ref.type == "reference"
    assert ref.reference == "sys_user"
    boolf = next(f for f in schema.fields if f.name == "has_401k")
    assert boolf.mandatory is True


@patch("app.schema.requests.get")
def test_fetch_uses_form_id_url_and_auth(mock_get):
    mock_get.return_value = _resp()
    fetch_form_schema(CFG, "F1")
    kwargs = mock_get.call_args.kwargs
    assert kwargs["url"] == "https://x.service-now.com/api/x_okta2_okta_cat_0/hr_catalog/items/F1"
    assert kwargs["auth"] == ("u", "p")


@patch("app.schema.requests.get")
def test_fetch_raises_on_non_2xx(mock_get):
    mock_get.return_value = _resp(status=404)
    with pytest.raises(Exception, match="404"):
        fetch_form_schema(CFG, "F1")


@patch("app.schema.requests.get")
def test_fetch_raises_on_malformed(mock_get):
    mock_get.return_value = _resp(data={"result": {}})
    with pytest.raises(Exception):
        fetch_form_schema(CFG, "F1")


from app.schema import validate_fields, is_masked

def _f(name, type_, **kw):
    return FormField(name=name, type=type_, **kw)


def test_boolean_accepts_variants():
    fields = [_f("b", "boolean")]
    for raw, expected in [("yes", True), ("No", False), ("true", True), ("0", False), ("1", True)]:
        norm, invalid = validate_fields(fields, {"b": raw})
        assert invalid == [] and norm["b"] is expected


def test_boolean_invalid():
    norm, invalid = validate_fields([_f("b", "boolean")], {"b": "maybe"})
    assert "b" in invalid and "b" not in norm


def test_number_valid_and_invalid():
    norm, invalid = validate_fields([_f("n", "number")], {"n": "42"})
    assert norm["n"] == 42 and invalid == []
    norm, invalid = validate_fields([_f("n", "number")], {"n": "abc"})
    assert "n" in invalid


def test_date_normalizes_iso_passthrough():
    norm, invalid = validate_fields([_f("d", "date")], {"d": "2026-06-09"})
    assert norm["d"] == "2026-06-09" and invalid == []


def test_date_invalid():
    norm, invalid = validate_fields([_f("d", "date")], {"d": "not a date"})
    assert "d" in invalid


def test_string_trimmed_nonempty():
    norm, invalid = validate_fields([_f("s", "string")], {"s": "  hi  "})
    assert norm["s"] == "hi"
    norm, invalid = validate_fields([_f("s", "string")], {"s": "   "})
    assert "s" in invalid


def test_enum_accepted_without_options_check():
    norm, invalid = validate_fields([_f("e", "enum")], {"e": "Whatever"})
    assert norm["e"] == "Whatever" and invalid == []


def test_reference_accepted_as_is():
    norm, invalid = validate_fields([_f("r", "reference")], {"r": "john@x.com"})
    assert norm["r"] == "john@x.com" and invalid == []


def test_array_splits_csv_string():
    norm, invalid = validate_fields([_f("a", "array")], {"a": "x, y"})
    assert norm["a"] == ["x", "y"] and invalid == []


def test_unknown_field_value_ignored():
    norm, invalid = validate_fields([_f("s", "string")], {"nope": "x"})
    assert "nope" not in norm and invalid == []


def test_value_absent_is_not_invalid():
    norm, invalid = validate_fields([_f("s", "string", mandatory=True)], {})
    assert norm == {} and invalid == []


def test_is_masked_detects_masked_sn_type():
    assert is_masked(_f("pw", "string", type_sn="masked")) is True
    assert is_masked(_f("s", "string", type_sn="6")) is False


from app.schema import FormSchemaCache


class _FakeStore:
    def __init__(self, get_returns=None):
        self._get = get_returns
        self.set_keys = []
        self.get_keys = []

    def get(self, key, deserialize):
        self.get_keys.append(key)
        return self._get

    def set(self, key, value, serialize, ttl=None):
        self.set_keys.append(key)


def _schema(fid="F1"):
    return FormSchema(form_id=fid, name="N", short_description=None,
                      fields=[FormField(name="s", type="string")])


def test_schema_cache_l1_hit_no_refetch():
    fetch = MagicMock(return_value=_schema())
    cache = FormSchemaCache(CFG, ttl_seconds=100, fetch_fn=fetch)
    a = cache.get("F1"); b = cache.get("F1")
    assert a.form_id == b.form_id == "F1"
    assert fetch.call_count == 1


def test_schema_cache_reads_l2_before_api():
    store = _FakeStore(get_returns=_schema("F2"))
    fetch = MagicMock(side_effect=Exception("API must not be called"))
    cache = FormSchemaCache(CFG, ttl_seconds=100, fetch_fn=fetch, l2_store=store)
    out = cache.get("F2")
    assert out.form_id == "F2"
    assert store.get_keys == ["servicenow:hr_form_schema:F2"]
    fetch.assert_not_called()


def test_schema_cache_l2_miss_fetches_and_writes_back():
    store = _FakeStore(get_returns=None)
    fetch = MagicMock(return_value=_schema("F3"))
    cache = FormSchemaCache(CFG, ttl_seconds=100, fetch_fn=fetch, l2_store=store)
    out = cache.get("F3")
    assert out.form_id == "F3"
    fetch.assert_called_once_with(CFG, "F3")
    assert store.set_keys == ["servicenow:hr_form_schema:F3"]


def test_schema_cache_per_form_keys():
    fetch = MagicMock(side_effect=[_schema("A"), _schema("B")])
    cache = FormSchemaCache(CFG, ttl_seconds=100, fetch_fn=fetch)
    assert cache.get("A").form_id == "A"
    assert cache.get("B").form_id == "B"
    assert fetch.call_count == 2


# ── Added: non-string coercion inputs, datetime, TTL expiry, sys_id fallback ──

def test_coerce_handles_non_string_inputs():
    # number from int/float, array from list, string/enum from non-str — must not crash
    norm, invalid = validate_fields([_f("n", "number")], {"n": 42})
    assert norm["n"] == 42 and invalid == []
    norm, invalid = validate_fields([_f("n", "number")], {"n": 42.0})
    assert norm["n"] == 42 and invalid == []
    norm, invalid = validate_fields([_f("a", "array")], {"a": ["x", " y "]})
    assert norm["a"] == ["x", "y"] and invalid == []


def test_array_from_none_is_invalid():
    norm, invalid = validate_fields([_f("a", "array")], {"a": None})
    assert "a" in invalid and "a" not in norm


def test_enum_empty_list_rejected():
    norm, invalid = validate_fields([_f("e", "enum")], {"e": []})
    assert "e" in invalid


def test_datetime_normalizes_both_formats():
    norm, invalid = validate_fields([_f("dt", "datetime")], {"dt": "2026-06-09T09:00:00"})
    assert norm["dt"] == "2026-06-09T09:00:00" and invalid == []
    norm, invalid = validate_fields([_f("dt", "datetime")], {"dt": "2026-06-09 09:00:00"})
    assert norm["dt"] == "2026-06-09T09:00:00" and invalid == []
    norm, invalid = validate_fields([_f("dt", "datetime")], {"dt": "tomorrow"})
    assert "dt" in invalid


def test_schema_cache_refetches_after_ttl_expiry(monkeypatch):
    clock = {"t": 1000.0}
    monkeypatch.setattr("app.schema.time.monotonic", lambda: clock["t"])
    fetch = MagicMock(side_effect=[_schema("F1"), _schema("F1")])
    cache = FormSchemaCache(CFG, ttl_seconds=100, fetch_fn=fetch)
    cache.get("F1")
    clock["t"] = 1101.0  # past TTL
    cache.get("F1")
    assert fetch.call_count == 2


@patch("app.schema.requests.get")
def test_fetch_falls_back_to_form_id_when_sys_id_absent(mock_get):
    data = {"result": {"item": {"name": "N", "variables": []}}}  # no sys_id
    mock_get.return_value = _resp(data=data)
    schema = fetch_form_schema(CFG, "F-FALLBACK")
    assert schema.form_id == "F-FALLBACK"
