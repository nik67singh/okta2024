"""feature_flags — shared, provider-agnostic feature-flag client.

Reads the local AWS AppConfig Agent (sidecar) with safe defaults. Reusable
across every Okta One Python service (okta-one api / backend.agent, Studio api,
udp-rag).

Public API::

    from feature_flags import flags

    if flags().is_enabled("new_checkout_flow", default=False):   # fail-closed, all users
        ...

    # Ramp / cohort: pass request identity as context
    if flags().is_enabled(
        "new_search",
        default=False,
        context={"groups": user.groups, "email": user.email, "user_id": user.id},
    ):
        ...

    timeout = flags().get_value("slow_path_tuning", "timeout_seconds", default=30)

Advanced (custom provider / explicit config)::

    from feature_flags import FeatureFlags, AppConfigAgentProvider
    ff = FeatureFlags(AppConfigAgentProvider(application="okta-one", environment="dev",
                                             configuration="okta-one-flags"))
"""

from feature_flags.client import (
    AppConfigAgentProvider,
    FeatureFlags,
    FlagContext,
    FlagProvider,
    flags,
)

__all__ = [
    "flags",
    "FeatureFlags",
    "FlagContext",
    "FlagProvider",
    "AppConfigAgentProvider",
]
