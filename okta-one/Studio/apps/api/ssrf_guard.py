"""SSRF destination validation for outbound requests to caller/admin-supplied URLs.

Used anywhere the API makes a server-side HTTP request to a URL that a user
controls (MCP tool discovery, health-checks, and persisting `tool_server_url`
on tool create/update) — the agent later attaches live M2M/Okta bearer tokens
to that same URL, so an unvalidated destination is both a reflected-response
SSRF vector and a credential-exfiltration vector.

Validates the *resolved* IP, not just the hostname string: a scheme/hostname
check alone is bypassable by any attacker-controlled DNS name that resolves
into private/loopback/link-local space (including the cloud metadata IP).
"""
import ipaddress
import socket
from typing import Optional
from urllib.parse import ParseResult, urlparse

from config import SSRF_ALLOWLISTED_HOST_PORTS

# Known-safe internal targets, validated by host AND port (not host alone —
# a bare hostname allowlist still permits every other port on that same IP,
# e.g. an Envoy/Istio sidecar's unauthenticated admin API on 127.0.0.1:15000).
#
# Sourced from config.py (env-overridable) rather than a literal here, so a new internal
# target can be allowlisted per environment without a code change — see config.py's
# SSRF_ALLOWLISTED_HOST_PORTS for the format and default set.
#
# Exported so callers that need an exact-allowlist check (e.g. tool_healthcheck,
# which is intentionally locked to these targets only, not a general-purpose
# SSRF-safe fetcher) can reuse this single source of truth instead of
# maintaining a second copy that can silently drift out of sync.
ALLOWLISTED_HOST_PORTS = SSRF_ALLOWLISTED_HOST_PORTS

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
    """Normalize a parsed URL to its (lowercased host, effective port) pair.

    Shared by ALLOWLISTED_HOST_PORTS callers so "no explicit port" is always
    resolved to the same default (443/80) everywhere — an inconsistent
    default between two allowlist checks would itself be an SSRF gap.
    """
    host = (parsed.hostname or "").lower()
    return host, parsed.port or _default_port(parsed.scheme)


def _resolve_ips(hostname: str) -> list[str]:
    """Resolve every A/AAAA address a hostname can currently return.

    A single-address lookup (e.g. socket.gethostbyname) only checks one
    record — a hostname with multiple A/AAAA records, or a mixed public+
    private response, could pass validation on one address and connect to a
    different, unsafe one. getaddrinfo returns every record, and every one
    of them must be validated.
    """
    try:
        ipaddress.ip_address(hostname)
        return [hostname]
    except ValueError:
        pass
    try:
        infos = socket.getaddrinfo(hostname, None)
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


def assert_safe_url(url: str, *, allow_allowlisted_internal: bool = True) -> ParseResult:
    """Raise UnsafeUrlError if `url` is not safe to issue a server-side request to.

    Re-resolves the hostname at call time (rather than trusting a value cached
    earlier) so this can be called again immediately before the outbound
    request to close the DNS-rebind/TOCTOU window between validation and
    connection.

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

    resolved_ips = _resolve_ips(hostname)
    for resolved_ip in resolved_ips:
        if _is_unsafe_ip(resolved_ip):
            raise UnsafeUrlError(
                f"URL resolves to a private/internal address ({hostname} -> {resolved_ip})"
            )

    return parsed


def assert_safe_url_or_400(url: Optional[str], *, allow_allowlisted_internal: bool = True) -> None:
    """FastAPI-route convenience wrapper: raises HTTPException(400) instead of UnsafeUrlError."""
    from fastapi import HTTPException

    if url is None:
        return
    try:
        assert_safe_url(url, allow_allowlisted_internal=allow_allowlisted_internal)
    except UnsafeUrlError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
