from __future__ import annotations

from types import SimpleNamespace

import okta_one_cli.commands.login as login


class FakeConfig:
    def __init__(self, current_url: str | None) -> None:
        self.current_url = current_url

    def require_current_url(self) -> str | None:
        return self.current_url


class FakeResponse:
    def __init__(self, payload: dict[str, str] | None = None) -> None:
        self._payload = payload or {}

    def raise_for_status(self) -> None:
        return None

    def json(self) -> dict[str, str]:
        return dict(self._payload)


class FakeHTTPServer:
    def __init__(self, callback_params: dict[str, str]) -> None:
        self._next_callback_params = dict(callback_params)
        self._callback_params = None
        self.timeout = None
        self.closed = False

    def handle_request(self) -> None:
        self._callback_params = dict(self._next_callback_params)

    def server_close(self) -> None:
        self.closed = True


def test_login_main_reports_missing_redirect_url(monkeypatch) -> None:
    errors: list[str] = []

    monkeypatch.setattr(login, "OktaOneConfig", lambda: FakeConfig("https://api.example.com"))
    monkeypatch.setattr(login, "print_error", errors.append)
    monkeypatch.setattr(login.httpx, "get", lambda *args, **kwargs: FakeResponse())

    login.login_main(SimpleNamespace())

    assert errors == ["Login failed: API response missing redirect_url."]


def test_login_main_reports_missing_access_token(monkeypatch) -> None:
    errors: list[str] = []
    fake_server = FakeHTTPServer({"code": "auth-code", "state": "state-123"})

    monkeypatch.setattr(login, "OktaOneConfig", lambda: FakeConfig("https://api.example.com/"))
    monkeypatch.setattr(
        login.httpx,
        "get",
        lambda *args, **kwargs: FakeResponse({"redirect_url": "https://okta.example.com/login?state=state-123"}),
    )
    monkeypatch.setattr(login.http.server, "HTTPServer", lambda *_args, **_kwargs: fake_server)
    monkeypatch.setattr(login.webbrowser, "open", lambda _url: True)
    monkeypatch.setattr(login.console, "print", lambda *args, **kwargs: None)
    monkeypatch.setattr(login, "_exchange_code_via_api", lambda *args, **kwargs: {})
    monkeypatch.setattr(login, "print_error", errors.append)

    login.login_main(SimpleNamespace())

    assert errors == ["Login failed: No access token in response."]
    assert fake_server.closed is True


def test_login_main_rejects_mismatched_state(monkeypatch) -> None:
    errors: list[str] = []
    exchange_calls: list[tuple[str, str, str]] = []
    fake_server = FakeHTTPServer({"code": "auth-code", "state": "attacker-state"})

    monkeypatch.setattr(login, "OktaOneConfig", lambda: FakeConfig("https://api.example.com/"))
    monkeypatch.setattr(
        login.httpx,
        "get",
        lambda *args, **kwargs: FakeResponse({"redirect_url": "https://okta.example.com/login?state=state-123"}),
    )
    monkeypatch.setattr(login.http.server, "HTTPServer", lambda *_args, **_kwargs: fake_server)
    monkeypatch.setattr(login.webbrowser, "open", lambda _url: True)
    monkeypatch.setattr(login.console, "print", lambda *args, **kwargs: None)
    monkeypatch.setattr(login, "_exchange_code_via_api", lambda *args, **kwargs: exchange_calls.append(args))
    monkeypatch.setattr(login, "print_error", errors.append)

    login.login_main(SimpleNamespace())

    assert errors == ["Login failed: OAuth state mismatch (possible CSRF attempt)."]
    assert exchange_calls == []
    assert fake_server.closed is True


def test_login_main_saves_access_token_after_successful_callback(monkeypatch) -> None:
    opened_urls: list[str] = []
    saved_tokens: list[str] = []
    successes: list[str] = []
    exchange_calls: list[tuple[str, str, str]] = []
    fake_server = FakeHTTPServer({"code": "auth-code", "state": "state-123"})

    def fake_open(url: str) -> bool:
        opened_urls.append(url)
        return True

    def fake_exchange(api_base: str, code: str, state: str) -> dict[str, str]:
        exchange_calls.append((api_base, code, state))
        return {"access_token": "token-123"}

    monkeypatch.setattr(login, "OktaOneConfig", lambda: FakeConfig("https://api.example.com/"))
    monkeypatch.setattr(
        login.httpx,
        "get",
        lambda *args, **kwargs: FakeResponse({"redirect_url": "https://okta.example.com/login?state=state-123"}),
    )
    monkeypatch.setattr(login.http.server, "HTTPServer", lambda *_args, **_kwargs: fake_server)
    monkeypatch.setattr(login.webbrowser, "open", fake_open)
    monkeypatch.setattr(login.console, "print", lambda *args, **kwargs: None)
    monkeypatch.setattr(login, "_exchange_code_via_api", fake_exchange)
    monkeypatch.setattr(login, "save_access_token", saved_tokens.append)
    monkeypatch.setattr(login, "print_success", successes.append)

    login.login_main(SimpleNamespace())

    assert opened_urls == ["https://okta.example.com/login?state=state-123"]
    assert exchange_calls == [("https://api.example.com", "auth-code", "state-123")]
    assert saved_tokens == ["token-123"]
    assert successes == ["Login successful. Access token saved."]
    assert fake_server.closed is True
