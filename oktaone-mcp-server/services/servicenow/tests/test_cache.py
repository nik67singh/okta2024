import json
from unittest.mock import MagicMock

from app.auth.config import ValkeyConfig
from app.cache import ValkeyStore

CFG = ValkeyConfig(url="redis://x:6379/0", ttl_seconds=99)


def _store(client):
    return ValkeyStore(CFG, client=client)


def test_get_returns_deserialized_on_hit():
    client = MagicMock()
    client.get.return_value = '{"a": 1}'
    out = _store(client).get("k", lambda raw: json.loads(raw))
    client.get.assert_called_once_with("k")
    assert out == {"a": 1}


def test_get_returns_none_on_miss():
    client = MagicMock()
    client.get.return_value = None
    assert _store(client).get("k", lambda raw: json.loads(raw)) is None


def test_get_returns_none_and_swallows_error():
    client = MagicMock()
    client.get.side_effect = Exception("conn refused")
    assert _store(client).get("k", lambda raw: json.loads(raw)) is None


def test_get_returns_none_on_deserialize_error():
    client = MagicMock()
    client.get.return_value = "{bad"
    assert _store(client).get("k", lambda raw: json.loads(raw)) is None


def test_set_writes_serialized_with_ttl():
    client = MagicMock()
    _store(client).set("k", {"a": 1}, lambda obj: json.dumps(obj))
    args, kwargs = client.set.call_args
    assert args[0] == "k"
    assert json.loads(args[1]) == {"a": 1}
    assert kwargs.get("ex") == 99


def test_set_with_explicit_ttl_override():
    client = MagicMock()
    _store(client).set("k", {"a": 1}, lambda obj: json.dumps(obj), ttl=10)
    assert client.set.call_args.kwargs.get("ex") == 10


def test_set_swallows_error():
    client = MagicMock()
    client.set.side_effect = Exception("down")
    _store(client).set("k", {"a": 1}, lambda obj: json.dumps(obj))  # no raise


def test_get_returns_value_when_raw_is_empty_string():
    # `if not raw:` would treat "" as a miss; `if raw is None:` correctly returns it
    client = MagicMock()
    client.get.return_value = ""
    result = _store(client).get("k", lambda raw: raw)
    assert result == ""


def test_build_client_url_branch_passes_ssl_flag():
    # When VALKEY_URL is set, ssl= must still be forwarded so callers using
    # a non-TLS scheme + VALKEY_SSL=true get TLS instead of silently dropping it.
    from unittest.mock import patch, MagicMock
    from app.cache import _build_client
    from app.auth.config import ValkeyConfig

    mock_client = MagicMock()
    with patch("valkey.Valkey.from_url", return_value=mock_client) as mock_from_url:
        cfg = ValkeyConfig(url="redis://cache:6379/0", ssl=True)
        _build_client(cfg)
        mock_from_url.assert_called_once()
        _, kwargs = mock_from_url.call_args
        assert kwargs.get("ssl") is True
