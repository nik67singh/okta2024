"""
Skill Registry - DB interface for skill discovery and config retrieval.

Two query patterns:
  1. get_enabled_skills()   → v_skill_router view  (lightweight, for router)
  2. get_skill_config()     → v_skill_config view   (full config, after routing)

Wraps DatabaseManager and owns the caching strategy for skills.
"""
import asyncio
from observability import get_logger
from typing import Optional, List, Dict, Any

from agent_core.core.database import DatabaseManager
from agent_core.core.errors import AgentError, ErrorCode

logger = get_logger(__name__)


class SkillNotFoundError(AgentError):
    """Raised when a requested skill doesn't exist or is disabled."""

    def __init__(self, message: str):
        super().__init__(message, error_code=ErrorCode.SKILL_NOT_FOUND)


class SkillRegistry:
    def __init__(self, db: Optional[DatabaseManager] = None):
        self.db = db or DatabaseManager()
        logger.info("SkillRegistry initialized")

    async def get_enabled_skills(self) -> List[Dict[str, Any]]:
        """
        Returns lightweight skill list for the router.
        Shape: [{ skill_id, skill_name, skill_description,
                  skill_type, category_name }]
        Hits v_skill_router view - no tool details included.
        """
        skills = await asyncio.to_thread(self.db.get_enabled_skills)
        logger.info(f"Registry returned {len(skills)} enabled skills")
        return skills

    async def get_skill_config(self, skill_id: str) -> Dict[str, Any]:
        """
        Returns full skill config after routing has selected a skill.
        Shape: { skill_id, skill_name, system_prompt_name, tools: [...], kendra_config,
                 skill_type, escalation_rule, pii_policy, guardrail_config }
        Hits v_skill_config view.
        """
        config = await asyncio.to_thread(self.db.get_skill_config, skill_id)
        if config is None:
            raise SkillNotFoundError(f"Skill {skill_id} not found or disabled")
        logger.info(f"Registry returned full config for skill {skill_id}")
        return config

    async def get_skills_by_ids(self, skill_ids: List[str]) -> List[Dict[str, Any]]:
        """
        Fetch routing metadata for specific skill IDs, bypassing the active filter.
        Used for pinned-skill testing only.
        """
        skills = await asyncio.to_thread(self.db.get_skills_by_ids, skill_ids)
        logger.info(f"Registry returned {len(skills)} pinned skills")
        return skills

    async def get_active_skills_by_category_ids(
        self,
        category_ids: List[str],
    ) -> List[Dict[str, Any]]:
        """Fetch active skills for pinned categories without admitting drafts."""
        return await asyncio.to_thread(
            self.db.get_active_skills_by_category_ids,
            category_ids,
        )

    async def get_skill_config_pinned(self, skill_id: str) -> Dict[str, Any]:
        """
        Fetch full skill config without status = 'active' filter.
        Used for pinned-skill testing to allow non-active skills to execute.
        """
        config = await asyncio.to_thread(self.db.get_skill_config_pinned, skill_id)
        if config is None:
            raise SkillNotFoundError(f"Pinned skill {skill_id} not found or deleted")
        logger.info(f"Registry returned pinned config for skill {skill_id}")
        return config

    async def refresh_skill(self, skill_id: str):
        """
        Bust cache for a specific skill.
        Called by admin API when a skill config is updated in DB.
        """
        self.db.invalidate_cache(skill_id)
        logger.info(f"Cache refreshed for skill {skill_id}")

    async def get_agent_tool(self, tool_id: str) -> Optional[Dict[str, Any]]:
        """Fetch a single agent_tools row by tool_id.

        Used to resolve ``escalation_rule.rules[*].tool_id`` to a runtime tool
        config (server URL, auth_method, secret) before invoking the MCP tool.
        Returns None if the tool is missing or soft-deleted.
        """
        if not tool_id:
            return None
        return await asyncio.to_thread(self.db.get_agent_tool, tool_id)
