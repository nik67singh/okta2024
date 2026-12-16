import json
from pathlib import Path
from typing import Any

from dotenv import dotenv_values

from okta_one_cli.helpers.console import print_warning

def get_config_path() -> Path:
    return Path.home() / ".okta-one" / "config.json"


class OktaOneConfig:
    def __init__(self, path: Path | None = None):
        self.path = path or get_config_path()

    @classmethod
    def read_env_file(cls, path: Path) -> dict[str, str]:
        try:
            parsed = dotenv_values(path)
        except OSError:
            return {}

        return {
            key: value if value is not None else ""
            for key, value in parsed.items()
            if key is not None
        }

    def exists(self) -> bool:
        return self.path.is_file()

    def load(self) -> dict[str, Any]:
        if not self.exists():
            return {}

        try:
            with open(self.path, "r", encoding="utf-8") as f:
                config = json.load(f)
        except (OSError, json.JSONDecodeError):
            return {}

        return config if isinstance(config, dict) else {}

    def save(self, config: dict[str, Any]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with open(self.path, "w", encoding="utf-8") as f:
            json.dump(config, f, indent=2)
            f.write("\n")

    def is_bootstrapped(self) -> bool:
        return bool(self.load().get("bootstrapped", False))

    def get_agent_env_path(self) -> Path | None:
        path = self.load().get("agent_env_path")
        return Path(path) if path else None

    def get_api_env_path(self) -> Path | None:
        path = self.load().get("api_env_path")
        return Path(path) if path else None

    def get_current_url(self) -> str | None:
        return self.load().get("current_url")

    def require_current_url(self) -> str | None:
        """Return current_url, or print a connect reminder and return None."""
        url = self.get_current_url()
        if not url:
            print_warning("No active URL set. Run 'okta-one connect' first.")
        return url

    def clear_current_url(self) -> None:
        cfg = self.load()
        cfg.pop("current_url", None)
        self.save(cfg)

    def set_bootstrap(self, agent_env_path: str, api_env_path: str) -> None:
        config = self.load()
        config["bootstrapped"] = True
        config["agent_env_path"] = str(agent_env_path)
        config["api_env_path"] = str(api_env_path)
        config.pop("env_vars", None)  # drop legacy stored values if present
        self.save(config)
