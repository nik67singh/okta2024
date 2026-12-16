"""Expose existing Router timeout fields through its existing admin config API."""

import importlib.metadata
import copy
import functools
import sys

_applied = False


def apply():
    global _applied
    if _applied:
        return
    if "litellm.proxy.proxy_server" in sys.modules:
        raise RuntimeError(
            "Router schema patch must precede FastAPI route registration"
        )
    if importlib.metadata.version("litellm") not in {
        "1.100.1",
        "1.101.0",
        "1.102.1",
        "1.103.2",
        "1.104.1",
        "1.104.2",
        "1.105.0",
    }:
        raise RuntimeError(
            "Router schema patch requires LiteLLM 1.100.1, 1.101.0, 1.102.1, 1.103.2, 1.104.1, 1.104.2, or 1.105.0"
        )
    from pydantic import create_model
    from litellm.proxy._types import ConfigYAML
    from litellm.types.router import UpdateRouterConfig

    extension = create_model(
        "ReliabilityRouterFields",
        stream_timeout=(float | None, None),
        default_litellm_params=(dict | None, None),
        max_fallbacks=(int | None, None),
    )
    if any(name in UpdateRouterConfig.model_fields for name in extension.model_fields):
        raise RuntimeError(
            "Upstream router schema changed; review reliability extension"
        )
    # Mutate the existing class, not a replacement: Router and ConfigYAML
    # already hold references to it. Build all route adapters only afterwards.
    UpdateRouterConfig.model_fields.update(extension.model_fields)
    UpdateRouterConfig.model_rebuild(force=True)
    ConfigYAML.model_rebuild(force=True)
    from litellm import Router

    original_update = Router.update_settings

    @functools.wraps(original_update)
    def update_settings(self, **kwargs):
        parsed = UpdateRouterConfig(**kwargs)
        result = original_update(self, **kwargs)
        # Upstream's update method dispatches an explicit list, not every
        # validated Router field. Persisted refreshes must affect live state.
        for name in extension.model_fields:
            if name in kwargs and getattr(parsed, name) is not None:
                setattr(self, name, copy.deepcopy(getattr(parsed, name)))
        return result

    Router.update_settings = update_settings
    probe = ConfigYAML(
        router_settings={
            "stream_timeout": 1800,
            "default_litellm_params": {"timeout": 1800},
        }
    )
    if (
        probe.router_settings.model_dump(exclude_none=True).get("stream_timeout")
        != 1800
    ):
        raise RuntimeError("Router schema extension did not install")
    _applied = True
