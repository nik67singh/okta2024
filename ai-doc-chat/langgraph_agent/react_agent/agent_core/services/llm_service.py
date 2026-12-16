"""
LLM Service for multi-provider LLM management.

This module handles:
- Querying database for LLM configuration
- Creating LLM instances based on provider (OpenAI, Anthropic, Bedrock)
- Fallback to default LLM if database config not found
"""
import os
import logging
import asyncio
from ..core import SecretsManager
from typing import Optional, Dict, Any, List

logger = logging.getLogger(__name__)


class LLMService:
    """Service for creating and managing LLM instances."""

    def __init__(self, db_manager):
        """
        Initialize LLM service.

        Args:
            db_manager: DatabaseManager instance
        """
        self.db_manager = db_manager

    async def get_llm(self, agent_id: str, config_type: str = 'answer'):
        """
        Get LLM instance for an agent.

        Queries database using DatabaseManager.get_llm_config() and creates
        appropriate LLM instance based on model name.

        Args:
            agent_id: Agent UUID
            config_type: Config type ('answer', 'query_generation', etc.)

        Returns:
            LLM instance (OpenAI or Bedrock)
        """
        # Get LLM config from database using existing method
        llm_config = self.db_manager.get_llm_config(agent_id, config_type=config_type)

        if not llm_config:
            logger.warning(f"No LLM config found for agent {agent_id}, using default")
            return await self._get_default_llm()

        # Extract config
        model_name = llm_config.get('model', '')
        temperature = 0.0
        max_tokens = 1024

        # Parse model_config if present
        model_config = llm_config.get('model_config', {})
        if isinstance(model_config, dict):
            # Ensure proper type casting from database values (could be strings)
            temperature = float(model_config.get('temperature', 0.0))
            max_tokens = int(model_config.get('max_tokens', 1024))

        logger.info(
            f"Creating LLM: model={model_name}, "
            f"temperature={temperature}, "
            f"max_tokens={max_tokens}, "
        )

        # Create LLM based on provider
        return await self._create_llm(model_name, temperature, max_tokens)

    async def _create_llm(self, model_name: str, temperature: float, max_tokens: int):
        """
        Create LLM instance based on model name.

        Supports:
        - OpenAI (GPT models)
        - Bedrock (all other models including Claude)

        Args:
            model_name: Model identifier
            temperature: Sampling temperature
            max_tokens: Maximum tokens to generate

        Returns:
            LLM instance
        """
        # OpenAI models
        if 'gpt' in model_name.lower():
            from langchain_openai import ChatOpenAI
            import httpx
            await asyncio.to_thread(self._load_secrets)
            
            # Build kwargs dictionary
            kwargs = {
                "model": model_name,
                "max_tokens": max_tokens,
                "http_client": httpx.Client(verify=False),
                "http_async_client": httpx.AsyncClient(verify=False)
            }
            
            # Only include temperature if > 0 (gpt-5.2-chat-latest doesn't support 0)
            if temperature > 0:
                kwargs["temperature"] = temperature
            
            return ChatOpenAI(**kwargs)

        # All other models use Bedrock (including Claude)
        else:
            return await self._get_bedrock_llm(model_name, temperature, max_tokens)


    def _load_secrets(self):
        logger.info("Loading secrets from Secrets Manager...")  
        """Load secrets from AWS Secrets Manager (blocking call)."""
        _secrets_manager = SecretsManager()
        _secrets_manager.get_openai_api_key()

    async def _get_bedrock_llm(
        self,
        model_id: str,
        temperature: float,
        max_tokens: int,
    ):
        """
        Create Bedrock LLM instance using Converse API with retry logic.

        Args:
            model_id: Bedrock model ID
            temperature: Sampling temperature
            max_tokens: Maximum tokens

        Returns:
            ChatBedrockConverse instance with configured retry logic
        """
        from langchain_aws import ChatBedrockConverse
        import boto3
        from botocore.config import Config as BotoConfig

        # Map model names to Bedrock IDs if needed
        bedrock_model_map = {
            "claude-3-opus": "anthropic.claude-3-opus-20240229-v1:0",
            "claude-3-sonnet": "anthropic.claude-3-sonnet-20240229-v1:0",
            "claude-3-haiku": "anthropic.claude-3-haiku-20240307-v1:0"
        }

        # Use mapped ID if available, otherwise use as-is
        final_model_id = bedrock_model_map.get(model_id, model_id)

        # Configure boto3 with exponential backoff retry strategy
        # This handles ThrottlingException and other retryable errors
        retry_config = BotoConfig(
            region_name=os.getenv("AWS_REGION", "us-west-2"),
            retries={
                'max_attempts': 10,  # Increased from default 4 to 10
                'mode': 'adaptive'   # Adaptive mode adjusts retry timing based on response
            }
        )

        # Create Bedrock client with retry configuration
        bedrock_client = await asyncio.to_thread(
            boto3.client,
            'bedrock-runtime',
            config=retry_config
        )

        # Create in thread for compatibility
        llm = await asyncio.to_thread(
            ChatBedrockConverse,
            client=bedrock_client,
            model=final_model_id,
            temperature=temperature,
            max_tokens=max_tokens
        )
        
        logger.info(f"Created Bedrock LLM with retry config: max_attempts=10, mode=adaptive")
        return llm

    async def _get_default_llm(self):
        """
        Get default LLM (Bedrock Claude 3 Sonnet using Converse API).

        Returns:
            Default LLM instance
        """
        return await self._get_bedrock_llm(
            "anthropic.claude-3-sonnet-20240229-v1:0",
            0.0,
            1024
        )
