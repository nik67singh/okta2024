"""
Service Container - Single place where all services are wired together.

Built ONCE at startup in main.py and passed to GraphBuilder.
GraphBuilder passes individual services into each node's constructor.

Dependency graph:
  SecretsManager
      ├── DatabaseManager
      │       ├── SkillRegistry
      │       └── SkillRouter ──┐
      └── Auth0TokenManager     │
              └── MCPClient ──┐ │
  PromptService ──────────────┤ │── SkillLoader
  EmbeddingService ───────────┘─┘── SkillRouter
  GuardrailService (standalone)
  FeedbackService  (standalone)

For unit testing - swap any service before building the graph:
    container = ServiceContainer()
    container.db = MockDatabaseManager()
    container.registry = SkillRegistry(container.db)  # re-wire if needed
    graph = GraphBuilder(container).build()
"""
from observability import get_logger
from agent_core.core.secrets import SecretsManager
from agent_core.core.database import DatabaseManager
from agent_core.core.guardrails import GuardrailService
from agent_core.services.skills.registry import SkillRegistry
from agent_core.services.skills.router import SkillRouter
from agent_core.services.skills.loader import SkillLoader
from agent_core.services.a2a.client import A2AClient
from agent_core.services.tools.mcp_client import MCPClient
from agent_core.services.tools.tool_auth import ToolAuthResolver
from agent_core.services.prompts import PromptService
from agent_core.services.feedback import FeedbackService
from agent_core.services.auth0_token_manager import Auth0TokenManager
from agent_core.core.embeddings import EmbeddingService
from agent_core.services.mcp_session_pool import MCPSessionPool
from agent_core.services.category_agent_token_client import CategoryAgentTokenClient

logger = get_logger(__name__)


class ServiceContainer:
    """
    Wires all services together with correct dependency order.
    All services are singletons within a container instance.
    """

    def __init__(self):
        logger.info("Initializing ServiceContainer...")

        # ── Layer 1: No dependencies ───────────────────────
        self.secrets = SecretsManager()

        # ── Layer 2: Depends on secrets ────────────────────
        self.db = DatabaseManager(secrets_manager=self.secrets)
        self.auth0_token_manager = Auth0TokenManager(secrets_manager=self.secrets)

        # ── Layer 3: Depends on db ─────────────────────────
        self.registry = SkillRegistry(db=self.db)

        # ── Layer 4: Standalone services ───────────────────
        self.mcp_client = MCPClient(token_manager=self.auth0_token_manager)
        self.a2a_client = A2AClient(
            auth_resolver=ToolAuthResolver(token_manager=self.auth0_token_manager),
        )
        self.mcp_session_pool = MCPSessionPool()
        self.prompt_service = PromptService()
        self.guardrails = GuardrailService()
        self.feedback = FeedbackService()
        self.category_token_client = CategoryAgentTokenClient()

        # ── Layer 5: Depends on mcp_client + prompt_service ─
        self.loader = SkillLoader(
            mcp_client=self.mcp_client,
            prompt_service=self.prompt_service,
        )

        # ── Layer 6: Embeddings (standalone, lazy model load) ──
        self.embedding_service = EmbeddingService()

        # ── Layer 7: Router (needs DB + embeddings for utterance routing) ──
        self.router = SkillRouter(
            db_manager=self.db,
            embedding_service=self.embedding_service,
        )

        logger.info("ServiceContainer ready")

    def close(self) -> None:
        """Gracefully shut down all services that hold external resources."""
        self.db.close()
        self.mcp_session_pool.close()
        logger.info("ServiceContainer closed")
