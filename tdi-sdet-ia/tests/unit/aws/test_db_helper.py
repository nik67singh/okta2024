"""
Unit tests for DBContext (db_helper.py).

All AWS and SQLAlchemy calls are mocked — no real database or credentials required.
"""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest

from tdi_ai_testing.aws.db_helper import DBContext, _mask, _resolve_fields_from_secret


@pytest.fixture(autouse=True)
def isolate_db_configuration(monkeypatch):
    """Keep constructors independent of local dotenv, DB settings, and AWS access."""
    for name in (
        "DB_SECRET_NAME", "DB_HOST", "DB_PORT", "DB_NAME", "DB_USER",
        "DB_PASSWORD", "DB_DRIVER", "Region", "AWS_REGION", "AWS_DEFAULT_REGION",
        "AwsSSOProfileName", "AWS_PROFILE", "AWS_DEFAULT_PROFILE",
    ):
        monkeypatch.delenv(name, raising=False)

    with patch("tdi_ai_testing.aws.db_helper.load_dotenv", return_value=False), patch(
        "tdi_ai_testing.aws.db_helper._resolve_fields_from_secret",
        side_effect=AssertionError("Unexpected DB secret lookup"),
    ) as blocked_resolver, patch(
        "tdi_ai_testing.aws.db_helper.boto3.Session",
        side_effect=AssertionError("Unexpected AWS session"),
    ) as blocked_session, patch(
        "tdi_ai_testing.aws.db_helper.boto3.client",
        side_effect=AssertionError("Unexpected AWS client"),
    ) as blocked_client:
        yield
        # Secret-specific tests explicitly replace the resolver or boto3 mock.
        # Teardown assertions also catch exceptions swallowed by application code.
        blocked_resolver.assert_not_called()
        blocked_session.assert_not_called()
        blocked_client.assert_not_called()


# ---------------------------------------------------------------------------
# _mask helper
# ---------------------------------------------------------------------------

class TestMask:
    def test_masks_normal_string(self):
        assert _mask("secret123") == "se****"

    def test_masks_short_string(self):
        assert _mask("ab") == "ab****"

    def test_empty_string(self):
        assert _mask("") == "(empty)"


# ---------------------------------------------------------------------------
# _resolve_fields_from_secret
# ---------------------------------------------------------------------------

