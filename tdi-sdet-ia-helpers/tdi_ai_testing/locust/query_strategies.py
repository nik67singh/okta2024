"""
Per-agent query function registry and type aliases for testing.

The locustfiles load and register the module automatically
via config_loader.load_query_module — nothing in this file needs to change.
"""
import types
from typing import Callable
import requests

QueryFn = Callable[[requests.Session, dict, dict, int, str, dict], None]
"""
Signature: (client, config, query, logged, spoofed_ip, metadata) -> None

  client      — the Locust HttpSession (requests.Session subclass)
  config      — the full loaded CONFIG dict
  query       - query chosen
  logged      - number of logged users
  spoofed_ip  - IP spoofed
  metadata    - metadata for the payload

For queries sent in stress/RPS combined testing (locustfile.py)
"""

_REGISTRY: dict[str, types.ModuleType] = {}


def register(slug: str, module: types.ModuleType) -> None:
    """Register all functions in a module under the given agent slug."""
    _REGISTRY[slug] = module


def get(slug: str) -> types.ModuleType:
    if slug not in _REGISTRY:
        raise KeyError(
            f"No query module registered for slug {slug!r}. "
            f"Registered: {list(_REGISTRY)}"
        )
    return _REGISTRY[slug]
