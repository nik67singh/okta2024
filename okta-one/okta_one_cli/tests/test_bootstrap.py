from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import okta_one_cli.commands.dev_commands.bootstrap as bootstrap


class FakeConfig:
    def __init__(
        self,
        *,
        bootstrapped: bool = False,
        agent_env_path: Path | None = None,
        api_env_path: Path | None = None,
    ) -> None:
        self._bootstrapped = bootstrapped
        self._agent_env_path = agent_env_path
        self._api_env_path = api_env_path
        self.path = Path("/tmp/okta-one-config.json")
        self.saved_bootstrap: tuple[str, str] | None = None

    def is_bootstrapped(self) -> bool:
        return self._bootstrapped

    def get_agent_env_path(self) -> Path | None:
        return self._agent_env_path

    def get_api_env_path(self) -> Path | None:
        return self._api_env_path

    def set_bootstrap(self, agent_env_path: str, api_env_path: str) -> None:
        self.saved_bootstrap = (agent_env_path, api_env_path)


def test_check_bootstrap_state_reads_from_config(monkeypatch) -> None:
    fake_config = FakeConfig(bootstrapped=True)

    monkeypatch.setattr(bootstrap, "OktaOneConfig", lambda: fake_config)

    assert bootstrap.check_bootstrap_state() is True


def test_prompt_path_returns_default_on_blank_input(monkeypatch, tmp_path) -> None:
    default_path = tmp_path / "agent.env"

    monkeypatch.setattr(bootstrap, "prompt_text", lambda _: "   ")

    assert bootstrap._prompt_path("Agent", default_path) == default_path


def test_bootstrap_main_saves_selected_paths(monkeypatch, tmp_path) -> None:
    fake_config = FakeConfig()
    agent_path = tmp_path / "agent.env"
    api_path = tmp_path / "api.env"
    warnings: list[str] = []
    successes: list[str] = []
    selected_paths = iter([agent_path, api_path])

    monkeypatch.setattr(bootstrap, "OktaOneConfig", lambda: fake_config)
    monkeypatch.setattr(bootstrap, "_repo_root", lambda: tmp_path)
    monkeypatch.setattr(bootstrap, "_prompt_path", lambda *_args: next(selected_paths))
    monkeypatch.setattr(bootstrap.console, "print", lambda *args, **kwargs: None)
    monkeypatch.setattr(bootstrap, "print_warning", warnings.append)
    monkeypatch.setattr(bootstrap, "print_success", successes.append)

    bootstrap.bootstrap_main(SimpleNamespace())

    assert fake_config.saved_bootstrap == (str(agent_path), str(api_path))
    assert warnings == [
        f"Warning: Agent .env not found at {agent_path}. Saving the path anyway.",
        f"Warning: API .env not found at {api_path}. Saving the path anyway.",
    ]
    assert successes == [f"Bootstrap complete. Configuration saved to {fake_config.path}"]


def test_bootstrap_main_aborts_when_existing_bootstrap_is_not_confirmed(monkeypatch) -> None:
    fake_config = FakeConfig(bootstrapped=True)
    infos: list[str] = []

    monkeypatch.setattr(bootstrap, "OktaOneConfig", lambda: fake_config)
    monkeypatch.setattr(bootstrap.console, "print", lambda *args, **kwargs: None)
    monkeypatch.setattr(bootstrap, "prompt_yes_no", lambda *args, **kwargs: False)
    monkeypatch.setattr(bootstrap, "print_info", infos.append)

    bootstrap.bootstrap_main(SimpleNamespace())

    assert fake_config.saved_bootstrap is None
    assert infos == ["Bootstrap cancelled."]