class TestResolveFieldsFromSecret:
    def _make_mock_client(self, secret_string: str) -> MagicMock:
        mock_client = MagicMock()
        mock_client.get_secret_value.return_value = {"SecretString": secret_string}
        return mock_client

    @patch("tdi_ai_testing.aws.db_helper.boto3.Session")
    def test_resolves_all_fields_from_full_secret(self, mock_session_cls):
        mock_session = MagicMock()
        mock_session_cls.return_value = mock_session
        mock_session.client.return_value = self._make_mock_client(
            '{"host": "rds.example.com", "port": 5432, "dbname": "mydb", '
            '"username": "admin", "password": "s3cr3t"}'
        )

        result = _resolve_fields_from_secret("my-secret", "us-west-2", None)

        mock_session_cls.assert_called_once_with(region_name="us-west-2")
        mock_session.client.assert_called_once_with("secretsmanager")
        mock_session.client.return_value.get_secret_value.assert_called_once_with(
            SecretId="my-secret"
        )
        assert result["host"] == "rds.example.com"
        assert result["port"] == 5432
        assert result["dbname"] == "mydb"
        assert result["username"] == "admin"
        assert result["password"] == "s3cr3t"

    @patch("tdi_ai_testing.aws.db_helper.boto3.Session")
    def test_resolves_password_only_secret(self, mock_session_cls):
        mock_session = MagicMock()
        mock_session_cls.return_value = mock_session
        mock_session.client.return_value = self._make_mock_client('{"password": "secret123"}')

        result = _resolve_fields_from_secret("my-secret", "us-west-2", None)
        assert result["password"] == "secret123"
        assert "host" not in result

    @patch("tdi_ai_testing.aws.db_helper.boto3.Session")
    def test_resolves_plain_text_secret_as_password(self, mock_session_cls):
        mock_session = MagicMock()
        mock_session_cls.return_value = mock_session
        mock_session.client.return_value = self._make_mock_client("plainpassword")

        result = _resolve_fields_from_secret("my-secret", "us-west-2", None)
        assert result == {"password": "plainpassword"}

    @patch("tdi_ai_testing.aws.db_helper.boto3.Session")
    def test_raises_when_password_key_missing(self, mock_session_cls):
        mock_session = MagicMock()
        mock_session_cls.return_value = mock_session
        mock_session.client.return_value = self._make_mock_client('{"other_key": "value"}')

        with pytest.raises(ValueError, match="password"):
            _resolve_fields_from_secret("my-secret", "us-west-2", None)

    @patch("tdi_ai_testing.aws.db_helper.boto3.Session")
    def test_port_coerced_to_int(self, mock_session_cls):
        mock_session = MagicMock()
        mock_session_cls.return_value = mock_session
        mock_session.client.return_value = self._make_mock_client(
            '{"host": "h", "port": "5433", "password": "pw"}'
        )

        result = _resolve_fields_from_secret("my-secret", "us-west-2", None)
        assert result["port"] == 5433
        assert isinstance(result["port"], int)

    @patch("tdi_ai_testing.aws.db_helper.boto3.Session")
    def test_uses_profile_when_provided(self, mock_session_cls):
        mock_session = MagicMock()
        mock_session_cls.return_value = mock_session
        mock_session.client.return_value = self._make_mock_client('{"password": "pw"}')

        _resolve_fields_from_secret("my-secret", "us-west-2", "my-profile")

        mock_session_cls.assert_called_once_with(
            profile_name="my-profile", region_name="us-west-2"
        )


# ---------------------------------------------------------------------------
# DBContext — shared fixture
# ---------------------------------------------------------------------------

def _make_db_context(extra_overrides: dict | None = None) -> DBContext:
    """Build a mocked-engine context with DB_SECRET_NAME cleared by the fixture.

    A password override alone does not bypass a configured secret lookup.
    """
    overrides = {"DB_PASSWORD": "test-password", **(extra_overrides or {})}
    with patch("tdi_ai_testing.aws.db_helper.create_engine") as mock_create_engine:
        mock_engine = MagicMock()
        mock_create_engine.return_value = mock_engine
        ctx = DBContext(overrides=overrides)
        ctx._engine = mock_engine
    return ctx


# ---------------------------------------------------------------------------
# DBContext — context manager behaviour
# ---------------------------------------------------------------------------

class TestDBContextManager:
    def _make_context(self):
        return _make_db_context()

    def test_enter_returns_self(self):
        ctx = self._make_context()
        mock_conn = MagicMock()
        ctx._engine.connect.return_value = mock_conn
        result = ctx.__enter__()
        assert result is ctx

    def test_exit_commits_on_success(self):
        ctx = self._make_context()
        mock_conn = MagicMock()
        ctx._engine.connect.return_value = mock_conn
        ctx.__enter__()
        ctx.__exit__(None, None, None)
        mock_conn.commit.assert_called_once()
        mock_conn.close.assert_called_once()

    def test_exit_rolls_back_on_exception(self):
        ctx = self._make_context()
        mock_conn = MagicMock()
        ctx._engine.connect.return_value = mock_conn
        ctx.__enter__()
        ctx.__exit__(ValueError, ValueError("boom"), None)
        mock_conn.rollback.assert_called_once()
        mock_conn.close.assert_called_once()

    def test_connection_none_after_exit(self):
        ctx = self._make_context()
        mock_conn = MagicMock()
        ctx._engine.connect.return_value = mock_conn
        with ctx:
            pass
        assert ctx._conn is None

    def test_raises_if_used_outside_context_manager(self):
        ctx = self._make_context()
        with pytest.raises(RuntimeError, match="context manager"):
            ctx.fetch_one("SELECT 1")


