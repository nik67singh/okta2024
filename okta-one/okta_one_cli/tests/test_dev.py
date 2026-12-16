from __future__ import annotations

from types import SimpleNamespace

import okta_one_cli.commands.dev_commands.dev as dev


def test_dev_main_dispatches_status(monkeypatch) -> None:
    called_with: list[object] = []

    monkeypatch.setattr(dev, "status_main", called_with.append)

    dev.dev_main(SimpleNamespace(dev_command="status"))

    assert len(called_with) == 1


def test_dev_main_dispatches_bootstrap(monkeypatch) -> None:
    called_with: list[object] = []

    monkeypatch.setattr(dev, "bootstrap_main", called_with.append)

    dev.dev_main(SimpleNamespace(dev_command="bootstrap"))

    assert len(called_with) == 1


def test_dev_main_dispatches_launch(monkeypatch) -> None:
    called_with: list[object] = []

    monkeypatch.setattr(dev, "launch_main", called_with.append)

    dev.dev_main(SimpleNamespace(dev_command="launch"))

    assert len(called_with) == 1


def test_dev_main_dispatches_stop(monkeypatch) -> None:
    called_with: list[object] = []

    monkeypatch.setattr(dev, "stop_main", called_with.append)

    dev.dev_main(SimpleNamespace(dev_command="stop"))

    assert len(called_with) == 1


def test_dev_main_prints_usage_for_unknown_subcommand(monkeypatch) -> None:
    messages: list[str] = []

    monkeypatch.setattr(dev.console, "print", messages.append)

    dev.dev_main(SimpleNamespace(dev_command=None))

    assert messages == ["Usage: okta-one dev <subcommand>"]