from __future__ import annotations

import okta_one_cli.commands.connectors as connectors


class FakeResponse:
    def __init__(self, payload) -> None:
        self._payload = payload

    def raise_for_status(self) -> None:
        return None

    def json(self):
        return self._payload


def test_get_context_requires_login(monkeypatch) -> None:
    warnings: list[str] = []

    monkeypatch.setattr(connectors, "load_access_token", lambda: None)
    monkeypatch.setattr(connectors, "print_warning", warnings.append)

    assert connectors._get_context() == (None, None)
    assert warnings == ["Not logged in. Please run 'okta-one login' first."]


def test_list_connectors_reports_empty_state(monkeypatch) -> None:
    infos: list[str] = []

    monkeypatch.setattr(connectors, "_get_context", lambda: ("token-123", "https://api.example.com"))
    monkeypatch.setattr(connectors.httpx, "get", lambda *args, **kwargs: FakeResponse([]))
    monkeypatch.setattr(connectors, "print_info", infos.append)

    connectors._list_connectors()

    assert infos == ["No connectors available."]


def test_add_connector_reports_already_connected(monkeypatch) -> None:
    successes: list[str] = []

    monkeypatch.setattr(connectors, "_get_context", lambda: ("token-123", "https://api.example.com"))
    monkeypatch.setattr(connectors.httpx, "post", lambda *args, **kwargs: FakeResponse({"already_connected": True}))
    monkeypatch.setattr(connectors, "print_success", successes.append)

    connectors._add_connector("salesforce")

    assert successes == ["'salesforce' is already connected."]


def test_add_connector_completes_browser_flow(monkeypatch) -> None:
    opened_urls: list[str] = []
    prompts: list[str] = []
    successes: list[str] = []
    post_urls: list[str] = []

    def fake_post(url: str, headers: dict[str, str], timeout: int):
        post_urls.append(url)
        if url.endswith("/link"):
            return FakeResponse({"interaction_uri": "https://consent.example.com"})
        if url.endswith("/link/complete"):
            return FakeResponse({"ok": True})
        raise AssertionError(f"Unexpected URL: {url}")

    def fake_open(url: str) -> bool:
        opened_urls.append(url)
        return True

    monkeypatch.setattr(connectors, "_get_context", lambda: ("token-123", "https://api.example.com"))
    monkeypatch.setattr(connectors.httpx, "post", fake_post)
    monkeypatch.setattr(connectors.webbrowser, "open", fake_open)
    monkeypatch.setattr(connectors, "prompt_text", lambda prompt: prompts.append(prompt) or "")
    monkeypatch.setattr(connectors, "print_success", successes.append)
    monkeypatch.setattr(connectors.console, "print", lambda *args, **kwargs: None)

    connectors._add_connector("salesforce")

    assert post_urls == [
        "https://api.example.com/api/v1/connectors/salesforce/link",
        "https://api.example.com/api/v1/connectors/salesforce/link/complete",
    ]
    assert opened_urls == ["https://consent.example.com"]
    assert prompts == ["Press Enter after you have granted consent to continue..."]
    assert successes == ["'salesforce' connected successfully."]
