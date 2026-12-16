"""
Entry point for the Skills-based LangGraph agent.

Startup sequence:
  0. Map LANGSMITH_* env vars → LANGCHAIN_* (so the LangSmith SDK auto-detects self-hosted endpoint)
  1. ServiceContainer wires all services (DB, LLM, MCP, Guardrails, etc.)
  2. GraphBuilder receives the container and injects services into node constructors
  3. Compiled graph is exported for LangGraph server deployment
"""
import os
import atexit


def _configure_langsmith_env() -> None:
    """Map LANGSMITH_* → LANGCHAIN_* so bare Client() calls use the self-hosted endpoint.

    Mirrors react_agent's _load_env_and_configure_langsmith().
    The LangSmith SDK reads LANGCHAIN_ENDPOINT (not LANGSMITH_ENDPOINT),
    so we propagate it here before any Client is instantiated.
    """
    try:
        from dotenv import load_dotenv

        current_dir = os.path.dirname(os.path.abspath(__file__))
        load_dotenv(dotenv_path=os.path.join(current_dir, ".env"), override=False)
        load_dotenv(override=False)
    except Exception:
        pass

    mappings = [
        ("LANGSMITH_API_KEY", "LANGCHAIN_API_KEY"),
        ("LANGSMITH_ENDPOINT", "LANGCHAIN_ENDPOINT"),
        ("LANGSMITH_PROJECT", "LANGCHAIN_PROJECT"),
        ("LANGSMITH_TRACING", "LANGCHAIN_TRACING_V2"),
    ]
    for src, dst in mappings:
        src_val = os.getenv(src)
        if src_val and not os.getenv(dst):
            os.environ[dst] = src_val

    # ── Tracing mode ────────────────────────────────────────────────
    # The whole turn is auto-traced into the process-wide LANGSMITH_PROJECT as one
    # root trace. The skill subgraph is detached from it and traced separately in
    # its category's project (graph_builder._skill_execution +
    # agent_core/core/tracing.py); DISABLE_SELF_MANAGED_TRACING=true keeps it
    # inside the main trace instead.
    if (os.getenv("LANGSMITH_API_KEY") or os.getenv("LANGCHAIN_API_KEY")) and not os.getenv("LANGCHAIN_TRACING_V2"):
        os.environ["LANGCHAIN_TRACING_V2"] = "true"


# Run BEFORE any imports that create LangSmith Client instances
_configure_langsmith_env()

from observability import configure_logging, get_logger

if(os.getenv("ENVIRONMENT") == "local"):
    configure_logging(
        product="okta-one",
        emf_namespace="OktaOne/Agent",
        log_json=False,
        log_level=os.getenv("LOG_LEVEL", "INFO")
    )
else:
    configure_logging(
        product="okta-one",
        emf_namespace="OktaOne/Agent"
    )
logger = get_logger("agent_core.main")

from agent_core.core.container import ServiceContainer
from agent_core.graph.graph_builder import GraphBuilder

# ── Step 1: Wire all services ──────────────────────────────────────
container = ServiceContainer()
atexit.register(container.close)

# ── Step 2: Build graph with injected services ─────────────────────
compiled_graph = GraphBuilder(container).build()

logger.info("Okta One Orchestrator Agent initialized")

# Export for LangGraph server
__all__ = ["compiled_graph"]