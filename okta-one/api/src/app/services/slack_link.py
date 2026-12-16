"""The Slack → Okta account-link URL.

Its own module because both Slack entry points need it — the agent's connect
prompt (``slack_agent.py``) and the App Home sign-in button
(``slack_home.py``) — and neither should import the other to get it.

Data classification: Okta Restricted — mints the single-use token that binds a
Slack account to an Okta identity.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from app.core.config import Settings
    from app.services.auth_store import AuthStore


def build_account_link_url(
    *,
    auth_store: AuthStore,
    settings: Settings,
    enterprise_id: str,
    slack_user_id: str,
    channel_id: str = "",
    thread_ts: str = "",
) -> str:
    """Mint a single-use account-link token and return its sign-in URL.

    Points at the frontend's login route, which fetches the Okta URL from the api
    and redirects — so the user only ever sees Okta's own login page. The token is
    what lets the callback bind this Slack user without trusting anything in the
    URL.

    ``channel_id``/``thread_ts`` are where the "you're connected" confirmation is
    posted; both are blank for an App Home sign-in, which has no thread.
    """
    token = auth_store.slack_links.create(
        enterprise_id=enterprise_id,
        slack_user_id=slack_user_id,
        channel_id=channel_id,
        thread_ts=thread_ts,
    )
    return f"{settings.frontend_url}/api/auth/login?slack_link={token}"
