"""
LangSmith Configuration for [AGENT-NAME] Performance Testing

Provides [AGENT-NAME] specific LangSmith Testing Agent wrapper.
This is a thin wrapper around the framework utility tdi_ai_testing.modules.langsmith_agent.

The agent_id and project naming are [AGENT-NAME] specific.

INSTRUCTIONS FOR NEW AGENTS:
1. Replace [AGENT-NAME] with your agent slug (e.g., "my-agent")
2. Replace [AGENT-ID] with your agent UUID
3. Replace [DEPLOYMENT-NAME] with your deployment identifier
"""

import logging
from pathlib import Path
from typing import Any

# Add project root to path for framework imports
import sys
project_root = Path(__file__).resolve().parent.parent.parent.parent
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))

from tdi_ai_testing.modules.langsmith_agent import LangSmithTestingAgent, create_langsmith_testing_agent
from tdi_ai_testing.config.loader import load_agent_config

logger = logging.getLogger(__name__)

# Load agent configuration
_AGENT_CONFIG = load_agent_config("[AGENT-SLUG]")

# Agent-specific constants
AGENT_ID = _AGENT_CONFIG.agent_id
PROJECT_NAME = "react-agent-testing-[AGENT-SLUG]"
DEPLOYMENT_NAME = _AGENT_CONFIG.deployment_name or "[DEPLOYMENT-NAME]"


def create_agent_langsmith_agent(
    react_agent_graph: Any,
    test_dimension: str = "load_performance"
) -> Any:
    """
    Create a LangSmith Testing Agent configured for this agent.
    
    This is a convenience wrapper around create_langsmith_testing_agent()
    that injects agent-specific configuration (agent_id, project name, deployment).
    
    Args:
        react_agent_graph: The compiled React Agent graph to test
        test_dimension: Type of test being run (default: "load_performance")
        
    Returns:
        LangSmithTestingAgent configured for this agent
        
    Example:
        >>> langsmith_agent = create_agent_langsmith_agent(compiled_graph)
        >>> result = await langsmith_agent.test_query("Your question?", agent_id=AGENT_ID)
    """
    logger.info(
        f"Creating LangSmith Testing Agent for [AGENT-NAME]: "
        f"agent_id={AGENT_ID}, deployment={DEPLOYMENT_NAME}"
    )
    
    return create_langsmith_testing_agent(
        react_agent_graph=react_agent_graph,
        project_name=PROJECT_NAME,
        test_dimension=test_dimension
    )
