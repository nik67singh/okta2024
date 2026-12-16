"""Shared helpers for the LiteLLM startup patches.

Every patch module in this directory exposes a single ``apply()`` that is
advisory: it logs and returns when its target has moved, because a raise here
CrashLoops all 24 replicas, which is the strictly worse outage. Each module
keeps its own module-level ``_applied`` flag and sets it only where the patch
either installed or proved unnecessary — a failed import must stay retryable,
since ``apply()`` runs once at entrypoint import and again in each gunicorn
worker's ``post_fork``.
"""

LOG_PREFIX = "[litellm-patch]"


def log(message):
    print(f"{LOG_PREFIX} {message}", flush=True)


def arg_at(args, kwargs, index, name, default=None):
    """Read an argument upstream may pass positionally or by keyword.

    Wrappers here take *args/**kwargs so a signature change upstream degrades to
    the original behaviour instead of raising TypeError inside a request path.
    """
    if name in kwargs:
        return kwargs[name]
    if len(args) > index:
        return args[index]
    return default
