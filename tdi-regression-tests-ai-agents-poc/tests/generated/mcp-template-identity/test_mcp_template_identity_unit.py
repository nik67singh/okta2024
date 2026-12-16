"""Generated from intake 'mcp-template-identity' by /tdi-test-gen:test-from-jira.

Tests the real _user_id() in oktaone-mcp-server/services/_template.
Run with the command recorded in reports/test-gen/mcp-template-identity/blueprint.md
(from the _template service directory). Edits are overwritten by the next run.
"""
import importlib
from pathlib import Path
from types import SimpleNamespace

import pytest

SOURCE_FILE = "src/mcp_server/server.py"


@pytest.fixture(scope="module")
def server():
    """Import the real template module with load_dotenv() switched off.

    The module calls load_dotenv() at import, which searches parent folders for a
    .env file. Switching it off keeps a stray .env on the machine out of the test.
    """
    import dotenv

    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(dotenv, "load_dotenv", lambda *args, **kwargs: False)
        return importlib.import_module("src.mcp_server.server")


def ctx_with_headers(headers):
    """Stand-in for the MCP Context: only the request headers that _user_id() reads."""
    return SimpleNamespace(request_context=SimpleNamespace(request=SimpleNamespace(headers=headers)))


def test_imports_selected_source_file(server):
    """Guard: the imported module is the selected checkout (run from the service directory)."""
    assert Path(server.__file__).resolve() == (Path.cwd() / SOURCE_FILE).resolve()


# REQ-01: the x-user-id header wins over DEV_USER_ID.
def test_req01_header_wins_over_dev_user_id(server, monkeypatch):
    monkeypatch.setenv("DEV_USER_ID", "dev-user")
    assert server._user_id(ctx_with_headers({"x-user-id": "alice"})) == "alice"


# REQ-02: without the header, DEV_USER_ID is used.
def test_req02_dev_user_id_is_the_fallback(server, monkeypatch):
    monkeypatch.setenv("DEV_USER_ID", "dev-user")
    assert server._user_id(ctx_with_headers({})) == "dev-user"


# REQ-03: an empty header does not count as an identity.
def test_req03_empty_header_falls_back_to_dev_user_id(server, monkeypatch):
    monkeypatch.setenv("DEV_USER_ID", "dev-user")
    assert server._user_id(ctx_with_headers({"x-user-id": ""})) == "dev-user"


# REQ-04: no header and no DEV_USER_ID -> rejected.
@pytest.mark.parametrize("dev_user_id", [None, ""], ids=["REQ-04-unset", "REQ-04-empty"])
def test_req04_no_identity_is_rejected(server, monkeypatch, dev_user_id):
    if dev_user_id is None:
        monkeypatch.delenv("DEV_USER_ID", raising=False)
    else:
        monkeypatch.setenv("DEV_USER_ID", dev_user_id)
    with pytest.raises(ValueError, match=r"^No user identity found$"):
        server._user_id(ctx_with_headers({}))
