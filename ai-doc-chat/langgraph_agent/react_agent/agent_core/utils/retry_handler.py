"""Retry handler for agent invocations with exponential backoff."""
import asyncio
import logging
from typing import Any, Callable, TypeVar
from botocore.exceptions import ClientError

logger = logging.getLogger(__name__)

T = TypeVar('T')


class RetryHandler:
    """Handles retry logic with exponential backoff for throttling errors."""
    
    @staticmethod
    async def invoke_with_retry(
        agent: Any,
        inputs: dict,
        max_retries: int = 3,
        base_delay: float = 2.0
    ) -> Any:
        """
        Invoke agent with exponential backoff retry logic for throttling errors.
        
        Args:
            agent: The agent to invoke
            inputs: Input dictionary for the agent
            max_retries: Maximum number of retry attempts
            base_delay: Base delay in seconds for exponential backoff
            
        Returns:
            Agent result
            
        Raises:
            Exception: If all retries exhausted or non-retryable error occurs
        """
        for attempt in range(max_retries + 1):
            try:
                result = await agent.ainvoke(inputs)
                if attempt > 0:
                    logger.info(f"Successfully invoked agent after {attempt} retries")
                return result
                
            except ClientError as e:
                error_code = e.response.get('Error', {}).get('Code', '')
                
                if error_code == 'ThrottlingException':
                    if attempt < max_retries:
                        wait_time = (2 ** attempt) * base_delay
                        logger.warning(
                            f"ThrottlingException on attempt {attempt + 1}/{max_retries + 1}. "
                            f"Retrying in {wait_time}s..."
                        )
                        await asyncio.sleep(wait_time)
                        continue
                    else:
                        logger.error(f"Max retries ({max_retries}) exceeded for ThrottlingException")
                        raise
                else:
                    logger.error(f"Non-retryable ClientError: {error_code}")
                    raise
                    
            except Exception as e:
                logger.error(f"Unexpected error: {type(e).__name__}: {str(e)}")
                raise
        
        raise Exception("Retry logic failed unexpectedly")