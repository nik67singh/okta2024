"""Small, protocol-independent guards shared by direct ID-JAG and OAuth STS.

This module must not import either protocol implementation or install hooks.
"""

from urllib.parse import urlsplit

from fastapi import HTTPException


def origin(url):
    # Preserve the existing public error code for both callers.
    def invalid_url():
        return HTTPException(400, detail={"error": "invalid_broker_url"})

    try:
        parsed = urlsplit(url)
        port = parsed.port
    except ValueError:
        raise invalid_url() from None
    if (
        parsed.scheme != "https"
        or not parsed.hostname
        or parsed.username is not None
        or parsed.password is not None
        or parsed.fragment
        or "\\" in url
        or any(ord(char) < 33 for char in url)
    ):
        raise invalid_url()
    return parsed.scheme, parsed.hostname, port if port is not None else 443


def broker_headers(headers):
    return {
        name: value
        for name, value in (headers or {}).items()
        if name.lower() not in ("authorization", "x-litellm-api-key")
        and not name.lower().startswith("x-litellm-user-")
    }
