"""
Agent Configuration Loader

Reads non-secret agent configuration (identity, eval settings, per-environment
dataset resolution) from:
  tdi_ai_testing/openevals/agents_config.json

Endpoint URLs are NOT sourced from this file — AgentConfig.get_endpoint() reads
SMOKE_TEST_BASE_URL / DEPLOYMENT_API_URL from AWS Secrets Manager (loaded into the
environment via SecretManagerHelper.load_secrets_to_env()), falling back to the
JSON's environments[env].endpoint only if neither env var is set.
"""

import json
import os
import uuid as _uuid_mod
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional


@dataclass
class AgentConfig:
    """Agent configuration loaded from agents_config.json."""

    agent_id: str
    name: str
    slug: str
    description: str
    assistant_id: str
    bedrock_model_id: str
    deployment_name: Optional[str]
    eval_types: list[str]
    langsmith_dataset: Optional[str]
    environments: dict[str, dict]

    # ------------------------------------------------------------------ #
    # Chat interface — customisable per agent in agents_config.json
    # ------------------------------------------------------------------ #
    # URL path appended to the base endpoint for chat requests
    chat_path: str = "/v1/chat/wait"
    # Payload field that carries the user's question
    chat_input_field: str = "message"
    # Response JSON field that carries the assistant's reply
    chat_response_field: str = "response"
    # Extra static fields merged into every request payload (e.g. tenant_id)
    chat_extra_fields: dict = field(default_factory=dict)

    # Resolved at load time — path to bot_tests/<slug>/ directory; None in consumer envs
    _bot_dir: Optional[Path] = field(default=None, repr=False, compare=False)

    # ------------------------------------------------------------------ #
    # Endpoint / graph helpers
    # ------------------------------------------------------------------ #

    def get_endpoint(self, env: str = "dev") -> str:
        return (
            os.getenv("SMOKE_TEST_BASE_URL")
            or os.getenv("DEPLOYMENT_API_URL")
            or self.environments.get(env, {}).get("endpoint", "")
            or ""
        )

    def get_graph_id(self, env: str = "dev") -> Optional[str]:
        return self.environments.get(env, {}).get("graph_id") or None

    # ------------------------------------------------------------------ #
    # Chat request helpers — used by the call_agent fixture
    # ------------------------------------------------------------------ #

    def chat_url(self, endpoint: str) -> str:
        """Return the full chat URL for a given base endpoint."""
        return endpoint.rstrip("/") + self.chat_path

    def build_chat_payload(self, question: str) -> dict:
        """Build the request payload for a single question."""
        payload = {
            self.chat_input_field: question,
            "conversation_id": str(_uuid_mod.uuid4()),
        }
        payload.update(self.chat_extra_fields)
        return payload

    def extract_response(self, data: dict) -> str:
        """Extract the assistant reply from the response JSON."""
        return (
            data.get(self.chat_response_field)
            or data.get("answer")
            or data.get("response")
            or data.get("output")
            or str(data)
        )

    # ------------------------------------------------------------------ #
    # Dataset resolution: CSV-first, None means use LangSmith
    # ------------------------------------------------------------------ #

    def get_dataset_path(self, env: str = "dev", test_type: str = "openevals") -> Optional[Path]:
        """
        Return the absolute path to the CSV dataset for *env* and *test_type*.

        Resolution order:
          1. environments[env].dataset filename  →  <bot_dir>/<test_type>/testdata/<env>/<filename>
          2. If no filename configured, file does not exist, or _bot_dir is None → None
             (caller should fall back to get_langsmith_dataset())
        """
        if self._bot_dir is None:
            return None
        filename = self.environments.get(env, {}).get("dataset")
        if not filename:
            return None
        path = self._bot_dir / test_type / "testdata" / env / filename
        return path if path.exists() else None

    def get_langsmith_dataset(self) -> Optional[str]:
        """Return the LangSmith dataset name, or None if not configured."""
        return self.langsmith_dataset or None


