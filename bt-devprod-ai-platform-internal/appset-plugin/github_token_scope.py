"""Build the body for POST /app/installations/{id}/access_tokens.

GitHub's `repositories` field requires bare names. `owner/name` returns 422.
Omit `repositories` to mint across the whole installation, and omit
`permissions` to take the installation's full grant. A non-empty value that
does not parse is an error.
"""
from __future__ import annotations

import json


def installation_token_body(repos: str, permissions: str) -> dict:
    """Return the JSON body for an installation-token mint.

    `repos` is a comma-separated list of bare or owner-qualified names.
    Empty means "do not send repositories". A non-empty value that yields
    no names raises ValueError.

    `permissions` is a JSON object such as {"contents":"read"}. Empty means
    "do not send permissions". Invalid JSON, a non-object, or an empty
    object raises ValueError.
    """
    body: dict = {}
    if repos.strip():
        names: list[str] = []
        for raw in repos.split(","):
            name = raw.strip().rsplit("/", 1)[-1]
            if name.endswith(".git"):
                name = name[: -len(".git")]
            if name and name not in names:
                names.append(name)
        if not names:
            raise ValueError(
                f"repositories input produced an empty list: {repos!r}"
            )
        body["repositories"] = names

    raw_perms = permissions.strip()
    if not raw_perms:
        return body
    try:
        perms = json.loads(raw_perms)
    except ValueError as exc:
        raise ValueError(
            f"permissions must be a non-empty JSON object, got: {permissions!r}"
        ) from exc
    if not isinstance(perms, dict) or not perms:
        raise ValueError(
            f"permissions must be a non-empty JSON object, got: {permissions!r}"
        )
    body["permissions"] = perms
    return body
