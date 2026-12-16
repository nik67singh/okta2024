# Locust distributed load test — master + N workers
#
# Usage (from repo root):
#   AGENT_NAME=<AGENT_NAME> python tdi_ai_testing/locust/docker_compose.py up
#
#   # Web UI at http://localhost:<WEB_UI_PORT>/<AGENT_SLUG>/

import argparse, os, subprocess, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parents[2]))

from tdi_ai_testing.locust.config_loader import get_queries, load_profile
from tdi_ai_testing.locust.s3 import S3_QUERIES_KEY, load_queries as s3_load_queries

agent_name = os.environ.get("AGENT_NAME", "external_cs")
locust_base_dir = os.environ.get("LOCUST_BASE_DIR", f"bot_tests/{agent_name}/locust")
config_path = os.environ.get("LOCUST_CONFIG_PATH", f"{locust_base_dir}/load_profile.yml")
profile = load_profile(config_path)

_parser = argparse.ArgumentParser(add_help=False)
_parser.add_argument("--config-queries", action="store_true", default=False)
_known, _remaining = _parser.parse_known_args(sys.argv[1:])

if _known.config_queries:
    _bucket = profile["reporting"]["bucket"]
    _local = get_queries(profile["queries_source"], agent_name)
    s3_load_queries(_bucket, _local, force_sync=True)
    print(f"Synced {len(_local)} queries → s3://{_bucket}/{S3_QUERIES_KEY}")

env = os.environ.copy()
env["AGENT_NAME"]  = agent_name
env["AGENT_SLUG"]  = profile["agent"]["slug"]
env["LOCUST_HOST"] = profile["agent"]["host"]

healthcheck = profile["distributed"]["healthcheck"]
env["HEALTHCHECK_INTERVAL"] = str(healthcheck["interval"])
env["HEALTHCHECK_TIMEOUT"]  = str(healthcheck["timeout"])
env["HEALTHCHECK_RETRIES"]  = str(healthcheck["retries"])

external_ports = profile["distributed"]["external_ports"]
env["WEB_UI_PORT"] = str(external_ports["web_ui"])
env["WORKER_COMMUNICATION_PORT"] = str(external_ports["worker_communication"])

env["WORKER_REPLICAS"] = str(profile["distributed"]["worker_replicas"])

env["QUERIES_SOURCE"] = profile["queries_source"]

# Build context is the caller's cwd (expected to contain bot_tests/<agent>/...),
# not this package's install location — so the image can be built outside this repo.
env["BUILD_CONTEXT"] = os.getcwd()
env["LOCUST_DOCKERFILE"] = str(Path(__file__).parent / "Dockerfile.locust")

# Second, named build context pointing at wherever tdi_ai_testing is actually
# installed right now (this script is part of it) — the Dockerfile copies the
# framework from here instead of pip-installing it from a registry, so the
# build always matches what's running and needs no network access.
env["TDI_AI_TESTING_SRC"] = str(Path(__file__).parents[1])

subprocess.run(
    ["docker", "compose",
     "-f", str(Path(__file__).parent / "docker-compose.locust.yml"),
     *_remaining],
    env=env,
    check=True,
)
