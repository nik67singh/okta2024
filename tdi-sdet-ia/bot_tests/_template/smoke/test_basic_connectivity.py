"""Legacy smoke module kept for compatibility; checks moved to tdi_ai_testing/smoke."""

import pytest


pytest.skip(
    "Smoke checks moved to tdi_ai_testing/smoke/test_basic_connectivity.py",
    allow_module_level=True,
)
