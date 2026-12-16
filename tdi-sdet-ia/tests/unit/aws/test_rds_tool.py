"""
Unit tests for RDSTool (rds_tool.py).

All DBContext calls are mocked — no real database or credentials required.
"""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest

from tdi_ai_testing.aws.rds_tool import RDSTool

# Patch target — DBContext as imported inside rds_tool
_CTX = "tdi_ai_testing.aws.rds_tool.DBContext"


def _mock_ctx(fetch_all_return=None, execute_return=1):
    """Return a context-manager mock wired to DBContext."""
    mock_ctx_cls = MagicMock()
    mock_db = MagicMock()
    mock_ctx_cls.return_value.__enter__.return_value = mock_db
    mock_ctx_cls.return_value.__exit__.return_value = False
    mock_db.fetch_all.return_value = fetch_all_return or []
    mock_db.execute_query.return_value = execute_return
    return mock_ctx_cls, mock_db


# ---------------------------------------------------------------------------
# QueryFromRDS
# ---------------------------------------------------------------------------

class TestQueryFromRDS:
    @patch(_CTX)
    def test_returns_rows(self, mock_ctx_cls):
        mock_ctx_cls, mock_db = _mock_ctx(
            fetch_all_return=[{"id": 1, "email": "alice@example.com"}]
        )
        with patch(_CTX, mock_ctx_cls):
            rows = RDSTool.QueryFromRDS("public.users", "SELECT * FROM public.users")
        assert rows == [{"id": 1, "email": "alice@example.com"}]

    @patch(_CTX)
    def test_returns_empty_list_when_no_rows(self, mock_ctx_cls):
        mock_ctx_cls, mock_db = _mock_ctx(fetch_all_return=[])
        with patch(_CTX, mock_ctx_cls):
            rows = RDSTool.QueryFromRDS("public.users", "SELECT * FROM public.users")
        assert rows == []

    @patch(_CTX)
    def test_passes_query_and_params_to_fetch_all(self, mock_ctx_cls):
        mock_db = MagicMock()
        mock_ctx_cls.return_value.__enter__.return_value = mock_db
        mock_db.fetch_all.return_value = []

        RDSTool.QueryFromRDS(
            "public.users",
            "SELECT * FROM public.users WHERE status = :status",
            {"status": "active"},
        )

        mock_db.fetch_all.assert_called_once_with(
            "SELECT * FROM public.users WHERE status = :status",
            {"status": "active"},
        )

    @patch(_CTX)
    def test_passes_none_params_when_not_provided(self, mock_ctx_cls):
        mock_db = MagicMock()
        mock_ctx_cls.return_value.__enter__.return_value = mock_db
        mock_db.fetch_all.return_value = []

        RDSTool.QueryFromRDS("public.users", "SELECT 1")

        mock_db.fetch_all.assert_called_once_with("SELECT 1", None)


# ---------------------------------------------------------------------------
# CreateNewRecordToRDS
# ---------------------------------------------------------------------------

