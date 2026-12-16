from unittest.mock import MagicMock, patch

import pytest

from app.auth.config import CatalogConfig
from app.catalog import Category, fetch_categories

CFG = CatalogConfig(
    base_url="https://oktadev.service-now.com",
    username="svc",
    password="pw",
    ttl_seconds=86400,
)

_PAYLOAD = {
    "result": {
        "items": [
            {"id": "abc", "name": "General Inquiry", "short_description": "ask", "description": None},
            {"id": "def", "name": "Badge Request", "short_description": None, "description": "x"},
        ]
    }
}


def _resp(status=200, json_data=None):
    r = MagicMock()
    r.status_code = status
    r.json.return_value = json_data if json_data is not None else _PAYLOAD
    r.text = "error body"
    return r


@patch("app.catalog.requests.get")
def test_fetch_categories_parses_items(mock_get):
    mock_get.return_value = _resp()
    cats = fetch_categories(CFG)
    assert [c.id for c in cats] == ["abc", "def"]
    assert cats[0].name == "General Inquiry"
    assert cats[1].short_description is None


@patch("app.catalog.requests.get")
def test_fetch_categories_uses_basic_auth_and_url(mock_get):
    mock_get.return_value = _resp()
    fetch_categories(CFG)
    kwargs = mock_get.call_args.kwargs
    assert kwargs["url"] == (
        "https://oktadev.service-now.com/api/x_okta2_okta_cat_0/hr_catalog/items"
    )
    assert kwargs["auth"] == ("svc", "pw")


@patch("app.catalog.requests.get")
def test_fetch_categories_raises_on_non_2xx(mock_get):
    mock_get.return_value = _resp(status=401)
    with pytest.raises(Exception, match="401"):
        fetch_categories(CFG)


@patch("app.catalog.requests.get")
def test_fetch_categories_raises_on_malformed_payload(mock_get):
    mock_get.return_value = _resp(json_data={"unexpected": True})
    with pytest.raises(Exception):
        fetch_categories(CFG)


@patch("app.catalog.requests.get")
def test_fetch_categories_raises_on_item_missing_required_field(mock_get):
    # An item present in result.items but missing a required field (id) raises
    # (currently a raw KeyError/ValidationError from parsing — documents behavior).
    mock_get.return_value = _resp(
        json_data={"result": {"items": [{"name": "No Id", "short_description": None}]}}
    )
    with pytest.raises(Exception):
        fetch_categories(CFG)


# ── Task 3: CategoryCache ──────────────────────────────────────────────────

from app.catalog import CategoryCache


def _cats(*ids):
    return [Category(id=i, name=i.upper(), short_description=None) for i in ids]


def test_cache_init_does_not_call_fetch():
    # Construction must be non-blocking; fetch happens lazily on first access.
    fetch = MagicMock(side_effect=Exception("should not be called"))
    CategoryCache(CFG, fetch_fn=fetch)  # must not raise
    fetch.assert_not_called()


def test_cache_raises_on_first_access_when_fetch_fails():
    fetch = MagicMock(side_effect=Exception("endpoint down"))
    cache = CategoryCache(CFG, fetch_fn=fetch)
    with pytest.raises(Exception, match="endpoint down"):
        cache.get()


def test_cache_serves_fetched_categories_and_id_map():
    fetch = MagicMock(return_value=_cats("abc", "def"))
    cache = CategoryCache(CFG, fetch_fn=fetch)
    assert [c.id for c in cache.get()] == ["abc", "def"]
    assert cache.by_id()["abc"].name == "ABC"
    assert fetch.call_count == 1  # served from cache, no re-fetch


def test_cache_refreshes_after_ttl_expiry(monkeypatch):
    clock = {"t": 1000.0}
    monkeypatch.setattr("app.catalog.time.monotonic", lambda: clock["t"])
    fetch = MagicMock(side_effect=[_cats("abc"), _cats("abc", "def")])
    cfg = CatalogConfig(base_url=CFG.base_url, username="u", password="p", ttl_seconds=100)
    cache = CategoryCache(cfg, fetch_fn=fetch)
    assert [c.id for c in cache.get()] == ["abc"]
    clock["t"] = 1101.0  # advance past TTL
    assert [c.id for c in cache.get()] == ["abc", "def"]
    assert fetch.call_count == 2


def test_cache_keeps_last_good_on_failed_refresh(monkeypatch):
    clock = {"t": 1000.0}
    monkeypatch.setattr("app.catalog.time.monotonic", lambda: clock["t"])
    fetch = MagicMock(side_effect=[_cats("abc"), Exception("refresh failed")])
    cfg = CatalogConfig(base_url=CFG.base_url, username="u", password="p", ttl_seconds=100)
    cache = CategoryCache(cfg, fetch_fn=fetch)
    assert [c.id for c in cache.get()] == ["abc"]
    clock["t"] = 2000.0  # force expiry; refresh will raise
    assert [c.id for c in cache.get()] == ["abc"]  # last-good copy still served
    assert fetch.call_count == 2


class _FakeStore:
    def __init__(self, get_returns=None):
        self._get_returns = get_returns
        self.set_calls = []
        self.get_calls = 0

    def get(self, key, deserialize):
        self.get_calls += 1
        return self._get_returns

    def set(self, key, value, serialize, ttl=None):
        self.set_calls.append(value)


def test_cache_reads_from_l2_before_api():
    store = _FakeStore(get_returns=_cats("v1"))
    api = MagicMock(side_effect=Exception("API should not be called on L2 hit"))
    cache = CategoryCache(CFG, fetch_fn=api, l2_store=store)
    assert [c.id for c in cache.get()] == ["v1"]
    assert store.get_calls == 1
    api.assert_not_called()


def test_cache_falls_back_to_api_on_l2_miss_and_writes_back():
    store = _FakeStore(get_returns=None)
    api = MagicMock(return_value=_cats("a1"))
    cache = CategoryCache(CFG, fetch_fn=api, l2_store=store)
    assert [c.id for c in cache.get()] == ["a1"]
    api.assert_called_once()
    assert len(store.set_calls) == 1
    assert [c.id for c in store.set_calls[0]] == ["a1"]


def test_cache_pure_in_memory_when_no_store():
    api = MagicMock(return_value=_cats("a1"))
    cache = CategoryCache(CFG, fetch_fn=api)  # l2_store defaults to None
    assert [c.id for c in cache.get()] == ["a1"]
    api.assert_called_once()


def test_cache_uses_configured_l2_key():
    store = _FakeStore(get_returns=None)
    store.get_keys = []
    # capture the key passed to get/set by extending the fake
    orig_get, orig_set = store.get, store.set
    seen = {"get": None, "set": None}

    def cap_get(key, deserialize):
        seen["get"] = key
        return orig_get(key, deserialize)

    def cap_set(key, value, serialize, ttl=None):
        seen["set"] = key
        return orig_set(key, value, serialize, ttl)

    store.get, store.set = cap_get, cap_set
    api = MagicMock(return_value=_cats("a1"))
    cache = CategoryCache(CFG, fetch_fn=api, l2_store=store, l2_key="custom:catalog")
    cache.get()  # trigger lazy load
    assert seen["get"] == "custom:catalog"
    assert seen["set"] == "custom:catalog"
