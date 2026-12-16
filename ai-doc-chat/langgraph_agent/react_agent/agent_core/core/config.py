"""
Configuration management for ReAct Agent.
"""
import os
from typing import Optional
from dataclasses import dataclass, field


@dataclass
class Config:
    """
    Application configuration with environment variable support.

    Attributes:
        aws_region: AWS region for services
        db_host: RDS database host
        db_port: RDS database port
        db_secret_name: AWS Secrets Manager secret name for DB credentials
        kendra_mcp_base_url: Base URL for Kendra MCP server
        openai_api_key: OpenAI API key (optional, can use env var)
        langgraph_execution_mode: Mode for LangGraph execution (streaming or polling)
        log_level: Logging level
        enable_tracing: Enable LangSmith tracing
        langsmith_api_key: LangSmith API key for tracing
        langsmith_project: LangSmith project name
    """

    aws_region: str = field(default_factory=lambda: os.getenv("AWS_REGION", "us-west-2"))
    db_host: str = field(default_factory=lambda: os.getenv("DB_HOST", "langgraph-config-db.c3wmgeasolxo.us-west-2.rds.amazonaws.com"))
    db_port: int = field(default_factory=lambda: int(os.getenv("DB_PORT", "5432")))
    db_secret_name: Optional[str] = field(default_factory=lambda: os.getenv("DB_SECRET_NAME"))

    kendra_mcp_base_url: str = field(
        default_factory=lambda: os.getenv(
            "KENDRA_MCP_BASE_URL",
            "http://internal-enhanced-kendra-mcp-alb-645566973.us-west-2.elb.amazonaws.com/kendra"
        )
    )

    openai_api_key: Optional[str] = field(default_factory=lambda: os.getenv("OPENAI_API_KEY"))

    langgraph_execution_mode: str = field(default_factory=lambda: os.getenv("LANGGRAPH_EXECUTION_MODE", "streaming"))
    log_level: str = field(default_factory=lambda: os.getenv("LOG_LEVEL", "INFO"))

    enable_tracing: bool = field(default_factory=lambda: os.getenv("LANGSMITH_TRACING_V2", "false").lower() == "true")
    langsmith_api_key: Optional[str] = field(default_factory=lambda: os.getenv("LANGSMITH_API_KEY"))
    langsmith_project: str = field(default_factory=lambda: os.getenv("LANGSMITH_PROJECT", "react-agent-prod"))

    def __post_init__(self):
        """Validate configuration after initialization."""
        # Set up LangSmith tracing if enabled
        if self.enable_tracing and self.langsmith_api_key:
            os.environ["LANGCHAIN_TRACING_V2"] = "true"
            os.environ["LANGCHAIN_API_KEY"] = self.langsmith_api_key
            os.environ["LANGCHAIN_PROJECT"] = self.langsmith_project

    @classmethod
    def from_env(cls) -> 'Config':
        """
        Create configuration from environment variables.

        Returns:
            Config instance populated from environment
        """
        return cls()

    def validate(self) -> bool:
        """
        Validate required configuration is present.

        Returns:
            True if valid, raises ValueError if invalid
        """
        if not self.aws_region:
            raise ValueError("AWS_REGION is required")

        if not self.db_host:
            raise ValueError("DB_HOST is required")

        if not self.kendra_mcp_base_url:
            raise ValueError("KENDRA_MCP_BASE_URL is required")

        return True
