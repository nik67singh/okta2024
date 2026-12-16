"""
Shared conftest for generalised OpenEvals tests.

All shared test files under ``tdi_ai_testing/openevals/tests/`` import
fixtures defined here.  The ``--bot`` CLI flag (or ``BOT_NAME`` env-var)
selects an entry from ``agents_config.json`` by its ``bot_name`` field.

Usage
-----
    pytest tdi_ai_testing/openevals/tests/ --bot=test_agent --env=dev -v
    pytest tdi_ai_testing/openevals/tests/ --bot=ask_bt    --env=uat -v
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pytest

from tdi_ai_testing.openevals.fixtures import (
    HtmlReporter,
    configure_openevals_runtime,
)

# ── Path to the unified config ──────────────────────────────────────────────
_CONFIG_FILE = Path(__file__).resolve().parent.parent / "agents_config.json"

# ── Shared test-data directory ──────────────────────────────────────────────
_SHARED_TESTDATA_DIR = Path(__file__).resolve().parent / "testdata"


# ═══════════════════════════════════════════════════════════════════════════════
#  Bot config dataclass
# ═══════════════════════════════════════════════════════════════════════════════

@dataclass
class BotConfig:
    """Resolved runtime configuration for one bot/agent."""

    bot_name: str
    agent_id: str
    description: str
    endpoint: str
    graph_id: str
    deployment_name: str | None
    assistant_id: str
    environments: dict[str, dict[str, str]]
    env: str = "dev"

    # AWS / Bedrock defaults (overridable via env-vars)
    aws_region: str = ""
    aws_profile: str = ""
    bedrock_model_id: str = ""

    # LangSmith
    langsmith_project: str = ""
    langsmith_endpoint: str = ""

    # Single dataset per bot — CSV filename in environments[env].dataset,
    # langsmith_dataset is the fallback when no CSV is configured
    langsmith_dataset: str = ""
    eval_types: list[str] = field(default_factory=lambda: [
        "hallucination", "llm_judge", "semantic_similarity"
    ])

    # Quality gates
    quality_gate_thresholds: dict[str, float] = field(default_factory=lambda: {
        "correctness": 0.7, "faithfulness": 0.7,
        "helpfulness": 0.7, "relevance": 0.7,
    })
    hallucination_score_limits: dict[str, float] = field(default_factory=lambda: {
        "critical": 0.0, "high": 0.3, "medium": 0.5, "low": 0.7,
    })
    regression_tolerance: float = 0.10
    regression_baseline: dict[str, float] = field(default_factory=dict)

    # ── helpers ─────────────────────────────────────────────────────────
    def get_endpoint(self, env: str | None = None) -> str:
        env = env or self.env
        return (
            os.getenv("SMOKE_TEST_BASE_URL")
            or os.getenv("DEPLOYMENT_API_URL")
            or self.environments.get(env, {}).get("endpoint", self.endpoint)
        )

    def get_graph_id(self, env: str | None = None) -> str:
        env = env or self.env
        return self.environments.get(env, {}).get("graph_id", self.graph_id)

    def get_dataset_path(self, test_type: str = "openevals") -> "Path | None":
        """Return the absolute CSV path for the current env, or None (use LangSmith)."""
        filename = self.environments.get(self.env, {}).get("dataset")
        if not filename:
            return None
        project_root = Path(_CONFIG_FILE).resolve().parents[2]
        path = (
            project_root / "bot_tests" / self.bot_name
            / test_type / "testdata" / self.env / filename
        )
        return path if path.exists() else None


# ═══════════════════════════════════════════════════════════════════════════════
#  Config loader
# ═══════════════════════════════════════════════════════════════════════════════

def _load_agents_config() -> list[dict[str, Any]]:
    """Read the unified agents_config.json once."""
    if not _CONFIG_FILE.exists():
        raise FileNotFoundError(f"agents_config.json not found at {_CONFIG_FILE}")
    with open(_CONFIG_FILE, "r", encoding="utf-8") as fh:
        data = json.load(fh)
    if not isinstance(data, list):
        raise ValueError("agents_config.json must be a JSON array.")
    return data


def _find_bot_entry(bot_name: str) -> dict[str, Any]:
    """Locate the entry whose ``bot_name`` matches (case-insensitive)."""
    entries = _load_agents_config()
    normalised = bot_name.strip().lower()
    for entry in entries:
        if entry.get("bot_name", "").strip().lower() == normalised:
            return entry
    available = [e.get("bot_name") for e in entries]
    raise KeyError(
        f"Bot '{bot_name}' not found in agents_config.json. "
        f"Available bots: {available}"
    )


def build_bot_config(bot_name: str, env: str = "dev") -> BotConfig:
    """Build a ``BotConfig`` from the unified config file + env-vars."""

    entry = _find_bot_entry(bot_name)
    env_upper = env.upper()

    aws_region = os.getenv(
        f"AWS_REGION_{env_upper}",
        os.getenv("AWS_DEFAULT_REGION", "us-west-2"),
    )
    aws_profile = (
        os.getenv(f"AWS_PROFILE_{env_upper}")
        or os.getenv("AWS_PROFILE")
        or os.getenv("DEFAULT_AWS_PROFILE")
    )
    bedrock_model_id = os.getenv(
        f"BEDROCK_MODEL_ID_{env_upper}",
        os.getenv(
            "BEDROCK_MODEL_ID",
            entry.get("bedrock_model_id", "anthropic.claude-3-sonnet-20240229-v1:0"),
        ),
    )
    langsmith_project = (
        os.getenv(f"OPENEVALS_LANGSMITH_PROJECT_{env_upper}")
        or os.getenv(f"LANGSMITH_PROJECT_{env_upper}")
        or os.getenv("LANGCHAIN_PROJECT")
        or f"{entry['bot_name']}-openevals-{env}"
    )
    langsmith_endpoint = (
        os.getenv("LANGCHAIN_API_URL")
        or os.getenv("LANGCHAIN_ENDPOINT")
        or os.getenv("LANGSMITH_ENDPOINT")
        or "https://api.smith.langchain.com"
    )

    return BotConfig(
        bot_name=entry["bot_name"],
        agent_id=entry.get("agent_id", ""),
        description=entry.get("description", ""),
        endpoint=entry.get("environments", {}).get(env, {}).get("endpoint", ""),
        graph_id=entry.get("environments", {}).get(env, {}).get("graph_id", ""),
        deployment_name=entry.get("deployment_name"),
        assistant_id=entry.get("assistant_id", ""),
        environments=entry.get("environments", {}),
        env=env,
        aws_region=aws_region,
        aws_profile=aws_profile,
        bedrock_model_id=bedrock_model_id,
        langsmith_project=langsmith_project,
        langsmith_endpoint=langsmith_endpoint,
        langsmith_dataset=entry.get("langsmith_dataset") or "",
        eval_types=entry.get("eval_types", ["hallucination", "llm_judge", "semantic_similarity"]),
    )


# ═══════════════════════════════════════════════════════════════════════════════
#  Dataset helpers
# ═══════════════════════════════════════════════════════════════════════════════

def load_bot_dataset(
    bot_name: str,
    env: str = "dev",
    test_type: str = "openevals",
) -> "list[dict[str, Any]] | str":
    """Load the bot's single general dataset.

    Resolution order
    ----------------
    1. CSV at ``bot_tests/<bot>/openevals/testdata/<env>/<filename>``
       → returns ``list[dict]`` (one dict per CSV row).
    2. ``langsmith_dataset`` name from agents_config.json
       → returns ``str`` (the LangSmith dataset name; caller fetches it).

    Raises
    ------
    FileNotFoundError
        When neither a CSV nor a LangSmith dataset is configured.
    """
    import csv as _csv

    cfg_entry = _find_bot_entry(bot_name)
    project_root = Path(__file__).resolve().parent.parent.parent.parent

    filename = cfg_entry.get("environments", {}).get(env, {}).get("dataset")
    if filename:
        csv_path = (
            project_root / "bot_tests" / bot_name
            / test_type / "testdata" / env / filename
        )
        if csv_path.exists():
            with csv_path.open("r", encoding="utf-8-sig", newline="") as fh:
                return [dict(row) for row in _csv.DictReader(fh)]

    langsmith_name = cfg_entry.get("langsmith_dataset") or ""
    if langsmith_name:
        return langsmith_name  # caller is responsible for fetching from LangSmith

    raise FileNotFoundError(
        f"No dataset configured for bot='{bot_name}', env='{env}'. "
        f"Set environments.{env}.dataset (CSV filename) or langsmith_dataset "
        f"in agents_config.json."
    )


# ═══════════════════════════════════════════════════════════════════════════════
#  LangSmith live-dataset helpers
# ═══════════════════════════════════════════════════════════════════════════════

def fetch_langsmith_dataset_examples(bot_config: "BotConfig") -> list[dict[str, Any]]:
    """Fetch examples from the LangSmith dataset named in ``bot_config``.

    Resolution
    ----------
    * Uses ``bot_config.langsmith_dataset`` as the dataset name.
    * Always fetches the current head of the dataset.
    * Raises ``pytest.skip`` when the dataset name is not configured or the
      LangSmith API key is absent so that tests are skipped gracefully.

    Returns
    -------
    list[dict]
        Each dict has at least ``inputs`` (dict), and optionally ``outputs``
        (dict) and ``metadata`` (dict) keys — mirrors the LangSmith
        ``Example`` schema.
    """
    dataset_name = bot_config.langsmith_dataset
    if not dataset_name:
        pytest.skip(
            f"Bot '{bot_config.bot_name}' has no langsmith_dataset configured — "
            "skipping live LangSmith dataset test."
        )

    client = make_langsmith_client(bot_config)

    try:
        examples_iter = client.list_examples(dataset_name=dataset_name)
        rows = list(examples_iter)
    except Exception as exc:
        pytest.skip(f"Failed to fetch dataset '{dataset_name}' from LangSmith: {exc}")

    if not rows:
        pytest.skip(f"Dataset '{dataset_name}' returned 0 examples — nothing to judge.")

    def _as_str(value: Any) -> str:
        if value is None:
            return ""
        text = str(value).strip()
        return text

    normalized_rows: list[dict[str, Any]] = []
    valid_judges = {"helpfulness", "correctness", "faithfulness", "relevance", "conciseness"}

    for ex in rows:
        raw_inputs = ex.inputs or {}
        raw_outputs = ex.outputs or {}
        raw_metadata = ex.metadata or {}

        question = ""
        for key in ("question", "input", "query", "prompt", "inputs"):
            question = _as_str(raw_inputs.get(key))
            if question:
                break

        # Resolve reference output while avoiding judge-result payloads.
        reference = ""
        for key in ("reference_outputs", "reference", "expected"):
            reference = _as_str(raw_outputs.get(key)) or _as_str(raw_inputs.get(key)) or _as_str(raw_metadata.get(key))
            if reference:
                break

        if not reference:
            if not ({"key", "score", "comment"} & set(raw_outputs.keys())):
                for key in ("output", "answer", "response", "outputs"):
                    reference = _as_str(raw_outputs.get(key))
                    if reference:
                        break

        if not reference:
            for key in ("output", "answer", "response", "outputs"):
                reference = _as_str(raw_inputs.get(key))
                if reference:
                    break

        metadata = dict(raw_metadata)
        if "judge_type" not in metadata:
            judge_from_outputs = _as_str(raw_outputs.get("key")).lower()
            if judge_from_outputs in valid_judges:
                metadata["judge_type"] = judge_from_outputs

        normalized_rows.append(
            {
                "inputs": {"input": question} if question else (raw_inputs or {}),
                "outputs": {"reference": reference} if reference else {},
                "metadata": metadata,
                # preserve the original Example id for evaluate() experiment linking
                "_example_id": str(ex.id) if ex.id else None,
            }
        )

    return normalized_rows


def make_langsmith_client(bot_config: "BotConfig | None" = None):
    """Create a LangSmith Client, handling self-signed / SSL-bypass scenarios.

    Reads connection settings from env-vars in the following priority order:

    API URL   : LANGCHAIN_ENDPOINT (http preferred over https when SSL is off)
                → LANGSMITH_ENDPOINT → LANGCHAIN_API_URL
    API KEY   : LANGSMITH_API_KEY → LANGCHAIN_API_KEY
    SSL verify: disabled when LANGSMITH_VERIFY_SSL=false (any case)
    """
    import requests as _requests  # noqa: PLC0415
    from langsmith import Client  # noqa: PLC0415

    api_key = (
        os.getenv("LANGSMITH_API_KEY")
        or os.getenv("LANGCHAIN_API_KEY")
    )

    # Prefer the plain-http endpoint when SSL verification is disabled,
    # falling back to https endpoints.
    verify_ssl = os.getenv("LANGSMITH_VERIFY_SSL", "true").lower() not in ("false", "0", "no")
    api_url = None
    if not verify_ssl:
        # Use the http endpoint to avoid SSL negotiation entirely
        api_url = (
            os.getenv("LANGCHAIN_ENDPOINT")          # http://...
            or os.getenv("LANGSMITH_ENDPOINT")        # https://... (verify will be patched)
            or os.getenv("LANGCHAIN_API_URL")
        )
    else:
        api_url = (
            os.getenv("LANGCHAIN_API_URL")
            or os.getenv("LANGSMITH_ENDPOINT")
            or os.getenv("LANGCHAIN_ENDPOINT")
        )

    session = _requests.Session()
    if not verify_ssl:
        import urllib3 as _urllib3  # noqa: PLC0415
        _urllib3.disable_warnings(_urllib3.exceptions.InsecureRequestWarning)
        session.verify = False

    try:
        if api_url:
            return Client(api_key=api_key, api_url=api_url, session=session)
        return Client(api_key=api_key, session=session)
    except Exception as exc:
        pytest.skip(f"Could not create LangSmith client: {exc}")


# ── legacy shim kept for any direct callers ──────────────────────────────────
def langsmith_client(**kwargs):
    """Thin wrapper that defers LangSmith import to call-time."""
    from langsmith import Client  # noqa: PLC0415
    return Client(**kwargs)


# ═══════════════════════════════════════════════════════════════════════════════
#  Pytest CLI hook
# ═══════════════════════════════════════════════════════════════════════════════

def pytest_addoption(parser):
    """Register --bot CLI option for selecting the bot config."""
    try:
        parser.addoption(
            "--bot",
            action="store",
            default=None,
            help="Bot name to load from agents_config.json (e.g., test_agent, ask_bt).",
        )
    except ValueError:
        # Already registered by another conftest
        pass

    try:
        parser.addoption(
            "--env",
            action="store",
            default="dev",
            help="Environment to use (dev, uat, prod). Default: dev.",
        )
    except ValueError:
        pass


# ═══════════════════════════════════════════════════════════════════════════════
#  Fixtures
# ═══════════════════════════════════════════════════════════════════════════════

def _resolve_bot_name(config) -> str:
    """Resolve bot name from CLI flag → env-var → default."""
    return (
        config.getoption("--bot", default=None)
        or os.getenv("BOT_NAME")
        or os.getenv("AGENT_KEY")
        or "test_agent"
    )


def _resolve_env(config) -> str:
    return (
        config.getoption("--env", default=None)
        or os.getenv("TEST_ENV")
        or os.getenv("DEPLOY_ENV")
        or "dev"
    )


@pytest.fixture(scope="session")
def bot_name(request) -> str:
    """Return the selected bot name."""
    return _resolve_bot_name(request.config)


@pytest.fixture(scope="session")
def bot_config(request) -> BotConfig:
    """Build and return the BotConfig for the selected bot + env."""
    name = _resolve_bot_name(request.config)
    env = _resolve_env(request.config)
    cfg = build_bot_config(name, env)

    # Apply runtime env-vars (LangSmith, AWS, Bedrock)
    configure_openevals_runtime(cfg)
    return cfg


@pytest.fixture(scope="session")
def bot_agent_id(bot_config) -> str:
    return bot_config.agent_id


@pytest.fixture(scope="session")
def bot_endpoint(bot_config) -> str:
    return bot_config.get_endpoint()


@pytest.fixture(scope="session")
def bot_graph_id(bot_config) -> str:
    return bot_config.get_graph_id()


@pytest.fixture(scope="session")
def bot_description(bot_config) -> str:
    return bot_config.description


@pytest.fixture(scope="session")
def bot_dataset_path(bot_config) -> "Path | None":
    """Resolved CSV path for the current bot+env, or None (use LangSmith)."""
    return bot_config.get_dataset_path()


@pytest.fixture(scope="session")
def bot_langsmith_dataset(bot_config) -> str:
    """LangSmith dataset name fallback, or empty string if not configured."""
    return bot_config.langsmith_dataset


@pytest.fixture(scope="session")
def bot_env(bot_config) -> str:
    return bot_config.env


@pytest.fixture(scope="session")
def bedrock_model(bot_config) -> str:
    return bot_config.bedrock_model_id


@pytest.fixture(scope="session")
def skip_if_no_api_key(bot_config):
    """Skip test if AWS credentials are unavailable."""
    import boto3
    try:
        # Prefer explicit env-var credentials (e.g. from CI/CD or exported session)
        # over profile-based auth which may not exist locally.
        access_key = os.getenv("AWS_ACCESS_KEY_ID")
        secret_key = os.getenv("AWS_SECRET_ACCESS_KEY")
        session_token = os.getenv("AWS_SESSION_TOKEN")
        if access_key and secret_key:
            # Temporarily remove AWS_PROFILE so boto3 doesn't try to resolve
            # a named profile that may not exist locally.
            saved_profile = os.environ.pop("AWS_PROFILE", None)
            try:
                session = boto3.Session(
                    aws_access_key_id=access_key,
                    aws_secret_access_key=secret_key,
                    aws_session_token=session_token,
                    region_name=bot_config.aws_region,
                )
                sts = session.client("sts")
                sts.get_caller_identity()
            finally:
                if saved_profile is not None:
                    os.environ["AWS_PROFILE"] = saved_profile
        elif bot_config.aws_profile:
            session = boto3.Session(
                profile_name=bot_config.aws_profile,
                region_name=bot_config.aws_region,
            )
            sts = session.client("sts")
            sts.get_caller_identity()
        else:
            session = boto3.Session(region_name=bot_config.aws_region)
            sts = session.client("sts")
            sts.get_caller_identity()
    except Exception as exc:
        pytest.skip(f"AWS credentials not available: {exc}")


@pytest.fixture
def html_report(request):
    """Provide an HTML reporter for enriched pytest-html output."""
    return HtmlReporter(request.node)


# ── Callable config getter (for evaluators that need a function) ─────────
_CACHED_CONFIG: BotConfig | None = None


def get_test_config(env: str | None = None, agent_key: str | None = None) -> BotConfig:
    """Function-style config accessor used by evaluator builders.

    When called without arguments inside a test session, returns the
    session-scoped config already built by the ``bot_config`` fixture.
    """
    global _CACHED_CONFIG
    if _CACHED_CONFIG is not None and env is None and agent_key is None:
        return _CACHED_CONFIG
    bot = agent_key or os.getenv("BOT_NAME") or os.getenv("AGENT_KEY") or "test_agent"
    resolved_env = env or os.getenv("TEST_ENV") or "dev"
    return build_bot_config(bot, resolved_env)


@pytest.fixture(scope="session", autouse=True)
def _cache_bot_config(bot_config):
    """Cache the session config so ``get_test_config()`` works without args."""
    global _CACHED_CONFIG
    _CACHED_CONFIG = bot_config
    yield
    _CACHED_CONFIG = None


# ═══════════════════════════════════════════════════════════════════════════════
#  eval_types → test file selection
# ═══════════════════════════════════════════════════════════════════════════════

# Maps every valid eval_type string (from agents_config.json) to the stem of
# the test file that implements it.  Tests whose module stem is in this dict
# but whose eval_type is NOT in bot_config.eval_types are deselected at
# collection time — no --eval-types CLI flag required.
EVAL_TYPE_FILES: dict[str, str] = {
    "hallucination":       "test_hallucination_stress",
    "llm_judge":           "test_llm_as_judge_evaluator",
    "semantic_similarity": "test_semantic_similarity_evaluator",
    "exact_match":         "test_exactmatch_evaluator",
    "rag":                 "test_rag_evaluators",
    "trajectory":          "test_trajectory_evaluator",
    "code":                "test_code_evaluator",
    "string":              "test_string_evaluators",
    "ab_test":             "test_multi_model_ab",
}

# Reverse map: file stem → eval_type, built once at import time.
_FILE_TO_EVAL_TYPE: dict[str, str] = {v: k for k, v in EVAL_TYPE_FILES.items()}


def pytest_collection_modifyitems(config, items):
    """Deselect evaluator test files not listed in the bot's eval_types.

    If eval_types is empty or not set, all tests are collected as normal.
    Tests in files that are not part of the EVAL_TYPE_FILES registry (e.g.
    shared utility tests) are always kept.
    """
    bot_name = _resolve_bot_name(config)
    env = _resolve_env(config)

    try:
        bot_cfg = build_bot_config(bot_name, env)
    except Exception:
        return  # config not resolvable at collection time — skip filtering

    allowed: set[str] = set(bot_cfg.eval_types or [])
    if not allowed:
        return  # no eval_types configured → run everything

    # Build the set of file stems that are allowed to run.
    allowed_file_stems = {
        EVAL_TYPE_FILES[et] for et in allowed if et in EVAL_TYPE_FILES
    }

    selected, deselected = [], []
    for item in items:
        stem = Path(item.fspath).stem  # e.g. "test_hallucination_stress"
        if stem in _FILE_TO_EVAL_TYPE and stem not in allowed_file_stems:
            deselected.append(item)
        else:
            selected.append(item)

    if deselected:
        config.hook.pytest_deselected(items=deselected)
        items[:] = selected
