"""
MCP Guardrail — rate limiting and secret detection for MCP tool calls.

Uses LiteLLM's native CustomGuardrail framework with `pre_mcp_call` mode.
Blocks write operations that contain secrets/credentials and enforces
per-user rate limits on write operations.
"""

import os
import time
from typing import Literal

from litellm.integrations.custom_guardrail import CustomGuardrail
from litellm.types.utils import GenericGuardrailAPIInputs
from litellm._logging import verbose_proxy_logger

MCP_RATE_LIMIT_WRITES = int(os.environ.get("MCP_RATE_LIMIT_WRITES", "30"))
MCP_RATE_LIMIT_WINDOW_SECONDS = int(os.environ.get("MCP_RATE_LIMIT_WINDOW_SECONDS", "60"))
MCP_SECRET_DETECTION_ENABLED = os.environ.get("MCP_SECRET_DETECTION_ENABLED", "true").lower() == "true"

# ---------------------------------------------------------------------------
# Write/Read operation classification
# ---------------------------------------------------------------------------
_WRITE_TOKENS = frozenset({
    "send", "create", "post", "write", "update", "delete", "upload",
    "put", "draft", "reply", "remove", "insert", "add", "modify",
    "move", "rename", "copy", "set", "manage", "transition", "batch",
    "append", "export", "import",
})
_READ_OVERRIDES = frozenset({
    "get_drive_file_download_url",
    "download_chat_attachment",
    "get_gmail_attachment_content",
})
_WRITE_OVERRIDES = frozenset({
    "browser_click",
    "browser_type",
    "browser_fill_form",
    "browser_file_upload",
    "browser_drag",
    "browser_press_key",
    "browser_select_option",
    "browser_handle_dialog",
    "litellm_increase_user_limit",
})


def _is_write_operation(tool_name: str) -> bool:
    """Classify a tool call as write (True) or read (False)."""
    if not tool_name:
        return False
    name_lower = tool_name.lower()

    if name_lower in _READ_OVERRIDES:
        return False
    if name_lower in _WRITE_OVERRIDES or any(
        name_lower.endswith(f"-{override}") for override in _WRITE_OVERRIDES
    ):
        return True

    # Strip server prefix (e.g. "google-send_gmail_message" -> "send_gmail_message")
    parts = name_lower.split("-", 1)
    check_name = parts[-1] if len(parts) > 1 else name_lower

    # Token-based matching: split on "_" and check first token
    tokens = check_name.split("_")
    return tokens[0] in _WRITE_TOKENS


# ---------------------------------------------------------------------------
# Secret Detection via detect-secrets (Yelp)
# ---------------------------------------------------------------------------
_DETECTORS = None

# All lowercase — compared via field_name.lower()
_SKIP_FIELDS = frozenset({
    "body", "html_text", "text", "content", "description", "notes",
    "html_notes", "message_text", "comment_body", "commentbody",
    "new_source", "source", "code", "function",
})


def _init_detectors():
    """Lazy-initialize detect-secrets plugins."""
    global _DETECTORS
    if _DETECTORS is not None:
        return _DETECTORS

    try:
        from detect_secrets.plugins.aws import AWSKeyDetector
        from detect_secrets.plugins.basic_auth import BasicAuthDetector
        try:
            from detect_secrets.plugins.high_entropy_strings import (
                Base64HighEntropyString, HexHighEntropyString,
            )
        except ImportError:
            from detect_secrets.plugins.high_entropy_string import (
                Base64HighEntropyString, HexHighEntropyString,
            )
        from detect_secrets.plugins.jwt import JwtTokenDetector
        from detect_secrets.plugins.keyword import KeywordDetector
        from detect_secrets.plugins.private_key import PrivateKeyDetector
        from detect_secrets.plugins.slack import SlackDetector

        _DETECTORS = [
            AWSKeyDetector(),
            BasicAuthDetector(),
            Base64HighEntropyString(limit=4.5),
            HexHighEntropyString(limit=3.0),
            JwtTokenDetector(),
            KeywordDetector(),
            PrivateKeyDetector(),
            SlackDetector(),
        ]

        # Optional plugins (may not exist in all versions)
        try:
            from detect_secrets.plugins.github_token import GitHubTokenDetector
            _DETECTORS.append(GitHubTokenDetector())
        except ImportError:
            pass

        verbose_proxy_logger.info(
            f"[mcp-guardrail] detect-secrets initialized with {len(_DETECTORS)} plugins"
        )
    except ImportError as exc:
        verbose_proxy_logger.error(
            f"[mcp-guardrail] detect-secrets not installed, secret detection disabled: {exc}"
        )
        _DETECTORS = []

    return _DETECTORS


