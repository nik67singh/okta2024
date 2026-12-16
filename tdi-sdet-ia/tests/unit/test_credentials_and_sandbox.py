"""Credentials loader (never writes os.environ) and sandbox awareness."""

import json
import os
from unittest.mock import MagicMock, patch

import pytest

from tdi_ai_testing import sandbox
from tdi_ai_testing.aws import credentials as cr


def _client(secret: dict):
    client = MagicMock()
    client.get_secret_value.return_value = {"SecretString": json.dumps(secret)}
    return client


def test_project_secret_name():
    assert cr.project_secret_name("Okta_One", "uat") == "Okta_One_UAT_Credentials"
    assert cr.project_secret_name("Okta_One_Studio", "dev") == "Okta_One_Studio_DEV_Credentials"


def test_returns_only_requested_keys_and_leaves_environ_alone(monkeypatch):
    monkeypatch.setenv("BASE_URL", "https://keep-me")
    before = dict(os.environ)
    secret = {"TEST_USER_EMAIL": "u@x", "TEST_USER_PASSWORD": "p", "BASE_URL": "https://from-secret", "OTHER": "z"}
    got = cr.load_test_credentials("Okta_One_UAT_Credentials", client=_client(secret))
    assert got == {"TEST_USER_EMAIL": "u@x", "TEST_USER_PASSWORD": "p"}
    assert dict(os.environ) == before


def test_missing_or_empty_keys():
    with pytest.raises(cr.CredentialsUnavailable, match="no value for: TEST_USER_PASSWORD"):
        cr.load_test_credentials("S", client=_client({"TEST_USER_EMAIL": "u", "TEST_USER_PASSWORD": ""}))


def test_aws_errors_become_a_hint_without_values(monkeypatch):
    monkeypatch.delenv("SBX0", raising=False)
    client = MagicMock()
    client.get_secret_value.side_effect = RuntimeError("Token has expired")
    with pytest.raises(cr.CredentialsUnavailable, match=r"aws sso login --profile okta-bt-ia-devprod-cicd"):
        cr.load_test_credentials("S", client=client)
    monkeypatch.setenv("SBX0", "1")
    with pytest.raises(cr.CredentialsUnavailable, match=r"sbx0 --extends e2e claude"):
        cr.load_test_credentials("S", client=client)


def test_non_json_secret():
    client = MagicMock()
    client.get_secret_value.return_value = {"SecretString": "not json"}
    with pytest.raises(cr.CredentialsUnavailable, match="not a JSON object"):
        cr.load_test_credentials("S", client=client)


def test_sandbox_client_uses_the_nono_route_placeholder_keys_and_no_profile(monkeypatch):
    monkeypatch.setenv("SBX0", "1")
    monkeypatch.setenv("AWS_SM_USW2_BASE_URL", "http://127.0.0.1:41234/aws_sm_usw2")
    monkeypatch.delenv("TDI_SECRETS_ENDPOINT_ENV", raising=False)
    monkeypatch.setenv("AWS_PROFILE", "okta-bt-ia-devprod-cicd")
    monkeypatch.delenv("AWS_REGION", raising=False)
    monkeypatch.delenv("AWS_DEFAULT_REGION", raising=False)
    with patch.object(cr.boto3, "client") as client_fn, patch.object(cr.boto3, "Session") as session_fn:
        cr.secrets_client()
    session_fn.assert_not_called()
    kwargs = client_fn.call_args.kwargs
    assert kwargs["aws_access_key_id"] == kwargs["aws_secret_access_key"] == sandbox.SANDBOX_AWS_PLACEHOLDER
    assert kwargs["region_name"] == "us-west-2"
    assert kwargs["endpoint_url"] == "http://127.0.0.1:41234/aws_sm_usw2"


def test_sandbox_without_the_e2e_route_explains_how_to_fix(monkeypatch):
    monkeypatch.setenv("SBX0", "1")
    monkeypatch.delenv("AWS_SM_USW2_BASE_URL", raising=False)
    monkeypatch.setenv("TDI_SECRETS_ENDPOINT_ENV", "MY_ROUTE_URL")
    with pytest.raises(cr.CredentialsUnavailable, match=r"MY_ROUTE_URL is not set.*sbx0 --extends e2e claude"):
        cr.load_test_credentials("S")


def test_host_client_prefers_the_sso_profile_variable(monkeypatch):
    monkeypatch.delenv("SBX0", raising=False)
    monkeypatch.setenv("AwsSSOProfileName", "sso-profile")
    monkeypatch.setenv("AWS_PROFILE", "other")
    monkeypatch.setenv("AWS_REGION", "eu-west-1")
    with patch.object(cr.boto3, "Session") as session_fn:
        cr.secrets_client()
    session_fn.assert_called_once_with(profile_name="sso-profile")
    session_fn.return_value.client.assert_called_once_with("secretsmanager", region_name="eu-west-1")


def test_sandbox_detection_and_chromium_args(monkeypatch):
    monkeypatch.delenv("SBX0", raising=False)
    assert sandbox.in_sandbox() is False and sandbox.chromium_launch_args() == []
    monkeypatch.setenv("SBX0", "1")
    assert sandbox.in_sandbox() is True and sandbox.chromium_launch_args() == ["--no-sandbox"]
