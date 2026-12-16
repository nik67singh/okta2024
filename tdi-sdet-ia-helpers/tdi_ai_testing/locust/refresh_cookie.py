#!/usr/bin/env python3
"""
Refreshes SESSION_COOKIE in Secrets Manager by running the headless auth flow
from a trusted machine before ECS tasks start. Called by deploy-locust.sh as a
deploy pre-step, and available as `tdi-locust refresh-cookie` for a manual
refresh when no instance is running.

A *running* Locust instance does not need this: the master refreshes its own
cookie on an interval and whenever the live cookie returns 401/403 (see
auth.ensure_fresh_session_cookie and locustfile._master_auth_refresh_loop).
This script covers the cold-start gap, where ECS workers would otherwise come
up before any cookie has been published.

Profile resolution (first match wins) mirrors config_loader / cli.py so the
same agent selection works everywhere:
  1. PROFILE_PATH             - explicit path to the agent's load_profile.yml
  2. LOCUST_CONFIG_PATH       - explicit path (config_loader convention)
  3. LOCUST_BASE_DIR/load_profile.yml
  4. bot_tests/<AGENT_NAME>/locust/load_profile.yml   (auto-discovered)

Optional auth overrides (each replaces the matching value from the profile's
`auth` block when set and non-empty) — `tdi-locust refresh-cookie --env <name>`
sets these from the selected environment:
  SECRET_NAME, COOKIE_NAME, AUTH_BASE_URL, LOGIN_URL, LOGIN_FLOW

Other env vars:
  AWS_REGION    - AWS region for Secrets Manager (default us-west-2)
"""
import boto3
import json
import os
import sys
import yaml

import tdi_ai_testing.locust.auth as _auth
from tdi_ai_testing.locust.auth import login
from tdi_ai_testing.locust.config_loader import load_env_overrides


def _resolve_profile_path() -> str:
    """Resolve the load_profile.yml path the same way cli.py does."""
    explicit = os.environ.get("PROFILE_PATH")
    if explicit:
        return explicit
    agent_name = os.environ.get("AGENT_NAME", "external_cs")
    locust_base_dir = os.environ.get("LOCUST_BASE_DIR", f"bot_tests/{agent_name}/locust")
    return os.environ.get("LOCUST_CONFIG_PATH", f"{locust_base_dir}/load_profile.yml")


# Pick up AGENT_NAME / LOCUST_BASE_DIR / LOCUST_CONFIG_PATH from .env.locust if
# present, exactly like the locustfiles do (real env always wins).
load_env_overrides()

profile_path = _resolve_profile_path()
region = os.environ.get("AWS_REGION", "us-west-2")

with open(profile_path) as f:
    profile = yaml.safe_load(f)

auth_config = profile.get("auth", {})

# Apply optional overrides from the environment (e.g. workflow inputs), each
# falling back to the value already in the profile when unset/blank.
for env_key, cfg_key in (
    ("SECRET_NAME", "secret_name"),
    ("COOKIE_NAME", "cookie_name"),
    ("AUTH_BASE_URL", "auth_base_url"),
    ("LOGIN_URL", "login_url"),
    ("LOGIN_FLOW", "login_flow"),
):
    override = os.environ.get(env_key)
    if override:
        auth_config[cfg_key] = override

secret_name = auth_config.get("secret_name", "")

if not secret_name:
    sys.exit(f"Secret name not found in config.")

client = boto3.client("secretsmanager", region_name=region)
secret = json.loads(client.get_secret_value(SecretId=secret_name)["SecretString"])

os.environ["TEST_USER_EMAIL"] = secret["TEST_USER_EMAIL"]
os.environ["TEST_USER_PASSWORD"] = secret["TEST_USER_PASSWORD"]

_auth.auth_config = auth_config

try:
    cookie_value = login()
except (RuntimeError, ValueError) as exc:
    sys.exit(f"Cookie auth failed: {exc}")
if not cookie_value:
    sys.exit(f"Cookie {auth_config.get('cookie_name')!r} not found after auth — check cookie_name in load_profile.yml")

secret["SESSION_COOKIE"] = cookie_value
client.put_secret_value(SecretId=secret_name, SecretString=json.dumps(secret))
print(f"✅ SESSION_COOKIE refreshed in {secret_name}")
