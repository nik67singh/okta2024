"""Cache compiled agents to avoid recompilation."""
import logging
from typing import Any, Optional

logger = logging.getLogger(__name__)


class AgentCacheService:
    """Manages caching of compiled agents."""
    
    def __init__(self):
        self._cache: dict[str, Any] = {}
    
    def generate_key(
        self,
        llm: Any,
        system_prompt: str,
        tools_count: int
    ) -> str:
        """
        Generate cache key from agent configuration.
        
        Args:
            llm: Language model instance
            system_prompt: System prompt string
            tools_count: Number of tools
            
        Returns:
            Cache key string
        """
        llm_name = getattr(llm, 'model_name', str(llm))
        prompt_hash = hash(str(system_prompt))
        
        return f"{llm_name}:{prompt_hash}:{tools_count}"
    
    def get(self, key: str) -> Optional[Any]:
        """
        Get cached agent by key.
        
        Args:
            key: Cache key
            
        Returns:
            Cached agent or None
        """
        agent = self._cache.get(key)
        if agent:
            logger.info(f"Cache HIT for key: {key[:50]}...")
        return agent
    
    def set(self, key: str, agent: Any) -> None:
        """
        Cache compiled agent.
        
        Args:
            key: Cache key
            agent: Compiled agent
        """
        self._cache[key] = agent
        logger.info(f"Cached agent with key: {key[:50]}... (total cached: {len(self._cache)})")
    
    def clear(self) -> None:
        """Clear all cached agents."""
        count = len(self._cache)
        self._cache.clear()
        logger.info(f"Cleared {count} cached agents")