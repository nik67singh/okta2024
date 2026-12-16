"""
Unit tests for DBContext (db_helper.py).

All AWS and SQLAlchemy calls are mocked — no real database or credentials required.
"""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest

from tdi_ai_testing.aws.db_helper import DBContext, _mask, _resolve_fields_from_secret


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
    """Build a DBContext with mocked engine, using DB_PASSWORD so no AWS call is needed."""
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

        DBContext()
        mock_resolve.assert_called_once()

    @patch("tdi_ai_testing.aws.db_helper.create_engine")
    @patch("tdi_ai_testing.aws.db_helper._resolve_fields_from_secret")
    def test_full_secret_populates_host_user_dbname(
        self, mock_resolve, mock_create_engine, monkeypatch
    ):
        """When a full secret is provided, DBContext should use host/user/dbname from it."""
        mock_create_engine.return_value = MagicMock()
        mock_resolve.return_value = {
            "host": "rds.example.com",
            "port": 5432,
            "dbname": "mydb",
            "username": "admin",
            "password": "s3cr3t",
        }
        monkeypatch.delenv("DB_PASSWORD", raising=False)
        monkeypatch.delenv("DB_HOST", raising=False)
        monkeypatch.delenv("DB_USER", raising=False)
        monkeypatch.delenv("DB_NAME", raising=False)
        monkeypatch.setenv("DB_SECRET_NAME", "TestCredentials_Template_vdaoTest")

        ctx = DBContext()
        assert ctx.host == "rds.example.com"
        assert ctx.user == "admin"
        assert ctx.db_name == "mydb"
        assert ctx.port == 5432

    @patch("tdi_ai_testing.aws.db_helper.create_engine")
    @patch("tdi_ai_testing.aws.db_helper._resolve_fields_from_secret")
    def test_explicit_env_overrides_secret_fields(
        self, mock_resolve, mock_create_engine, monkeypatch
    ):
        """Explicit env vars should win over values coming from the secret."""
        mock_create_engine.return_value = MagicMock()
        mock_resolve.return_value = {
            "host": "secret-host.rds.amazonaws.com",
            "password": "s3cr3t",
        }
        monkeypatch.setenv("DB_SECRET_NAME", "my-secret")
        monkeypatch.setenv("DB_HOST", "override-host.local")
        monkeypatch.delenv("DB_PASSWORD", raising=False)

        ctx = DBContext()
        assert ctx.host == "override-host.local"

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
