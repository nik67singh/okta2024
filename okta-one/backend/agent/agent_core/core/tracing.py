"""Tracing project router — decides which LangSmith project a skill's trace
is sent to, based on its category name.

Why this exists
---------------
The agent is deployed on the LangGraph Platform, which auto-traces each turn as
one root trace in the process-wide ``LANGSMITH_PROJECT`` *before any node runs*.
A trace's project is fixed at root-run creation and cannot be moved mid-run. So
the whole turn stays in that main trace, and the ``skill_execution`` wrapper in
``graph_builder`` detaches only the skill subgraph into its own root trace in
the project this router returns (``DISABLE_SELF_MANAGED_TRACING=true`` keeps it
inside the main trace).

Routing rule
------------
- Skill has a ``category_name`` → ``Okta_one_{category_name}`` (whitespace
  becomes underscores).
- No ``category_name`` → ``Okta_one_Uncategorized``.

Traffic segregation
-------------------
Non-organic traffic (``eval_runs``, ``organic_testers``; see
``observability.client_context``) that would land in the main project goes to
the sandbox project instead (``LANGSMITH_SANDBOX_PROJECT``, default
``<LANGSMITH_PROJECT>-sandbox``), so it cannot skew organic numbers. Category
projects are left unchanged.
"""
from dataclasses import dataclass
from typing import Optional

from observability.client_context import DEFAULT_TRAFFIC, TRAFFIC_TYPES, normalize_traffic

from agent_core.core.config import get_config

# Traffic types kept out of the main LangSmith project: every registered type
# except the default (organic), so a newly registered type is segregated too.
SEGREGATED_TRAFFIC_TYPES = TRAFFIC_TYPES - {DEFAULT_TRAFFIC}


@dataclass(frozen=True)
class TracingDecision:
    """Where (and whether) to send a skill execution's trace."""
    project: Optional[str]
    enabled: bool


UNCATEGORIZED_PROJECT = "Okta_one_Uncategorized"


def _project_for_category(category_name: Optional[str]) -> str:
    """``Okta_one_{category_name}`` with whitespace normalized to underscores.

    A missing or blank ``category_name`` maps to ``Okta_one_Uncategorized``.
    """
    slug = "_".join(str(category_name or "").split())
    return f"Okta_one_{slug}" if slug else UNCATEGORIZED_PROJECT


class TracingProjectRouter:
    """Resolves the LangSmith project for a skill execution from its category."""

    def __init__(
        self,
        *,
        main_project: Optional[str] = None,
        sandbox_project: Optional[str] = None,
    ):
        # Only read get_config() (which requires full app env) when a value is
        # not supplied — keeps the router constructible in isolation for tests.
        if main_project is None:
            cfg = get_config()
            main_project = cfg.get("LANGSMITH_PROJECT") or "skills-agent-prod"
            if sandbox_project is None:
                sandbox_project = cfg.get("LANGSMITH_SANDBOX_PROJECT") or None
        self._main_project = main_project or "skills-agent-prod"
        self._sandbox_project = sandbox_project or f"{self._main_project}-sandbox"

    @property
    def main_project(self) -> str:
        return self._main_project

    @property
    def sandbox_project(self) -> str:
        return self._sandbox_project

    def decide(self, category_name: Optional[str]) -> TracingDecision:
        """The skill's category project (``Okta_one_Uncategorized`` when it has none)."""
        return TracingDecision(project=_project_for_category(category_name), enabled=True)

    def route_by_traffic(
        self, decision: TracingDecision, traffic_type: Optional[str]
    ) -> TracingDecision:
        """Move a main-project decision to the sandbox project for non-organic traffic.

        Category projects and "do not trace" decisions are returned unchanged.
        ``traffic_type`` is normalized, so an unknown or missing value counts as
        organic.
        """
        if normalize_traffic(traffic_type) not in SEGREGATED_TRAFFIC_TYPES:
            return decision
        if not decision.enabled or decision.project != self._main_project:
            return decision
        return TracingDecision(project=self._sandbox_project, enabled=True)