def _scan_for_secrets(value: str) -> list:
    """
    Scan a string for secrets using detect-secrets plugins.
    Returns list of (secret_type, detail) tuples. Never stores raw secret material.
    """
    detectors = _init_detectors()
    if not detectors:
        return []

    findings = []
    for detector in detectors:
        try:
            results = detector.analyze_line(
                filename="mcp_tool_input",
                line=value,
                line_number=0,
            )
            for secret in results:
                findings.append((secret.type, f"len={len(value)}"))
        except Exception:
            continue

    return findings


def _scan_tool_input(tool_input: dict) -> list:
    """
    Scan tool_input for secrets, skipping content fields.
    Returns on first finding — the guardrail blocks on any match.
    """
    findings = []

    def _scan_value(value, path="", field_name=""):
        if findings:
            return
        if field_name.lower() in _SKIP_FIELDS:
            return
        if isinstance(value, str) and len(value) >= 8:
            for secret_type, detail in _scan_for_secrets(value):
                findings.append((path, secret_type, detail))
                return
        elif isinstance(value, dict):
            for k, v in value.items():
                _scan_value(v, f"{path}.{k}" if path else k, field_name=k)
                if findings:
                    return
        elif isinstance(value, (list, tuple)):
            for i, item in enumerate(value):
                _scan_value(item, f"{path}[{i}]", field_name=field_name)
                if findings:
                    return

    _scan_value(tool_input)
    return findings


# ---------------------------------------------------------------------------
# Rate Limiting (async Redis/Valkey)
# ---------------------------------------------------------------------------
_redis_client = None
_redis_init_failed = False
_redis_retry_after = 0.0
_REDIS_RETRY_COOLDOWN = 60  # seconds before retrying after failure

# Lua script for atomic increment-and-expire (no TTL race)
_RATE_LIMIT_LUA = """
local count = redis.call('INCR', KEYS[1])
if count == 1 then
    redis.call('EXPIRE', KEYS[1], ARGV[1])
end
return count
"""


def _get_redis():
    """Lazy-initialize async Redis client with retry cooldown on failure."""
    global _redis_client, _redis_init_failed, _redis_retry_after

    if _redis_client is not None:
        return _redis_client
    if _redis_init_failed and time.monotonic() < _redis_retry_after:
        return None

    try:
        import redis.asyncio as aioredis

        host = os.environ.get("REDIS_HOST", "")
        port = int(os.environ.get("REDIS_PORT", "6379"))
        password = os.environ.get("REDIS_PASSWORD", "")
        use_ssl = os.environ.get("REDIS_SSL", "").lower() == "true"

        if not host:
            verbose_proxy_logger.warning("[mcp-guardrail] REDIS_HOST not set, rate limiting disabled")
            _redis_init_failed = True
            _redis_retry_after = time.monotonic() + _REDIS_RETRY_COOLDOWN
            return None

        _redis_client = aioredis.Redis(
            host=host,
            port=port,
            password=password or None,
            ssl=use_ssl,
            socket_connect_timeout=2,
            socket_timeout=2,
            decode_responses=True,
            db=2,
        )
        _redis_init_failed = False
        verbose_proxy_logger.info(f"[mcp-guardrail] Redis configured ({host}:{port}/2)")
        return _redis_client
    except Exception as exc:
        verbose_proxy_logger.error(f"[mcp-guardrail] Redis init failed: {exc}")
        _redis_init_failed = True
        _redis_retry_after = time.monotonic() + _REDIS_RETRY_COOLDOWN
        _redis_client = None
        return None


