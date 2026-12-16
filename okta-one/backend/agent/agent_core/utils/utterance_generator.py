"""
Utterance Generator — Creates synthetic utterances for skill routing.

Uses an LLM to paraphrase seed utterances into diverse phrasings.
The generated utterances are used to populate skill_utterance embeddings
for multi-utterance routing (higher accuracy than single-description embedding).

Patterns followed:
  - LLM structured output via Pydantic (same as SkillSelectionList in router.py)
  - get_router_llm() from src/core/llm.py (Haiku — cheap/fast)
"""
from observability import get_logger
import time
from typing import List

from pydantic import BaseModel, Field
from langchain_core.messages import SystemMessage, HumanMessage

from agent_core.core.llm import get_router_llm
from agent_core.core.prompt_config import PromptConfig

logger = get_logger(__name__)


class GeneratedUtterances(BaseModel):
    """Structured output from the LLM."""
    utterances: List[str] = Field(
        description="List of diverse user queries that would invoke this skill"
    )


# Imported from PromptConfig — edit in src/core/prompt_config.py
GENERATION_PROMPT = PromptConfig.UTTERANCE_GENERATION_PROMPT


async def generate_utterances(
    skill_name: str,
    skill_description: str,
    seed_utterances: List[str],
    category_context: str = "General",
    count: int = 20,
) -> List[str]:
    """
    Generate synthetic utterances from seed examples.

    Args:
        skill_name: Name of the skill
        skill_description: What the skill does
        seed_utterances: 5-10 human-written example phrases
        category_context: Category name or context description
        count: Number of synthetic utterances to generate (default 20)

    Returns:
        List of generated utterance strings (does NOT include the seeds)

    Raises:
        Exception: If LLM call fails
    """
    start = time.time()

    # Format seed utterances as a numbered list
    seed_text = "\n".join(f"  - {u}" for u in seed_utterances if u.strip())

    prompt_text = GENERATION_PROMPT.format(
        count=count,
        skill_name=skill_name,
        skill_description=skill_description,
        category_context=category_context,
        seed_utterances=seed_text,
    )

    # Use the same cheap/fast model as the router
    base_llm = await get_router_llm()
    llm = base_llm.with_structured_output(GeneratedUtterances)

    result: GeneratedUtterances = await llm.ainvoke([
        SystemMessage(content=PromptConfig.UTTERANCE_GENERATOR_SYSTEM),
        HumanMessage(content=prompt_text),
    ])

    # Deduplicate against seed utterances (case-insensitive)
    seed_lower = {s.strip().lower() for s in seed_utterances if s.strip()}
    generated = [
        u.strip()
        for u in result.utterances
        if u.strip() and u.strip().lower() not in seed_lower
    ]

    # Remove duplicates within generated list (maintain order)
    seen: set = set()
    unique: List[str] = []
    for u in generated:
        key = u.lower()
        if key not in seen:
            seen.add(key)
            unique.append(u)

    elapsed = time.time() - start

    if len(unique) < count:
        logger.warning(
            f"Generated {len(unique)} utterances for '{skill_name}' "
            f"(requested {count}) in {elapsed:.1f}s"
        )
    else:
        logger.info(
            f"Generated {len(unique)} utterances for '{skill_name}' in {elapsed:.1f}s"
        )

    return unique
