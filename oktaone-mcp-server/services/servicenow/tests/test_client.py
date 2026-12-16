import os
import pytest
from unittest.mock import MagicMock, patch
from app.auth.config import ServerConfig
from app.auth.manager import AuthManager
from app.services import ServiceNowClient
from app.utils.config import load_config


def make_client():
    # Build a real config via load_config() so model id / region come from
    # env vars (or their hard-coded fallbacks in load_config), not duplicated here.
    os.environ.setdefault("SN_INSTANCE", "dev12345")
    os.environ.setdefault("SN_CATALOG_USER", "svc")
    os.environ.setdefault("SN_CATALOG_PASSWORD", "pw")
    loaded = load_config()
    config = ServerConfig(instance="dev12345", bedrock=loaded.bedrock, catalog=loaded.catalog)
    auth = MagicMock(spec=AuthManager)
    auth.get_headers.return_value = {
        "Content-Type": "application/json",
        "Accept": "application/json",
        "Authorization": "Bearer test_sn_token",
    }
    return ServiceNowClient(config, auth)


def mock_response(status_code=200, json_data=None):
    response = MagicMock()
    response.status_code = status_code
    response.json.return_value = json_data or {}
    response.text = str(json_data or {})
    response.content = b"content"
    return response


def test_create_record_posts_to_table_url():
    client = make_client()
    payload = {"short_description": "Test"}
    expected_result = {"result": {"sys_id": "abc123", "number": "INC001"}}

    with patch("requests.post", return_value=mock_response(201, expected_result)) as mock_post:
        result = client.create_record("incident", payload)

    mock_post.assert_called_once()
    call_url = mock_post.call_args[1]["url"]
    assert "dev12345.service-now.com/api/now/table/incident" in call_url
    assert result == expected_result


def test_update_record_patches_correct_url():
    client = make_client()
    with patch("requests.patch", return_value=mock_response(200, {"result": {}})) as mock_patch:
        client.update_record("incident", "abc123", {"comments": "hello"})

    call_url = mock_patch.call_args[1]["url"]
    assert "incident/abc123" in call_url


def test_retrieve_records_gets_table_url():
    client = make_client()
    expected = {"result": [{"number": "INC001"}]}

    with patch("requests.get", return_value=mock_response(200, expected)) as mock_get:
        result = client.retrieve_records("incident", {"sysparm_query": "number=INC001"})

    mock_get.assert_called_once()
    assert result == expected


def test_non_2xx_raises_exception():
    client = make_client()
    with patch("requests.post", return_value=mock_response(403, {"error": "Forbidden"})):
        with pytest.raises(Exception, match="403"):
            client.create_record("incident", {})


def test_submit_record_producer_posts_to_catalog_url():
    client = make_client()
    expected = {"result": {"number": "HRC0001234", "sys_id": "rec1", "table": "sn_hr_core_case"}}

    with patch("requests.post", return_value=mock_response(200, expected)) as mock_post:
        result = client.submit_record_producer("item123", {"description": "test"})

    mock_post.assert_called_once()
    call_url = mock_post.call_args[1]["url"]
    assert (
        call_url
        == "https://dev12345.service-now.com/api/sn_sc/servicecatalog/items/item123/submit_producer"
    )
    assert mock_post.call_args[1]["json"] == {"variables": {"description": "test"}}
    assert result == expected


def test_get_uses_custom_url():
    client = make_client()
    custom_url = "https://dev12345.service-now.com/api/sn_sc/items/123/order_now"
    with patch("requests.get", return_value=mock_response(200, {"result": {}})) as mock_get:
        client.get(custom_url)

    assert mock_get.call_args[1]["url"] == custom_url