async def _check_rate_limit(user_id: str) -> bool:
    """
    Check if user is within rate limit for write operations.
    Returns True if ALLOWED, False if BLOCKED.
    Uses atomic INCR+EXPIRE via Lua script to avoid TTL race.
    """
    if not user_id or MCP_RATE_LIMIT_WRITES <= 0:
        return True

    r = _get_redis()
    if r is None:
        return True

    try:
        key = f"mcp_rl:{user_id}:writes"
        count = await r.eval(_RATE_LIMIT_LUA, 1, key, MCP_RATE_LIMIT_WINDOW_SECONDS)
        return count <= MCP_RATE_LIMIT_WRITES
    except Exception as exc:
        verbose_proxy_logger.debug(f"[mcp-guardrail] Rate limit error (allowing): {exc}")
        return True


# ---------------------------------------------------------------------------
# Custom Guardrail Class
# ---------------------------------------------------------------------------

class MCPWriteGuardrail(CustomGuardrail):

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        _init_detectors()
        verbose_proxy_logger.info(
            f"[mcp-guardrail] Initialized: rate_limit={MCP_RATE_LIMIT_WRITES}/{MCP_RATE_LIMIT_WINDOW_SECONDS}s, "
            f"secret_detection={MCP_SECRET_DETECTION_ENABLED}"
        )

    async def apply_guardrail(
        self,
        inputs: GenericGuardrailAPIInputs,
        request_data: dict,
        input_type: Literal["request", "response"],
        logging_obj=None,
    ) -> GenericGuardrailAPIInputs:
        if input_type != "request":
            return inputs

        tool_name = self._extract_tool_name(request_data)
        if not _is_write_operation(tool_name):
            return inputs

        user_id = self._extract_user_id(request_data)

        if not await _check_rate_limit(user_id):
            verbose_proxy_logger.warning(
                f"[mcp-guardrail] RATE LIMITED user={user_id} tool={tool_name}"
            )
            raise Exception(
                f"MCP rate limit exceeded: {MCP_RATE_LIMIT_WRITES} write operations "
                f"per {MCP_RATE_LIMIT_WINDOW_SECONDS}s. Please wait and try again."
            )

        if MCP_SECRET_DETECTION_ENABLED:
            tool_input = request_data.get("arguments") or request_data.get("tool_input")
            if isinstance(tool_input, dict):
                secrets_found = _scan_tool_input(tool_input)
                if secrets_found:
                    blocked_details = "; ".join(
                        f"{path}: {name}" for path, name, _ in secrets_found[:3]
                    )
                    verbose_proxy_logger.warning(
                        f"[mcp-guardrail] BLOCKED secret: user={user_id} "
                        f"tool={tool_name} findings=[{blocked_details}]"
                    )
                    raise Exception(
                        f"MCP guardrail blocked: Potential sensitive data detected in "
                        f"tool call '{tool_name}'. Found: {blocked_details}. "
                        f"Remove secrets/credentials before sending."
                    )

        return inputs

    def _extract_tool_name(self, request_data: dict) -> str:
        for key in ("tool_name", "name"):
            if key in request_data:
                return request_data[key]
        for msg in reversed(request_data.get("messages", [])):
            for tc in msg.get("tool_calls", []):
                name = tc.get("function", {}).get("name")
                if name:
                    return name
        return ""

    def _extract_user_id(self, request_data: dict) -> str:
        metadata = request_data.get("metadata", {})
        return (
            metadata.get("headers", {}).get("x-openwebui-user-email", "")
            or request_data.get("user", "")
            or "anonymous"
        )
