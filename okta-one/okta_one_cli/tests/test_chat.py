from __future__ import annotations

from types import SimpleNamespace

import pytest

import okta_one_cli.commands.chat as chat


class FakeConfig:
    def __init__(self, config: dict[str, object] | None = None) -> None:
        self._config = dict(config or {})

    def load(self) -> dict[str, object]:
        return dict(self._config)

    def save(self, config: dict[str, object]) -> None:
        self._config = dict(config)


@pytest.mark.parametrize(
    ("reply", "decisions", "expected"),
    [
        ("a", ["approve", "reject"], "approve"),
        ("yes", ["approve", "reject"], "approve"),
        ("n", ["approve", "reject"], "reject"),
        ("needs more detail", ["approve", "reject"], "needs more detail"),
    ],
)
def test_normalize_decision_handles_shortcuts(reply: str, decisions: list[str], expected: str) -> None:
    assert chat._normalize_decision(reply, decisions) == expected


def test_save_thread_id_round_trip_per_api_base() -> None:
    config = FakeConfig()

    chat._save_thread_id(config, "https://api.example.com", "thread-123")

    assert chat._get_saved_thread_id(config, "https://api.example.com") == "thread-123"

    chat._save_thread_id(config, "https://api.example.com", None)

    assert chat._get_saved_thread_id(config, "https://api.example.com") is None
    assert config.load() == {}


def test_chat_main_without_message_starts_continuous_mode(monkeypatch) -> None:
    called_with: list[object] = []

    monkeypatch.setattr(chat, "continuous_chat_main", called_with.append)

    chat.chat_main(SimpleNamespace(message=None))

    assert len(called_with) == 1


def test_chat_main_uses_saved_thread_for_single_message(monkeypatch) -> None:
    fake_config = FakeConfig()
    printed_interrupts: list[dict[str, str]] = []
    send_calls: list[tuple[object, str, str, str, str | None, bool, bool]] = []

    def fake_send_turn(config, api_base, access_token, message, thread_id, debug, show_thread_id):
        send_calls.append((config, api_base, access_token, message, thread_id, debug, show_thread_id))
        return thread_id

    monkeypatch.setattr(chat, "_load_chat_context", lambda: (fake_config, "token-123", "https://api.example.com"))
    monkeypatch.setattr(chat, "_get_saved_thread_id", lambda *_args: "thread-123")
    monkeypatch.setattr(chat, "_get_interrupt", lambda *_args: {"type": "ask_user", "prompt": "Need more detail"})
    monkeypatch.setattr(chat, "_print_interrupt", printed_interrupts.append)
    monkeypatch.setattr(chat, "_send_turn", fake_send_turn)

    chat.chat_main(SimpleNamespace(message="hello", thread_id=None, debug=True))

    assert printed_interrupts == [{"type": "ask_user", "prompt": "Need more detail"}]
    assert send_calls == [
        (fake_config, "https://api.example.com", "token-123", "hello", "thread-123", True, True)
    ]
