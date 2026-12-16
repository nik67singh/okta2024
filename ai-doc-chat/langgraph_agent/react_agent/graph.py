"""
Deployment module using StateGraph wrapper approach.

Graph structure:
- InitializeNode: Loads configuration from database, stores in state
- ReactAgentNode: Creates and invokes ReAct agent using state configuration

This separates concerns while avoiding duplicate database queries.
"""
import os
import sys
import logging
from langgraph.graph import StateGraph, END, START

# Add current directory to sys.path
current_dir = os.path.dirname(os.path.abspath(__file__))
if current_dir not in sys.path:
    sys.path.insert(0, current_dir)

from agent_core.graph.AgentStateCustom import AgentStateCustom
from agent_core.graph.nodes.initialize import InitializeNode
from agent_core.graph.nodes.react_agent import ReactAgentNode
from agent_core.graph.nodes.postprocessing import PostProcessingNode
from agent_core.core import DatabaseManager, Config, SecretsManager
from agent_core.services.mcp_service import MCPService
from agent_core.services.llm_service import LLMService
from agent_core.services.guardrail_service import GuardrailService
from agent_core.services.feedback_service import FeedbackService
from agent_core.services.auth0_token_manager import Auth0TokenManager

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


# --- Environment loading and LangSmith config ---
def _load_env_and_configure_langsmith() -> None:
    """Load .env files and map LANGSMITH_* to LANGCHAIN_* envs."""
    try:
        from dotenv import load_dotenv
        repo_root = os.path.abspath(os.path.join(current_dir, os.pardir, os.pardir))
        load_dotenv(dotenv_path=os.path.join(repo_root, ".env"), override=False)
        load_dotenv(dotenv_path=os.path.join(current_dir, ".env"), override=False)
        load_dotenv(override=False)
    except Exception:
        pass

    # Map LANGSMITH_* to LANGCHAIN_* environment variables
    mappings = [
        ("LANGSMITH_API_KEY", "LANGCHAIN_API_KEY"),
        ("LANGSMITH_ENDPOINT", "LANGCHAIN_ENDPOINT"),
        ("LANGSMITH_PROJECT", "LANGCHAIN_PROJECT"),
        ("LANGSMITH_TRACING_V2", "LANGCHAIN_TRACING_V2"),
    ]
    for src, dst in mappings:
        src_val = os.getenv(src)
        if src_val and not os.getenv(dst):
            os.environ[dst] = src_val

    # Enable tracing if API key is present
    if (os.getenv("LANGSMITH_API_KEY") or os.getenv("LANGCHAIN_API_KEY")) and not os.getenv("LANGCHAIN_TRACING_V2"):
        os.environ["LANGCHAIN_TRACING_V2"] = "true"


# Invoke at import time
_load_env_and_configure_langsmith()


# --- Graph Construction ---

# Initialize services once at module level
_config = Config.from_env()
_secrets_manager = SecretsManager()



_db_manager = DatabaseManager(_secrets_manager)
_token_manager = Auth0TokenManager()
_mcp_service = MCPService(_db_manager, _token_manager)
_llm_service = LLMService(_db_manager)
_guardrail_service = GuardrailService()
_feedback_service = FeedbackService()

# Initialize StateGraph with custom state
graph = StateGraph(AgentStateCustom)

# Create node instances
initialize_node = InitializeNode(_db_manager, _guardrail_service, _llm_service, _token_manager)
react_agent_node = ReactAgentNode(_mcp_service, _llm_service, _db_manager)

# Create single post-processing node (consolidated for latency optimization)
postprocessing_node = PostProcessingNode(_guardrail_service, _feedback_service)

# Add nodes to graph
graph.add_node("initialize", initialize_node)
graph.add_node("react_agent", react_agent_node)
graph.add_node("postprocessing", postprocessing_node)

# Define graph flow:
# START -> initialize -> react_agent -> postprocessing -> END
# Postprocessing node combines: guardrails, response formatting, and feedback tracking
graph.add_edge(START, "initialize")
graph.add_edge("initialize", "react_agent")
graph.add_edge("react_agent", "postprocessing")
graph.add_edge("postprocessing", END)

# Compile graph - LangGraph API handles persistence automatically
compiled_graph = graph.compile()

logger.info("Graph compiled successfully with modular architecture")
logger.info("Services: MCPService, LLMService, GuardrailService, FeedbackService")
logger.info("Nodes: InitializeNode, ReactAgentNode, PostProcessingNode")
logger.info("Post-processing: Single consolidated node for guardrails, response, and feedback")
logger.info("Graph Flow: initialize -> react_agent -> postprocessing")
logger.info("Database: All queries use DatabaseManager with agent_config_view caching")
logger.info("Security: OpenAI API key loaded from AWS Secrets Manager")
logger.info("Guardrails: Bedrock guardrails applied to user inputs (initialize) and agent outputs (post-processing)")
logger.info("Latency: Optimized with caching and parallel operations")
