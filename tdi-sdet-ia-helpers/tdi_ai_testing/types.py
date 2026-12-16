"""Shared types used across the tdi_ai_testing framework."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class AgentResponse:
    """
    Returned by the call_agent fixture.

    Dev teams decide what goes into each field — the framework only reads:
      .text   → the assistant's reply string, passed to LLM evaluators
      .status → HTTP status code, used by smoke tests
      .raw    → full parsed response body, available for custom assertions
    """

    text: str
    status: int = 200
    raw: dict[str, Any] = field(default_factory=dict)
