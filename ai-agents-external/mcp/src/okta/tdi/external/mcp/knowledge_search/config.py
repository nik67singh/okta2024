"""
Knowledge Search MCP server configuration.

Loads Bedrock Knowledge Base settings from environment variables.
In mock mode, uses sensible defaults and skips AWS connectivity.
"""

import os
from typing import Tuple

from okta.tdi.external.mcp.common.config import BaseTransportConfig


# TODO: DUPLICATED, THERE IS COMMON ENV MODULE USED ACROSS THE APP FOR ALL THE CONFIGURATIONS


class KnowledgeSearchConfig(BaseTransportConfig):
    """Configuration for Knowledge Search MCP server — loaded once at startup."""

    def __init__(self):
        super().__init__()
        self.knowledge_base_id: str = ""
        self.aws_region: str = ""
        self.preferred_domains: Tuple[str, ...] = ()
        self.rerank_model_id: str = ""
        self.rerank_enabled: bool = False

    def load(self, args=None) -> "KnowledgeSearchConfig":
        """
        Load configuration from environment variables.

        Returns:
            Self for chaining
        """
        # Load base transport config (mock_mode, transport, http settings)
        self.load_transport(args)

        self.knowledge_base_id = os.getenv("KNOWLEDGE_BASE_ID", "").strip()
        self.aws_region = os.getenv("AWS_REGION", "").strip()

        # DEPRECATED: needs to be deleted
        self.mock_mode = False

        if self.mock_mode:
            # In mock mode, use sensible defaults if not explicitly set
            self.knowledge_base_id = self.knowledge_base_id or "MOCK_KB"
            self.aws_region = self.aws_region or "us-mock-1"
        else:
            if not self.knowledge_base_id:
                raise ValueError("KNOWLEDGE_BASE_ID environment variable is required")
            if not self.aws_region:
                raise ValueError("AWS_REGION environment variable is required")

        self.preferred_domains = tuple(
            d.strip()
            for d in os.getenv("KB_PREFERRED_DOMAINS", "okta.com,auth0.com").split(",")
            if d.strip()
        )

        # Re-ranking: enable with RERANK_MODEL_ID env var
        self.rerank_model_id = os.getenv("RERANK_MODEL_ID", "amazon.rerank-v1:0").strip()
        self.rerank_enabled = os.getenv("RERANK_ENABLED", "true").strip().lower() in ("true", "1", "yes")

        return self