class AgentConfigLoader:
    """
    Loads non-secret agent configuration from agents_config.json.

    Source: tdi_ai_testing/openevals/agents_config.json (endpoint URLs excluded —
    see AgentConfig.get_endpoint())
    Bot dirs: bot_tests/<bot_name>/
    """

    def __init__(
        self,
        project_root: Optional[Path] = None,
        config_path: Optional[Path] = None,
    ):
        if config_path is not None:
            self._config_file = Path(config_path)
            self.project_root = self._config_file.parent
            self.bot_tests_dir = self.project_root / "bot_tests"
        else:
            env_path = os.environ.get("AGENTS_CONFIG_PATH")
            if env_path:
                self._config_file = Path(env_path)
                self.project_root = self._config_file.parent
                self.bot_tests_dir = self.project_root / "bot_tests"
            else:
                if project_root is None:
                    current = Path(__file__).resolve()
                    while current != current.parent:
                        if (current / "bot_tests").exists():
                            project_root = current
                            break
                        current = current.parent
                    else:
                        # No bot_tests/ in the tree → framework installed as a
                        # standalone wheel. Fall back to the agents_config.json
                        # bundled inside tdi_ai_testing/ (shipped via package-data).
                        # __file__ = .../tdi_ai_testing/config/loader.py, so
                        # parent.parent.parent is the dir that contains tdi_ai_testing/.
                        project_root = Path(__file__).resolve().parent.parent.parent
                self.project_root = Path(project_root)
                self.bot_tests_dir = self.project_root / "bot_tests"
                self._config_file = (
                    self.project_root / "tdi_ai_testing" / "openevals" / "agents_config.json"
                )

        if not self._config_file.exists():
            raise RuntimeError(f"agents_config.json not found at {self._config_file}")

        with open(self._config_file, "r", encoding="utf-8") as fh:
            self._raw: list[dict] = json.load(fh)

        # Index by bot_name for O(1) lookup
        self._index: dict[str, dict] = {entry["bot_name"]: entry for entry in self._raw}

    def load_agent_config(self, agent_slug: str) -> AgentConfig:
        """
        Load an agent config by its slug (must match bot_name in agents_config.json
        and the directory name under bot_tests/).

        Raises:
            KeyError: if slug is not found in agents_config.json
        """
        entry = self._index.get(agent_slug)
        if entry is None:
            raise KeyError(
                f"Agent '{agent_slug}' not found in agents_config.json. "
                f"Available: {self.list_available_agents()}"
            )

        bot_dir = self.bot_tests_dir / agent_slug
        bot_dir_value = bot_dir if bot_dir.exists() else None

        return AgentConfig(
            agent_id=entry.get("agent_id", ""),
            name=entry.get("name", agent_slug),
            slug=entry.get("slug", agent_slug),
            description=entry.get("description", ""),
            assistant_id=entry.get("assistant_id", "react_agent"),
            bedrock_model_id=entry.get("bedrock_model_id", ""),
            deployment_name=entry.get("deployment_name"),
            eval_types=entry.get("eval_types", ["hallucination", "llm_judge", "semantic_similarity"]),
            langsmith_dataset=entry.get("langsmith_dataset"),
            environments=entry.get("environments", {}),
            chat_path=entry.get("chat_path", "/v1/chat/wait"),
            chat_input_field=entry.get("chat_input_field", "message"),
            chat_response_field=entry.get("chat_response_field", "response"),
            chat_extra_fields=entry.get("chat_extra_fields", {}),
            _bot_dir=bot_dir_value,
        )

    def load_agent_config_by_id(self, agent_id: str) -> AgentConfig:
        """Load agent config by UUID."""
        for entry in self._raw:
            if entry.get("agent_id") == agent_id:
                return self.load_agent_config(entry["bot_name"])
        raise KeyError(
            f"No agent found with ID '{agent_id}'. "
            f"Available: {self.list_available_agents()}"
        )

    def list_available_agents(self) -> list[str]:
        """Return all bot_name values from agents_config.json."""
        return [entry["bot_name"] for entry in self._raw]

    def get_agent_test_dir(self, agent_slug: str, test_type: str = "openevals") -> Path:
        """Return path to bot_tests/<slug>/<test_type>/."""
        test_dir = self.bot_tests_dir / agent_slug / test_type
        if not test_dir.exists():
            raise FileNotFoundError(f"Test directory not found: {test_dir}")
        return test_dir


# ------------------------------------------------------------------ #
# Module-level singleton
# ------------------------------------------------------------------ #

_loader: Optional[AgentConfigLoader] = None


def get_loader() -> AgentConfigLoader:
    """Return the global AgentConfigLoader (lazy-initialized)."""
    global _loader
    if _loader is None:
        _loader = AgentConfigLoader()
    return _loader


def load_agent_config(agent_slug: str) -> AgentConfig:
    return get_loader().load_agent_config(agent_slug)


def load_agent_config_by_id(agent_id: str) -> AgentConfig:
    return get_loader().load_agent_config_by_id(agent_id)
