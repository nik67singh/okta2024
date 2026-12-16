"""Backwards-compatible shim.

The canonical IDGW auth helper now lives in ``tdi_ai_testing.auth`` (consolidated
from the former ``tests_framework.auth``). This module re-exports it so existing
``from bot_tests.external_cs.utils.idgw_auth_helper import IdgwAuthHelper`` imports
keep working against a single source of truth.
"""

from tdi_ai_testing.auth.idgw_auth_helper import *  # noqa: F401,F403
from tdi_ai_testing.auth.idgw_auth_helper import IdgwAuthHelper  # noqa: F401
