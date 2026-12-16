from __future__ import annotations

from types import SimpleNamespace

import okta_one_cli.commands.logout as logout


class FakeConfig:
    def __init__(self, current_url: str | None) -> None:
        self.current_url = current_url

    def require_current_url(self) -> str | None:
        return self.current_url


class FakeResponse:
    def __init__(
        self,
        *,
        is_success: bool,
        status_code: int,
        payload: dict[str, str] | None = None,
        text: str = "",
    ) -> None:
        self.is_success = is_success
        self.status_code = status_code
        self._payload = payload
        self.text = text

    def json(self) -> dict[str, str]:
        if self._payload is None:
            raise ValueError("No JSON payload")
        return dict(self._payload)


def test_logout_main_warns_when_not_logged_in(monkeypatch) -> None:
    warnings: list[str] = []

    monkeypatch.setattr(logout, "load_access_token", lambda: None)
    monkeypatch.setattr(logout, "print_warning", warnings.append)

    logout.logout_main(SimpleNamespace())

    assert warnings == ["Not logged in."]


def test_logout_main_reports_api_errors(monkeypatch) -> None:
    errors: list[str] = []

    monkeypatch.setattr(logout, "load_access_token", lambda: "token-123")
    monkeypatch.setattr(logout, "OktaOneConfig", lambda: FakeConfig("https://api.example.com/"))
    monkeypatch.setattr(
        logout.httpx,
        "post",
        lambda *args, **kwargs: FakeResponse(
            is_success=False,
            status_code=403,
            payload={"detail": "Session already expired"},
            text="Session already expired",
        ),
    )
    monkeypatch.setattr(logout, "print_error", errors.append)

    logout.logout_main(SimpleNamespace())

    assert errors == ["Logout failed: 403 — Session already expired"]


def test_logout_main_deletes_saved_token_on_success(monkeypatch) -> None:
    deleted_tokens: list[str] = []
    successes: list[str] = []
    request_args: list[tuple[str, dict[str, str], int]] = []

    def fake_post(url: str, headers: dict[str, str], timeout: int):
        request_args.append((url, headers, timeout))
        return FakeResponse(is_success=True, status_code=200, payload={})

    monkeypatch.setattr(logout, "load_access_token", lambda: "token-123")
    monkeypatch.setattr(logout, "OktaOneConfig", lambda: FakeConfig("https://api.example.com/"))
    monkeypatch.setattr(logout.httpx, "post", fake_post)
    monkeypatch.setattr(logout, "delete_access_token", lambda: deleted_tokens.append("deleted"))
    monkeypatch.setattr(logout, "print_success", successes.append)

    logout.logout_main(SimpleNamespace())

    assert request_args == [
        (
            "https://api.example.com/api/v1/auth/logout",
            {"Authorization": "Bearer token-123"},
            30,
        )
    ]
    assert deleted_tokens == ["deleted"]
    assert successes == ["Logged out successfully."]
