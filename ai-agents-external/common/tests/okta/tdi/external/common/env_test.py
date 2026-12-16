import json
import os
from unittest.mock import MagicMock, patch

from okta.tdi.external.common.env import Env, SecretsEnvConfig


def test_env():
    os.environ["__DB_HOST__"] = "localhost"
    Env.set_current(dict_env={"db_port": lambda : 123}, os_env={"db_host": "__DB_HOST__"})
    Env.current().print()
    assert Env.current().db_port == 123
    assert Env.current().db_host == "localhost"


def _mock_secret(data: dict):
    mock_sm = MagicMock()
    mock_sm.get_secret_value.return_value = {"SecretString": json.dumps(data)}
    return mock_sm


def test_secrets_env_resolves_key():
    with patch("okta.tdi.external.common.aws.secrets.secrets", return_value=_mock_secret({"CACHE_URI": "valkeys://host:6379"})):
        cfg = SecretsEnvConfig(
            secret_id="my-app/app-config",
            attributes_map={"cache_uri": "CACHE_URI"},
        )
        assert cfg.cache_uri == "valkeys://host:6379"


def test_secrets_env_falls_back_to_default():
    with patch("okta.tdi.external.common.aws.secrets.secrets", return_value=_mock_secret({})):
        cfg = SecretsEnvConfig(
            secret_id="my-app/app-config",
            attributes_map={"cache_uri": "CACHE_URI"},
            default_config=None,
        )
        assert cfg.cache_uri is None


def test_secrets_env_warns_on_failure():
    mock_sm = MagicMock()
    mock_sm.get_secret_value.side_effect = Exception("network error")
    with patch("okta.tdi.external.common.aws.secrets.secrets", return_value=mock_sm):
        cfg = SecretsEnvConfig(
            secret_id="my-app/app-config",
            attributes_map={"cache_uri": "CACHE_URI"},
        )
        assert cfg.cache_uri is None


def test_secrets_env_highest_precedence():
    os.environ["__CACHE_URI__"] = "valkeys://os-env:6379"
    with patch("okta.tdi.external.common.aws.secrets.secrets", return_value=_mock_secret({"CACHE_URI": "valkeys://secret:6379"})):
        Env.set_current(
            os_env={"cache_uri": "__CACHE_URI__"},
            secrets_env={
                "secrets_name": "my-app/app-config",
                "parameters": {"cache_uri": "CACHE_URI"},
            },
        )
        assert Env.current().cache_uri == "valkeys://secret:6379"
    del os.environ["__CACHE_URI__"]


def test_print_lazy_vars():
    resolved = [False]
    should_raise = True

    def lazy_var():
        if should_raise:
            raise Exception()
        resolved[0] = True
        return resolved[0]

    Env.set_current(dict_env={"var": lazy_var})
    Env.current().print()

    should_raise = False

    assert not resolved[0]
    assert Env.current().var
    assert resolved[0]
