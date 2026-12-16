"""Guards local Compose AWS credential isolation between app and Kendra."""

from pathlib import Path

import yaml


COMPOSE = Path(__file__).with_name("docker-compose.local.yml")


def test_kendra_uses_mcp_profile_credentials_only() -> None:
    compose = yaml.safe_load(COMPOSE.read_text())
    services = compose["services"]

    for name in ("mcp-kendra", "mcp-kendra-v2"):
        environment = services[name]["environment"]
        assert environment["AWS_ACCESS_KEY_ID"] == "${MCP_AWS_ACCESS_KEY_ID}"
        assert environment["AWS_SECRET_ACCESS_KEY"] == "${MCP_AWS_SECRET_ACCESS_KEY}"
        assert environment["AWS_SESSION_TOKEN"] == "${MCP_AWS_SESSION_TOKEN:-}"

    for name in ("api", "agent"):
        environment = services[name]["environment"]
        assert environment["AWS_ACCESS_KEY_ID"] == "${AWS_ACCESS_KEY_ID}"
        assert environment["AWS_SECRET_ACCESS_KEY"] == "${AWS_SECRET_ACCESS_KEY}"