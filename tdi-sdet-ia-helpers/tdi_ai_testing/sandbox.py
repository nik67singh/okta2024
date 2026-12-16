"""Okta sbx0 (nono) sandbox awareness.

Claude Code on Okta laptops runs inside the sbx0 sandbox. Inside it, outbound
traffic goes through nono's proxy (allowlisted hosts only), ``~/.aws`` is not
readable, and Chromium can't use its own sandbox. Helpers in this package use
these functions to adapt instead of failing in confusing ways.

The e2e profile described in the README lets nono sign AWS Secrets Manager
calls on the host, so code inside the sandbox must call AWS with placeholder
keys and no profile.
"""

from __future__ import annotations

import os

# Placeholder keys for AWS calls inside the sandbox: nono replaces the signature
# host-side with the real (host) credentials, so these are never used for auth.
SANDBOX_AWS_PLACEHOLDER = "nono-placeholder"


def in_sandbox() -> bool:
    """True when running inside an sbx0 session (sbx0 sets ``SBX0=1``)."""
    return os.environ.get("SBX0") == "1"


def chromium_launch_args() -> list[str]:
    """Extra Chromium args for the current environment.

    Inside sbx0, Chromium's own sandbox can't nest in nono's, so it needs
    ``--no-sandbox``. Outside it, no extra args.
    """
    return ["--no-sandbox"] if in_sandbox() else []
