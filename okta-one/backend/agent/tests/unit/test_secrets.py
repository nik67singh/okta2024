import pytest

from agent_core.core.secrets import SecretsManager


@pytest.fixture(autouse=True)
def _clear_db_env(monkeypatch):
    for key in (
        "USE_LOCAL_DB",
        "ENVIRONMENT",
        "DATABASE_URI",
        "DB_SECRET_NAME",
        "DB_HOST",
        "DB_PORT",
    ):
        monkeypatch.delenv(key, raising=False)


def test_langgraph_memory_database_uri_falls_back_to_split_db_config(monkeypatch):
    monkeypatch.setenv("DATABASE_URI", ":memory:")
    monkeypatch.setenv("DB_SECRET_NAME", "db-secret")
    monkeypatch.setenv("DB_HOST", "db.internal")
    monkeypatch.setenv("DB_PORT", "5432")

    secrets = SecretsManager(region_name="us-west-2")
    monkeypatch.setattr(
        secrets,
        "get_secret",
        lambda secret_name: {
            "username": "agent",
            "password": "localdev",
            "dbname": "agent",
        },
    )

    assert secrets.get_database_credentials() == {
        "host": "db.internal",
        "port": 5432,
        "user": "agent",
        "password": "localdev",
        "dbname": "agent",
    }


def test_non_postgres_database_uri_still_raises(monkeypatch):
    monkeypatch.setenv("DATABASE_URI", "mysql://user:pass@db.internal/agent")

    with pytest.raises(EnvironmentError, match="DATABASE_URI scheme 'mysql'"):
        SecretsManager(region_name="us-west-2").get_database_credentials()