# ---------------------------------------------------------------------------
# DBContext — fetch_one
# ---------------------------------------------------------------------------

class TestFetchOne:
    def _ctx_with_result(self, row_data: dict | None):
        ctx = _make_db_context()
        mock_conn = MagicMock()
        ctx._engine.connect.return_value = mock_conn

        mock_result = MagicMock()
        mock_mappings = MagicMock()
        if row_data is not None:
            mock_mappings.fetchone.return_value = row_data
        else:
            mock_mappings.fetchone.return_value = None
        mock_result.mappings.return_value = mock_mappings
        mock_conn.execute.return_value = mock_result
        return ctx, mock_conn

    def test_returns_dict_when_row_found(self):
        ctx, _ = self._ctx_with_result({"id": 1, "name": "Alice"})
        with ctx:
            row = ctx.fetch_one("SELECT id, name FROM users WHERE id = :id", {"id": 1})
        assert row == {"id": 1, "name": "Alice"}

    def test_returns_none_when_no_row(self):
        ctx, _ = self._ctx_with_result(None)
        with ctx:
            row = ctx.fetch_one("SELECT 1 WHERE false")
        assert row is None

    def test_passes_params_to_execute(self):
        ctx, mock_conn = self._ctx_with_result({"ping": 1})
        with ctx:
            ctx.fetch_one("SELECT :val AS ping", {"val": 1})
        args = mock_conn.execute.call_args
        assert args is not None

    def test_uses_empty_dict_when_no_params(self):
        ctx, mock_conn = self._ctx_with_result(None)
        with ctx:
            ctx.fetch_one("SELECT 1")
        _, kwargs_or_positional = mock_conn.execute.call_args
        # second positional arg (params) should be empty dict
        call_args = mock_conn.execute.call_args[0]
        assert call_args[1] == {}


# ---------------------------------------------------------------------------
# DBContext — fetch_all
# ---------------------------------------------------------------------------

class TestFetchAll:
    def _ctx_with_rows(self, rows: list[dict]):
        ctx = _make_db_context()
        mock_conn = MagicMock()
        ctx._engine.connect.return_value = mock_conn

        mock_result = MagicMock()
        mock_mappings = MagicMock()
        mock_mappings.fetchall.return_value = rows
        mock_result.mappings.return_value = mock_mappings
        mock_conn.execute.return_value = mock_result
        return ctx

    def test_returns_list_of_dicts(self):
        ctx = self._ctx_with_rows([{"id": 1}, {"id": 2}])
        with ctx:
            rows = ctx.fetch_all("SELECT id FROM users")
        assert rows == [{"id": 1}, {"id": 2}]

    def test_returns_empty_list_when_no_rows(self):
        ctx = self._ctx_with_rows([])
        with ctx:
            rows = ctx.fetch_all("SELECT id FROM empty_table")
        assert rows == []

    def test_passes_params_to_execute(self):
        ctx = _make_db_context()
        mock_conn = MagicMock()
        ctx._engine.connect.return_value = mock_conn
        mock_result = MagicMock()
        mock_result.mappings.return_value.fetchall.return_value = []
        mock_conn.execute.return_value = mock_result

        with ctx:
            ctx.fetch_all("SELECT * FROM t WHERE active = :active", {"active": True})

        call_args = mock_conn.execute.call_args[0]
        assert call_args[1] == {"active": True}


# ---------------------------------------------------------------------------
# DBContext — execute_query
# ---------------------------------------------------------------------------

