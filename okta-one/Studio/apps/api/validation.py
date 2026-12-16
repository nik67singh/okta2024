"""Shared input-validation helpers used by the API's Pydantic schemas.

Kept in its own module so both ``schemas`` and ``main`` can import these
helpers without creating a circular import between them.
"""
from typing import Optional
from urllib.parse import urlparse

_ALLOWED_URL_SCHEMES = ("http", "https")


def _reject_unsafe_url(value: Optional[str]) -> Optional[str]:
    """Reject URLs using a dangerous scheme (e.g. ``javascript:``, ``data:``).

    Stored URL fields are later rendered as clickable links in Studio, so a
    ``javascript:`` URL persisted here becomes a stored-XSS vector. Only
    ``http``/``https`` are allowed. ``None``/empty means "not provided" and is
    passed through untouched.
    """
    if not value or not value.strip():
        return value
    if urlparse(value.strip()).scheme.lower() not in _ALLOWED_URL_SCHEMES:
        raise ValueError("URL must use the http:// or https:// scheme")
    return value
