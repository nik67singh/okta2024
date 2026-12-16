"""Client / traffic-type registry shared by every Okta One service.

``client`` says which interface sent a request; ``traffic_type`` says what kind
of traffic it is. Both are advisory log tags: never use them for authorization,
rate limiting or billing. ``channel`` (web / bearer / slack) is a different
concept, the auth mechanism, and is unchanged.
"""

from __future__ import annotations

from typing import Optional

CLIENT_HEADER = "X-Okta-One-Client"
TRAFFIC_HEADER = "X-Okta-One-Traffic"

DEFAULT_CLIENT = "unknown"
CLIENT_SLACK = "slack"
DEFAULT_TRAFFIC = "organic"

CLIENTS = frozenset(
    {
        "okta-one-web",
        "studio-web",
        "studio-api",
        "okta-one-cli",
        "okta-one-mcp",
        CLIENT_SLACK,
        DEFAULT_CLIENT,
    }
)
TRAFFIC_TYPES = frozenset(
    {
        DEFAULT_TRAFFIC,
        "eval_runs",
        "organic_testers",
    }
)


def normalize_client(raw: Optional[str]) -> str:
    """Return ``raw`` if it is a registered client, else the default."""
    return raw if isinstance(raw, str) and raw in CLIENTS else DEFAULT_CLIENT


def normalize_traffic(raw: Optional[str]) -> str:
    """Return ``raw`` if it is a registered traffic type, else the default."""
    return raw if isinstance(raw, str) and raw in TRAFFIC_TYPES else DEFAULT_TRAFFIC
