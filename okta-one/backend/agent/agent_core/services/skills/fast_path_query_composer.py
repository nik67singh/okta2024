"""LLM-backed Kendra query composer — folds user context into search
phrasings via the shared skill-tool schema (skill_query_tool.py).

Used on the fast path (reasoner_think skipped) to compose the initial
queries, and on the reasoner path as a supplementary call to layer in a
skill's own `## Search Guidance` (not available to the reasoner, which
picks skills before load_skill fetches their system prompt).

Uses get_router_llm (Nova Lite) rather than the tiny topic-detection model —
a small model isn't reliable at free-form query composition (it drifts to
echoing the tool description), but the full reasoner LLM is overkill for a
single one-off tool call."""
from observability import get_logger

from langchain_core.messages import SystemMessage, HumanMessage

from agent_core.core.llm import get_router_llm
from agent_core.services.skills.skill_query_tool import build_local_skill_tools, compose_kendra_queries

logger = get_logger(__name__)

_BASE_INSTRUCTION = (
    "Call the {tool_name} tool for the question below. In the `query` argument, "
    "don't just repeat the question verbatim — personalize it using the context above.\n\n"
    "MANDATORY (when present in the context above): include the user's country. If it looks like "
    "a short code, also include your best-effort natural-language expansion alongside it (e.g. "
    "\"IN\" becomes \"India (IN)\") rather than replacing it. If the country is missing, do NOT "
    "guess it. This knowledge base is organized by country, so dropping a provided country is a "
    "bug. Never substitute city/office or department for country.\n\n"
    "ALSO include any other personalization detail (city/office from `location`, stripped of an "
    "\"(Office)\" suffix; department; etc.) whenever it could plausibly be relevant.\n\n"
    "SEPARATELY, in `queries`: if the question names a specific document, letter, form, or policy "
    "by name, also supply a PROCEDURAL phrasing of what the user is trying to DO (e.g. \"No "
    "Objection Certification letter\" → \"how to generate a letter in Workday\"), since the "
    "knowledge base often documents how-to steps under a generic heading rather than the specific "
    "term the user used. This is for information lookups only: omit `queries` when the question is "
    "already generic, and when the request is to perform an action (create, file, submit, update).\n\n"
    "None of this is PII — put it in `query`/`queries`, not `context`. Actual PII (name, email, "
    "manager, employee ID) must go in `context` instead."
)


class FastPathQueryComposer:
    """LLM-backed Kendra query composer."""

    def __init__(self):
        self._llm = None

    async def _get_llm(self):
        if self._llm is None:
            self._llm = await get_router_llm()
        return self._llm

    async def compose(
        self, question: str, active_skill: dict, user_info: str, search_guidance: str = "",
    ) -> list[str]:
        """Return up to MAX_KENDRA_QUERIES query phrasings, falling back to
        [question] on missing context or any failure.

        `search_guidance` (optional) is a skill's own `## Search Guidance`
        section, appended as an override/addition to the default
        personalization + procedural-phrasing instructions above — a skill
        creator can steer or turn off any default that doesn't fit their
        knowledge base. retrieval_executor fires every returned query
        concurrently and merges results.
        """
        question = (question or "").strip()
        if not question or not (user_info or search_guidance):
            return [question]

        tool = build_local_skill_tools([active_skill or {}])[0]
        try:
            llm = await self._get_llm()
            instruction = f"{user_info}\n\n" + _BASE_INSTRUCTION.format(tool_name=tool.name)
            if search_guidance:
                instruction += (
                    "\n\nSkill-specific search guidance (follow this over the "
                    f"defaults above where they conflict):\n{search_guidance}"
                )
            response = await llm.bind_tools([tool], tool_choice="any").ainvoke([
                SystemMessage(content=instruction),
                HumanMessage(content=question),
            ])
            tool_calls = response.tool_calls or []
            if not tool_calls:
                logger.warning(
                    "FastPathQueryComposer got no tool call; falling back to raw question",
                    event_type="fast_path_query_composer_no_tool_call",
                )
                return [question]
            queries = compose_kendra_queries(tool_calls[0].get("args", {}))
        except Exception as e:
            logger.warning(
                f"FastPathQueryComposer failed; falling back to raw question: {e}",
                event_type="fast_path_query_composer_error",
            )
            return [question]

        logger.info(
            "Kendra queries composed",
            event_type="fast_path_query_composed",
            composed_queries=queries,
        )
        return queries or [question]
