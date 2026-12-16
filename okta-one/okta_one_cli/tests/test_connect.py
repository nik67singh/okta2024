from __future__ import annotations

from types import SimpleNamespace

import pytest

import okta_one_cli.commands.connect as connect


class FakeConfig:
    def __init__(self, config: dict[str, str] | None = None) -> None:
        self._config = dict(config or {})
        self.saved_config: dict[str, str] | None = None

    def load(self) -> dict[str, str]:
        return dict(self._config)

    def save(self, config: dict[str, str]) -> None:
        self.saved_config = dict(config)
        self._config = dict(config)


def test_normalize_remote_url_trims_and_strips_trailing_slash() -> None:
    assert connect._normalize_remote_url(" https://api.example.com/base/ ") == "https://api.example.com/base"


@pytest.mark.parametrize(
    "raw_url",
    [
        "",
        "api.example.com",
        "ftp://api.example.com",
        "https://",
    ],
)
def test_normalize_remote_url_rejects_invalid_values(raw_url: str) -> None:
    assert connect._normalize_remote_url(raw_url) is None


def test_connect_main_rejects_invalid_remote_url(monkeypatch: pytest.MonkeyPatch) -> None:
    fake_config = FakeConfig({"current_url": "https://old.example.com"})
    errors: list[str] = []

    monkeypatch.setattr(connect, "OktaOneConfig", lambda: fake_config)
    monkeypatch.setattr(connect, "print_error", errors.append)

    connect.connect_main(SimpleNamespace(remote="not-a-url"))

    assert errors == [
        "Invalid remote URL. Please provide a full http:// or https:// API URL."
    ]
    assert fake_config.saved_config is None


def test_connect_main_saves_remote_url(monkeypatch: pytest.MonkeyPatch) -> None:
    fake_config = FakeConfig({"local_url": "http://localhost:8000"})
    messages: list[str] = []

    monkeypatch.setattr(connect, "OktaOneConfig", lambda: fake_config)
    monkeypatch.setattr(connect, "print_success", messages.append)

    connect.connect_main(SimpleNamespace(remote="https://api.example.com/"))

    assert fake_config.saved_config == {
        "local_url": "http://localhost:8000",
        "current_url": "https://api.example.com",
    }
    assert messages == ["Connected to remote environment: https://api.example.com"]


def test_connect_main_warns_when_local_url_is_missing(monkeypatch: pytest.MonkeyPatch) -> None:
    fake_config = FakeConfig()
    warnings: list[str] = []

    monkeypatch.setattr(connect, "OktaOneConfig", lambda: fake_config)
    monkeypatch.setattr(connect, "print_warning", warnings.append)

    connect.connect_main(SimpleNamespace(remote=None))

    assert warnings == ["No local URL found. Please run 'okta-one dev launch' first."]
    assert fake_config.saved_config is None


def test_connect_main_saves_local_url(monkeypatch: pytest.MonkeyPatch) -> None:
    fake_config = FakeConfig({"local_url": "http://localhost:8000"})
    messages: list[str] = []

    monkeypatch.setattr(connect, "OktaOneConfig", lambda: fake_config)
    monkeypatch.setattr(connect, "print_success", messages.append)

    connect.connect_main(SimpleNamespace(remote=None))

    assert fake_config.saved_config == {
        "local_url": "http://localhost:8000",
        "current_url": "http://localhost:8000",
    }
    assert messages == ["Connected to local environment: http://localhost:8000"]