class TestCreateNewRecordToRDS:
    @patch(_CTX)
    def test_returns_true_when_row_inserted(self, mock_ctx_cls, monkeypatch):
        monkeypatch.setenv("EVAL_WRITE_DB", "true")
        mock_db = MagicMock()
        mock_ctx_cls.return_value.__enter__.return_value = mock_db
        mock_db.execute_query.return_value = 1

        result = RDSTool.CreateNewRecordToRDS(
            "public.users", {"email": "test@example.com", "status": "active"}
        )
        assert result is True
        mock_ctx_cls.assert_called_once_with()
        mock_db.execute_query.assert_called_once()

    @patch(_CTX)
    def test_returns_false_when_no_rows_inserted(self, mock_ctx_cls, monkeypatch):
        monkeypatch.setenv("EVAL_WRITE_DB", "true")
        mock_db = MagicMock()
        mock_ctx_cls.return_value.__enter__.return_value = mock_db
        mock_db.execute_query.return_value = 0

        result = RDSTool.CreateNewRecordToRDS(
            "public.users", {"email": "test@example.com", "status": "active"}
        )
        assert result is False
        mock_ctx_cls.assert_called_once_with()
        mock_db.execute_query.assert_called_once()

    @patch(_CTX)
    def test_builds_correct_insert_query(self, mock_ctx_cls, monkeypatch):
        monkeypatch.setenv("EVAL_WRITE_DB", "true")
        mock_db = MagicMock()
        mock_ctx_cls.return_value.__enter__.return_value = mock_db
        mock_db.execute_query.return_value = 1

        RDSTool.CreateNewRecordToRDS(
            "public.users", {"email": "a@b.com", "status": "active"}
        )

        call_args = mock_db.execute_query.call_args[0]
        assert "INSERT INTO public.users" in call_args[0]
        assert "email" in call_args[0]
        assert "status" in call_args[0]
        assert ":email" in call_args[0]
        assert ":status" in call_args[0]

    @patch(_CTX)
    def test_passes_record_as_params(self, mock_ctx_cls, monkeypatch):
        monkeypatch.setenv("EVAL_WRITE_DB", "true")
        mock_db = MagicMock()
        mock_ctx_cls.return_value.__enter__.return_value = mock_db
        mock_db.execute_query.return_value = 1

        record = {"email": "a@b.com", "status": "active"}
        RDSTool.CreateNewRecordToRDS("public.users", record)

        call_args = mock_db.execute_query.call_args[0]
        assert call_args[1] == record

    @patch(_CTX)
    def test_raises_on_empty_record(self, mock_ctx_cls, monkeypatch):
        monkeypatch.setenv("EVAL_WRITE_DB", "true")
        with pytest.raises(ValueError, match="empty"):
            RDSTool.CreateNewRecordToRDS("public.users", {})
        mock_ctx_cls.assert_not_called()

    @pytest.mark.parametrize("write_flag", [None, "false", "", "1", "yes"])
    @pytest.mark.parametrize(
        "record", [{"email": "test@example.com"}, {}], ids=["populated", "empty"]
    )
    @patch(_CTX)
    def test_disabled_write_returns_false_without_constructing_db(
        self, mock_ctx_cls, monkeypatch, write_flag, record
    ):
        if write_flag is None:
            monkeypatch.delenv("EVAL_WRITE_DB", raising=False)
        else:
            monkeypatch.setenv("EVAL_WRITE_DB", write_flag)

        assert RDSTool.CreateNewRecordToRDS("public.users", record) is False
        mock_ctx_cls.assert_not_called()

    @pytest.mark.parametrize("write_flag", ["TRUE", "TrUe"])
    @patch(_CTX)
    def test_case_insensitive_true_allows_insert(self, mock_ctx_cls, monkeypatch, write_flag):
        monkeypatch.setenv("EVAL_WRITE_DB", write_flag)
        mock_db = MagicMock()
        mock_ctx_cls.return_value.__enter__.return_value = mock_db
        mock_db.execute_query.return_value = 1
        record = {"email": "test@example.com"}

        assert RDSTool.CreateNewRecordToRDS("public.users", record) is True
        mock_ctx_cls.assert_called_once_with()
        mock_db.execute_query.assert_called_once_with(
            "INSERT INTO public.users (email) VALUES (:email)", record
        )


# ---------------------------------------------------------------------------
# UpdateRecordInRDS
# ---------------------------------------------------------------------------

class TestUpdateRecordInRDS:
    @patch(_CTX)
    def test_returns_success_true_when_row_updated(self, mock_ctx_cls):
        mock_db = MagicMock()
        mock_ctx_cls.return_value.__enter__.return_value = mock_db
        mock_db.execute_query.return_value = 1

        result = RDSTool.UpdateRecordInRDS(
            "public.users", 1, {"status": "inactive"}
        )
        assert result == {"success": True, "rows_affected": 1}

    @patch(_CTX)
    def test_returns_success_false_when_no_row_found(self, mock_ctx_cls):
        mock_db = MagicMock()
        mock_ctx_cls.return_value.__enter__.return_value = mock_db
        mock_db.execute_query.return_value = 0

        result = RDSTool.UpdateRecordInRDS(
            "public.users", 999, {"status": "inactive"}
        )
        assert result == {"success": False, "rows_affected": 0}

    @patch(_CTX)
    def test_builds_correct_update_query(self, mock_ctx_cls):
        mock_db = MagicMock()
        mock_ctx_cls.return_value.__enter__.return_value = mock_db
        mock_db.execute_query.return_value = 1

        RDSTool.UpdateRecordInRDS(
            "public.users",
            1,
            {"status": "inactive", "email": "new@example.com"},
        )

        call_args = mock_db.execute_query.call_args[0]
        assert "UPDATE public.users SET" in call_args[0]
        assert "WHERE id = :_record_id" in call_args[0]
        assert "status = :status" in call_args[0]
        assert "email = :email" in call_args[0]

    @patch(_CTX)
    def test_injects_record_id_into_params(self, mock_ctx_cls):
        mock_db = MagicMock()
        mock_ctx_cls.return_value.__enter__.return_value = mock_db
        mock_db.execute_query.return_value = 1

        RDSTool.UpdateRecordInRDS("public.users", 42, {"status": "active"})

        call_args = mock_db.execute_query.call_args[0]
        assert call_args[1]["_record_id"] == 42
        assert call_args[1]["status"] == "active"

    def test_raises_on_empty_updates(self):
        with pytest.raises(ValueError, match="empty"):
            RDSTool.UpdateRecordInRDS("public.users", 1, {})
