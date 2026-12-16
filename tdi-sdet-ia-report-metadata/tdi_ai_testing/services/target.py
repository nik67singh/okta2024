"""Generic service-target resolution — no product URLs or names live here.

Precedence in :func:`resolve_target` (first hit wins):

1. A consumer-defined ``service_target`` pytest fixture override — ordinary
   pytest fixture shadowing, nothing to implement here.
2. ``SERVICE_TARGET_CONFIG`` env var → path to a JSON/YAML file.
3. ``secret_name`` (if the caller passes one) → AWS Secrets Manager.
4. Generic env vars — ``{NAME}_BASE_URL``/``{NAME}_MCP_URL``, then
   ``SERVICE_BASE_URL``/``SERVICE_MCP_URL``.
5. Nothing found → ``ServiceTargetNotConfigured``.
"""

from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, Optional

from tdi_ai_testing.services.errors import ServiceTargetNotConfigured

_ENV_VAR_PATTERN = re.compile(r"\$\{([A-Za-z_][A-Za-z0-9_]*)\}")


@dataclass
class ServiceTarget:
    """Resolved connection details for one service under test."""

    name: str
    base_url: Optional[str] = None
    mcp_url: Optional[str] = None
    headers: Dict[str, str] = field(default_factory=dict)
    timeout_s: float = 30.0
    verify_tls: bool = True


def _interpolate_env(value: Any) -> Any:
    """Recursively substitute ``${VAR}`` in strings/dicts/lists with env values."""
    if isinstance(value, str):
        def _replace(match: re.Match) -> str:
            var_name = match.group(1)
            if var_name not in os.environ:
                raise ValueError(
                    f"SERVICE_TARGET_CONFIG references '${{{var_name}}}', but that "
                    "environment variable is not set."
                )
            return os.environ[var_name]

        return _ENV_VAR_PATTERN.sub(_replace, value)
    if isinstance(value, dict):
        return {k: _interpolate_env(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_interpolate_env(v) for v in value]
    return value


def _load_config_file(path: Path) -> dict:
    if not path.exists():
        raise ValueError(f"SERVICE_TARGET_CONFIG points to a file that does not exist: {path}")

    suffix = path.suffix.lower()
    text = path.read_text(encoding="utf-8")

    if suffix == ".json":
        raw = json.loads(text)
    elif suffix in (".yaml", ".yml"):
        try:
            import yaml
        except ImportError as exc:
            raise ValueError(
                f"SERVICE_TARGET_CONFIG points to a YAML file ({path}) but pyyaml "
                "is not installed. Install pyyaml or use a .json config file instead."
            ) from exc
        raw = yaml.safe_load(text)
    else:
        raise ValueError(
            f"SERVICE_TARGET_CONFIG has an unsupported extension ({path.suffix!r}); "
            "expected .json, .yaml, or .yml."
        )

    return _interpolate_env(raw)


def _target_from_mapping(name: str, data: dict) -> ServiceTarget:
    return ServiceTarget(
        name=name,
        base_url=data.get("base_url"),
        mcp_url=data.get("mcp_url"),
        headers=data.get("headers") or {},
        timeout_s=float(data.get("timeout_s", 30.0)),
        verify_tls=bool(data.get("verify_tls", True)),
    )


def resolve_target(name: str, *, secret_name: Optional[str] = None) -> ServiceTarget:
    """Resolve a :class:`ServiceTarget` for ``name`` using the tiered precedence above.

    Raises
    ------
    ServiceTargetNotConfigured
        If no tier below the fixture-override tier has a target for ``name``.
    """
    # Tier 2 — SERVICE_TARGET_CONFIG file. Presence of the env var is itself the
    # "hit" signal for this tier: a pointed-to file that's missing, unparseable,
    # or missing pyyaml raises a clear error rather than silently falling through
    # to weaker tiers — the caller explicitly pointed us at this file.
    config_path = os.getenv("SERVICE_TARGET_CONFIG")
    if config_path:
        raw = _load_config_file(Path(config_path))
        if not isinstance(raw, dict):
            raise ValueError("SERVICE_TARGET_CONFIG must contain a mapping.")
        if isinstance(raw.get(name), dict):
            section = raw[name]
        elif any(key in raw for key in ("base_url", "mcp_url", "headers", "timeout_s", "verify_tls")):
            section = raw
        else:
            raise ServiceTargetNotConfigured(
                f"Target '{name}' is not defined in SERVICE_TARGET_CONFIG ({config_path})."
            )
        return _target_from_mapping(name, section)

    # Tier 3 — AWS Secrets Manager. Unlike tier 2, an unresolvable secret_name
    # (wrong name, AWS error, empty secret) falls through to tier 4 rather than
    # raising — this tier is a convenience default, not an explicit file pointer,
    # so a local env-var override should still get a chance to work.
    if secret_name:
        from tdi_ai_testing.aws.secret_manager_helper import SecretManagerHelper

        secrets = SecretManagerHelper().fetch_secrets([secret_name])
        if secrets.get("BASE_URL") or secrets.get("MCP_URL"):
            headers = {}
            if secrets.get("AUTH_HEADER_NAME") and secrets.get("AUTH_TOKEN"):
                headers = {secrets["AUTH_HEADER_NAME"]: secrets["AUTH_TOKEN"]}
            timeout_s = float(secrets["TIMEOUT_S"]) if secrets.get("TIMEOUT_S") else 30.0
            return ServiceTarget(
                name=name,
                base_url=secrets.get("BASE_URL"),
                mcp_url=secrets.get("MCP_URL"),
                headers=headers,
                timeout_s=timeout_s,
            )

    # Tier 4 — generic env vars, name-prefixed first.
    prefix = name.upper()
    base_url = os.getenv(f"{prefix}_BASE_URL") or os.getenv("SERVICE_BASE_URL")
    mcp_url = os.getenv(f"{prefix}_MCP_URL") or os.getenv("SERVICE_MCP_URL")
    if base_url or mcp_url:
        return ServiceTarget(name=name, base_url=base_url, mcp_url=mcp_url, headers={})

    # Tier 5 — nothing configured.
    raise ServiceTargetNotConfigured(
        f"No target configuration found for service '{name}'. Set SERVICE_TARGET_CONFIG, "
        f"pass secret_name=... to resolve_target(), or set {prefix}_BASE_URL/"
        f"{prefix}_MCP_URL (or SERVICE_BASE_URL/SERVICE_MCP_URL)."
    )