class TestExecuteQuery:
    def _ctx_with_rowcount(self, rowcount: int):
        ctx = _make_db_context()
        mock_conn = MagicMock()
        ctx._engine.connect.return_value = mock_conn

        mock_result = MagicMock()
        mock_result.rowcount = rowcount
        mock_conn.execute.return_value = mock_result
        return ctx, mock_conn

    def test_returns_row_count(self):
        ctx, _ = self._ctx_with_rowcount(3)
        with ctx:
            count = ctx.execute_query(
                "UPDATE users SET active = :active WHERE id = :id",
                {"active": False, "id": 1},
            )
        assert count == 3

    def test_returns_minus_one_for_ddl(self):
        ctx, _ = self._ctx_with_rowcount(-1)
        with ctx:
            count = ctx.execute_query("CREATE TABLE tmp (id INT)")
        assert count == -1

    def test_passes_params_to_execute(self):
        ctx, mock_conn = self._ctx_with_rowcount(1)
        with ctx:
            ctx.execute_query("DELETE FROM t WHERE id = :id", {"id": 5})

        call_args = mock_conn.execute.call_args[0]
        assert call_args[1] == {"id": 5}


# ---------------------------------------------------------------------------
# DBContext — password / connection resolution
# ---------------------------------------------------------------------------

