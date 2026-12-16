"""
Loads and validates an agent's load_profile.yml, applies schema defaults, and resolves
the agent's query module into the query_strategies registry.
"""
import importlib.util
import os
import sys

from dotenv import load_dotenv
from jsonschema import validate
from pathlib import Path
import yaml
import json

_LOCUST_DIR = Path(__file__).parent
_SCHEMA_PATH = _LOCUST_DIR / 'load_profile.schema.yml'


def load_env_overrides() -> None:
    """Load AGENT_NAME / LOCUST_BASE_DIR / LOCUST_CONFIG_PATH (and any other
    variable a user wants pinned) from a file instead of requiring them to be
    exported in every shell/CI invocation.

    Runs once at import time, before any of the locustfiles read
    these via os.environ.get(...). Never overrides a variable already present
    in the real environment (load_dotenv's default override=False), so an
    explicit `AGENT_NAME=x locust ...` on the command line always wins over
    whatever is in the file.

    Resolution order for which file to load — first match wins:
      1. $LOCUST_ENV_FILE, if set — an explicit path
      2. ./.env.locust — relative to the caller's current working directory
    """
    explicit = os.environ.get("LOCUST_ENV_FILE")
    candidates = [Path(explicit)] if explicit else []
    candidates += [Path.cwd() / ".env.locust"]

    for candidate in candidates:
        if candidate.is_file():
            load_dotenv(candidate, override=True)
            print(f"[config_loader] Loaded Locust env overrides from {candidate}", file=sys.stderr)
            return


load_env_overrides()

def _load_schema() -> dict:
    with open(_SCHEMA_PATH, 'r') as f:
        return yaml.safe_load(f)


def get_slack_modes() -> list:
    """Return the allowed Slack notification modes, read from the schema's
    reporting/slack/mode enum. Auto-discovered so the UI/dropdowns stay in sync
    with the schema instead of hardcoding the list.
    """
    schema = _load_schema()
    return (
        schema
        .get("properties", {})
        .get("reporting", {})
        .get("properties", {})
        .get("slack", {})
        .get("properties", {})
        .get("mode", {})
        .get("enum", [])
    )


def get_auth_modes() -> list:
    """Return the allowed authentication modes.
    """
    schema = _load_schema()
    return (
        schema
        .get("properties", {})
        .get("auth", {})
        .get("properties", {})
        .get("method", {})
        .get("enum", [])
    )


def load_profile(profile_path: str) -> dict:
    with open(profile_path, 'r') as f:
        profile = yaml.safe_load(f)

    return validate_profile(profile)


def validate_profile(profile: dict) -> dict:
    """Validate a load-profile dict against the schema, filling in defaults.

    Shared by load_profile() (reading the local YAML file) and callers that load a
    profile from elsewhere (e.g. S3), so both paths get identical validation.
    """
    with open(_SCHEMA_PATH, 'r') as f:
        schema = yaml.safe_load(f)

    validate(profile, schema)

    if not profile.get("reporting", {}).get("bucket", ""):
        if not profile.get("reporting", {}):
            profile["reporting"] = {}
        default_bucket = schema["properties"]["reporting"]["properties"]["bucket"]["default"]
        profile["reporting"]["bucket"] = f"{default_bucket}-{profile['agent']['slug']}"

    profile = import_defaults(profile, schema)

    if profile["ip_spoofing"]["address"]["network_3_min"] > profile["ip_spoofing"]["address"]["network_3_max"]:
        raise ValueError('network_3_max must be greater than or equal to network_3_min (ip_spoofing/address)')

    if profile["ip_spoofing"]["address"]["host_min"] > profile["ip_spoofing"]["address"]["host_max"]:
        raise ValueError('host_max must be greater than or equal to host_min (ip_spoofing/address)')

    return profile

def import_defaults(data: dict, schema: dict) -> dict:
    props = schema.get("properties", {})
    for key, subschema in props.items():
        if key not in data:
            if "default" in subschema:
                data[key] = subschema["default"]
            elif subschema.get("type") == "object" and "properties" in subschema:
                nested = import_defaults({}, subschema)
                if nested:
                    data[key] = nested
                continue  # recursion already ran inside import_defaults({}, subschema)

        val = data.get(key)
        if isinstance(val, dict):
            import_defaults(val, subschema)
        elif isinstance(val, list):
            item_schema = subschema.get("items", {})
            if item_schema.get("type") == "object" and "properties" in item_schema:
                for item in val:
                    if isinstance(item, dict):
                        import_defaults(item, item_schema)
    return data

def get_queries(path: str, agent_name: str) -> list:
    locust_base_dir = os.environ.get("LOCUST_BASE_DIR", f"bot_tests/{agent_name}/locust")
    resolved = os.environ.get("QUERIES_PATH") or f"{locust_base_dir}/{path}"
    with open(resolved, "r") as f:
        return json.load(f)

def load_query_module(config: dict, agent_name: str) -> None:
    """Load and register the agent's query module from config["agent"]["query_methods"]."""
    path = config["agent"]["query_methods"]

    resolved_path = os.environ.get("QUERY_METHODS_PATH")
    
    if resolved_path is None:
        locust_base_dir = os.environ.get("LOCUST_BASE_DIR", f"bot_tests/{agent_name}/locust")
        resolved_path = f"{locust_base_dir}/{path}"

    from tdi_ai_testing.locust.query_strategies import register
    spec = importlib.util.spec_from_file_location("_agent_query_methods", resolved_path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    register(config["agent"]["slug"], mod)
