"""SSRF destination validation for outbound MCP requests.

Validates the *resolved* IP, not just the hostname string: a scheme/hostname
check alone is bypassable by any attacker-controlled DNS name that resolves
into private/loopback/link-local space (including the cloud metadata IP).

Async because the agent's call sites (MCPClient.get_tools,
MCPSessionPool.get_tools, retrieval_executor's MCP calls) are all async and
must not block the event loop during DNS resolution — socket.getaddrinfo is
offloaded via asyncio.to_thread.

Call assert_safe_url twice per request where practical: once before any
credential fetch, and again immediately before the outbound connection —
this closes the DNS-rebind/TOCTOU window between validation and connect.
"""
import asyncio
import ipaddress
import os
import socket
from urllib.parse import ParseResult, urlparse


def _parse_host_ports(raw: str) -> set[tuple[str, int]]:
    """Parse comma-separated "host:port" pairs, failing fast on malformed
    entries — a typo'd allowlist entry must be caught at startup, not
    silently dropped and rediscovered later as an unexplained SSRF rejection.
    """
    pairs: set[tuple[str, int]] = set()
    for entry in raw.split(","):
        entry = entry.strip()
        if not entry:
            continue
        host, sep, port_str = entry.rpartition(":")
        if not sep or not host:
            raise ValueError(
                f"Invalid SSRF_ALLOWLISTED_HOST_PORTS entry: {entry!r} (expected 'host:port')"
            )
        try:
            port = int(port_str)
        except ValueError as exc:
            raise ValueError(
                f"Invalid SSRF_ALLOWLISTED_HOST_PORTS entry: {entry!r} (port must be an int)"
            ) from exc
        pairs.add((host.lower(), port))
    return pairs


# SSRF_ALLOWLISTED_HOST_PORTS: comma-separated "host:port" pairs (e.g.
# "localhost:8080,127.0.0.1:8080") that bypass IP-safety validation. Empty by
# default — production agent_tools.tool_server_url rows are legitimate
# internal ALB DNS names reached over the VPC, not private-IP literals, so no
# bypass is needed there. Exists so local dev can opt in a target reached via
# LOCAL_MCP_URL_OVERRIDES (services/skills/loader.py), which legitimately
# points at localhost, without a code change.
ALLOWLISTED_HOST_PORTS: set[tuple[str, int]] = _parse_host_ports(
    os.getenv("SSRF_ALLOWLISTED_HOST_PORTS", "")
)

_EXPLICITLY_BLOCKED_IPS = {
    "169.254.169.254",  # AWS/GCP/Azure metadata service
    "::ffff:169.254.169.254",
    "fd00:ec2::254",  # AWS IMDSv2 IPv6
}


class UnsafeUrlError(ValueError):
    """Raised when a URL fails SSRF destination validation."""


def _default_port(scheme: str) -> int:
    return 443 if scheme == "https" else 80


def host_port(parsed: ParseResult) -> tuple[str, int]:
    """Normalize a parsed URL to its (lowercased host, effective port) pair."""
    host = (parsed.hostname or "").lower()
    return host, parsed.port or _default_port(parsed.scheme)


async def _resolve_ips(hostname: str) -> list[str]:
    """Resolve every A/AAAA address a hostname can currently return.

    A single-address lookup only checks one record — a hostname with
    multiple A/AAAA records, or a mixed public+private response, could pass
    validation on one address and connect to a different, unsafe one.
    getaddrinfo returns every record, and every one of them must be
    validated. Offloaded to a thread since socket.getaddrinfo blocks.
    """
    try:
        ipaddress.ip_address(hostname)
        return [hostname]
    except ValueError:
        pass
    try:
        infos = await asyncio.to_thread(socket.getaddrinfo, hostname, None)
    except OSError as exc:
        raise UnsafeUrlError(f"Could not resolve hostname: {hostname}") from exc
    return sorted({info[4][0] for info in infos})


def _is_unsafe_ip(ip_str: str) -> bool:
    if ip_str in _EXPLICITLY_BLOCKED_IPS:
        return True
    ip = ipaddress.ip_address(ip_str)
    return (
        ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_reserved
        or ip.is_multicast
        or ip.is_unspecified
    )


async def assert_safe_url(url: str, *, allow_allowlisted_internal: bool = True) -> ParseResult:
    """Raise UnsafeUrlError if `url` is not safe to issue a server-side request to.

    Re-resolves the hostname at call time (rather than trusting a value
    cached earlier) so this can be called again immediately before the
    outbound request to close the DNS-rebind/TOCTOU window between
    validation and connection.

    Returns the parsed URL on success, so callers can reuse it.
    """
    if not url or not url.strip():
        raise UnsafeUrlError("URL must not be empty")

    parsed = urlparse(url.strip())
    if parsed.scheme not in ("http", "https"):
        raise UnsafeUrlError("URL must use the http:// or https:// scheme")

    hostname, port = host_port(parsed)
    if not hostname:
        raise UnsafeUrlError("URL must include a hostname")

    if allow_allowlisted_internal and (hostname, port) in ALLOWLISTED_HOST_PORTS:
        return parsed

    resolved_ips = await _resolve_ips(hostname)
    for resolved_ip in resolved_ips:
        if _is_unsafe_ip(resolved_ip):
            raise UnsafeUrlError(
                f"URL resolves to a private/internal address ({hostname} -> {resolved_ip})"
            )

    return parsed