class TestPasswordResolution:
    @patch("tdi_ai_testing.aws.db_helper.create_engine")
    def test_uses_db_password_env_var_when_set(self, mock_create_engine, monkeypatch):
        mock_create_engine.return_value = MagicMock()
        monkeypatch.setenv("DB_PASSWORD", "env-password")
        monkeypatch.delenv("DB_SECRET_NAME", raising=False)

        ctx = DBContext()
        call_args = mock_create_engine.call_args[0][0]
        assert "env-password" in call_args

    @patch("tdi_ai_testing.aws.db_helper.create_engine")
    @patch("tdi_ai_testing.aws.db_helper._resolve_fields_from_secret")
    def test_uses_secret_manager_when_no_db_password(
        self, mock_resolve, mock_create_engine, monkeypatch
    ):
        mock_create_engine.return_value = MagicMock()
        mock_resolve.return_value = {"password": "secret-pw"}
        monkeypatch.delenv("DB_PASSWORD", raising=False)
        monkeypatch.setenv("DB_SECRET_NAME", "my-rds-secret")

        ctx = DBContext()
        mock_resolve.assert_called_once_with(
            secret_name="my-rds-secret", region="us-west-2", profile=None
        )
        assert ctx._resolve_password() == "secret-pw"
        assert ctx.host == "localhost"
        assert ctx.port == 5432
        assert ctx.db_name == "postgres"
        assert ctx.user == "postgres"
        assert ctx.driver == "postgresql+psycopg2"

    @patch("tdi_ai_testing.aws.db_helper.create_engine")
    @patch("tdi_ai_testing.aws.db_helper._resolve_fields_from_secret")
    def test_full_secret_populates_host_user_dbname(
        self, mock_resolve, mock_create_engine, monkeypatch
    ):
        """A full secret supplies connection fields when explicit settings are absent."""
        mock_create_engine.return_value = MagicMock()
        mock_resolve.return_value = {
            "host": "rds.example.com",
            "port": 5542,
            "dbname": "mydb",
            "username": "admin",
            "password": "s3cr3t",
        }
        monkeypatch.delenv("DB_PASSWORD", raising=False)
        monkeypatch.delenv("DB_HOST", raising=False)
        monkeypatch.delenv("DB_PORT", raising=False)
        monkeypatch.delenv("DB_USER", raising=False)
        monkeypatch.delenv("DB_NAME", raising=False)
        monkeypatch.setenv("DB_SECRET_NAME", "unit-test-db-secret")

        ctx = DBContext()
        mock_resolve.assert_called_once_with(
            secret_name="unit-test-db-secret", region="us-west-2", profile=None
        )
        assert ctx.host == "rds.example.com"
        assert ctx.user == "admin"
        assert ctx.db_name == "mydb"
        assert ctx.port == 5542
        assert ctx._resolve_password() == "s3cr3t"

    @patch("tdi_ai_testing.aws.db_helper.create_engine")
    @patch("tdi_ai_testing.aws.db_helper._resolve_fields_from_secret")
    def test_explicit_env_overrides_secret_fields(
        self, mock_resolve, mock_create_engine, monkeypatch
    ):
        """Env values win, but even DB_PASSWORD does not skip a configured secret."""
        mock_create_engine.return_value = MagicMock()
        mock_resolve.return_value = {
            "host": "secret-host.example.com",
            "port": 5542,
            "dbname": "secret-db",
            "username": "secret-user",
            "password": "secret-password",
        }
        env_settings = {
            "DB_SECRET_NAME": "unit-test-db-secret",
            "DB_HOST": "env-host.example.com",
            "DB_PORT": "5543",
            "DB_NAME": "env-db",
            "DB_USER": "env-user",
            "DB_PASSWORD": "env-password",
            "DB_DRIVER": "postgresql",
            "AWS_REGION": "us-east-1",
            "AWS_PROFILE": "unit-test-env-profile",
        }
        for name, value in env_settings.items():
            monkeypatch.setenv(name, value)

        ctx = DBContext()
        mock_resolve.assert_called_once_with(
            secret_name="unit-test-db-secret",
            region="us-east-1",
            profile="unit-test-env-profile",
        )
        assert ctx.host == "env-host.example.com"
        assert ctx.port == 5543
        assert ctx.db_name == "env-db"
        assert ctx.user == "env-user"
        assert ctx.driver == "postgresql"
        assert ctx._resolve_password() == "env-password"

    @patch("tdi_ai_testing.aws.db_helper.create_engine")
    @patch("tdi_ai_testing.aws.db_helper._resolve_fields_from_secret")
    def test_explicit_overrides_win_over_env_and_secret_fields(
        self, mock_resolve, mock_create_engine, monkeypatch
    ):
        mock_create_engine.return_value = MagicMock()
        mock_resolve.return_value = {
            "host": "secret-host.example.com",
            "port": 5542,
            "dbname": "secret-db",
            "username": "secret-user",
            "password": "secret-password",
        }
        env_settings = {
            "DB_SECRET_NAME": "unit-test-env-secret",
            "DB_HOST": "env-host.example.com",
            "DB_PORT": "5543",
            "DB_NAME": "env-db",
            "DB_USER": "env-user",
            "DB_PASSWORD": "env-password",
            "DB_DRIVER": "postgresql",
            "Region": "us-east-1",
            "AwsSSOProfileName": "unit-test-env-profile",
        }
        for name, value in env_settings.items():
            monkeypatch.setenv(name, value)

        ctx = DBContext(overrides={
            "DB_SECRET_NAME": "unit-test-override-secret",
            "DB_HOST": "override-host.example.com",
            "DB_PORT": 5544,
            "DB_NAME": "override-db",
            "DB_USER": "override-user",
            "DB_PASSWORD": "override-password",
            "DB_DRIVER": "postgresql+psycopg",
            "Region": "us-east-2",
            "AwsSSOProfileName": "unit-test-override-profile",
        })

        mock_resolve.assert_called_once_with(
            secret_name="unit-test-override-secret",
            region="us-east-2",
            profile="unit-test-override-profile",
        )
        assert ctx.host == "override-host.example.com"
        assert ctx.port == 5544
        assert ctx.db_name == "override-db"
        assert ctx.user == "override-user"
        assert ctx.driver == "postgresql+psycopg"
        assert ctx._resolve_password() == "override-password"

    @patch("tdi_ai_testing.aws.db_helper.load_dotenv")
    @patch("tdi_ai_testing.aws.db_helper.create_engine")
    def test_raises_when_no_password_source_configured(
        self, mock_create_engine, mock_load_dotenv, monkeypatch
    ):
        mock_create_engine.return_value = MagicMock()
        monkeypatch.delenv("DB_PASSWORD", raising=False)
        monkeypatch.delenv("DB_SECRET_NAME", raising=False)

        with pytest.raises(ValueError, match="No database password"):
            DBContext()
