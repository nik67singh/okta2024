"""Skill-tool schema and query composition for LLM-driven retrieval queries.

Shared by the reasoner's ReAct loop and the fast-path composer
(fast_path_query_composer.py). `queries` lets the LLM supply alternate
phrasings of the same request, since a document may describe a procedure
generically without naming the specific term a user used (e.g. "how do I
generate a letter in Workday" vs. "No Objection Certification letter").
Skills can also steer phrasing with a `## Search Guidance` section in their
LangSmith Hub system prompt — see extract_search_guidance(). A trailing
`## Response Disclaimer` section is split off for postprocess to append — see
split_response_disclaimer()."""
import re
from typing import Optional

from langchain_core.tools import StructuredTool

from agent_core.utils.text import sanitize_skill_name

# Hard cap on distinct search phrasings fired per turn (LLM-supplied
# `queries` + the raw-question fallback) — bounds latency/cost.
MAX_KENDRA_QUERIES = 3

# Skill creators add this heading to their LangSmith Hub system prompt to
# give query-phrasing hints specific to their own knowledge base.
SEARCH_GUIDANCE_MARKER = "## Search Guidance"


def extract_search_guidance(system_prompt: str) -> str:
    """Return a skill's `## Search Guidance` section, or "" if absent."""
    if not system_prompt or SEARCH_GUIDANCE_MARKER not in system_prompt:
        return ""
    _, _, rest = system_prompt.partition(SEARCH_GUIDANCE_MARKER)
    section, _, _ = rest.partition("\n##")
    return section.strip()


# Skill creators add this heading to their LangSmith Hub system prompt to have
# the platform append a fixed disclaimer to every reply (BTGAI-4126). The
# section runs to the end of the prompt, so put it LAST: it may contain its own
# headings, and anything after it would become part of the disclaimer.
RESPONSE_DISCLAIMER_MARKER = "## Response Disclaimer"


def split_response_disclaimer(system_prompt: str) -> tuple[str, Optional[str]]:
    """Split a skill prompt into ``(prompt_without_section, disclaimer)``.

    The heading must be on its own line (matched case-insensitively). The
    disclaimer is everything after that line, kept as authored except for the
    blank lines around it; ``None`` when the heading is absent or the section
    is empty. The section is removed from the returned prompt so the model
    never sees the disclaimer as an instruction and cannot reword it.
    """
    if not system_prompt:
        return system_prompt, None
    match = _RESPONSE_DISCLAIMER_HEADING.search(system_prompt)
    if not match:
        return system_prompt, None
    disclaimer = system_prompt[match.end():].strip("\r\n")
    prompt = system_prompt[:match.start()].rstrip()
    return prompt, (disclaimer if disclaimer.strip() else None)


# `\r?` so CRLF prompts match: multiline `$` anchors before `\n`, not `\r\n`.
_RESPONSE_DISCLAIMER_HEADING = re.compile(
    r"^[ \t]*" + re.escape(RESPONSE_DISCLAIMER_MARKER) + r"[ \t]*\r?$",
    re.IGNORECASE | re.MULTILINE,
)


def build_local_skill_tools(available_skills: list[dict]) -> list:
    """Build LangChain tool definitions from available_skills metadata.

    Each skill becomes a tool with args: query, queries (optional), context
    (optional). Tools are SCHEMA ONLY — callers intercept the tool_call args,
    nothing here executes a skill.
    """
    tools = []
    for skill in available_skills:
        skill_name = skill.get("skill_name", "unknown")
        skill_desc = skill.get("skill_description", "No description available.")

        safe_name = sanitize_skill_name(skill_name)

        def _skill_fn(
            query: str,
            queries: list[str] | None = None,
            context: str = "",
        ) -> str:
            """Execute a skill with the given query.

            Args:
                query: A self-contained task description of what this skill should
                    do — preserve the OPERATION (e.g. open a case vs. explain a
                    policy) and CONSTRAINTS (country, department, role). Not merely
                    a search keyword. Include non-PII contextual terms. No PII, no newlines.
                queries: Only for information lookups: up to 2 ADDITIONAL search
                    phrasings taking a genuinely DIFFERENT angle on the same
                    request — not rewordings of `query`. Documents often describe a
                    procedure generically (e.g. "how to generate a letter in
                    Workday") without naming the specific term the user used (e.g.
                    "NOC letter") — a query built only from the user's wording can
                    miss that document. Add a procedural rephrasing when the request
                    names a specific document, letter, policy, or form. Omit
                    `queries` when `query` is already generic, and omit it when the
                    request is to perform an action (create, file, submit, update).
                    Same PII rules as `query`.
                context: Context for LLM reasoning only — never reaches search index.
                    Safe to include PII (email, names) and prior skill results here.
            """
            return query

        tool = StructuredTool.from_function(
            func=_skill_fn,
            name=safe_name,
            description=skill_desc,
            parse_docstring=True,
        )
        tools.append(tool)
    return tools


def build_a2a_skill_tools(available_skills: list[dict]) -> list:
    """Build LangChain tool definitions for A2A skills from available_skills metadata.

    Each skill becomes a tool with a single `query` arg — the request for the
    remote agent. It is named `query` (not `message`) so the reasoner's
    compose_skill_query / redundancy check read it like a local skill's.
    Tools are SCHEMA ONLY — callers intercept the tool_call args.
    """
    tools = []
    for skill in available_skills:
        skill_name = skill.get("skill_name", "unknown")
        skill_desc = 'This tool represents the A2A Agent. When calling this tool, the query will be sent to the remote agent.\n\n'
        skill_desc += skill.get("skill_description", "No description available.")

        safe_name = sanitize_skill_name(skill_name)

        def _skill_fn(
            query: str,
        ) -> str:
            """Execute a skill with the given query.

            Args:
                query: A self-contained request for the remote agent — preserve
                    the OPERATION and CONSTRAINTS the user stated.
            """
            return query

        tool = StructuredTool.from_function(
            func=_skill_fn,
            name=safe_name,
            description=skill_desc,
            parse_docstring=True,
        )
        tools.append(tool)
    return tools


def compose_skill_query(tool_args: dict) -> str:
    """Compose a single enriched query string from a tool_call's args.

    Merges query + queries + context into one string for the skill's own
    task/answer input (as opposed to compose_kendra_queries, which excludes
    PII and keeps each angle as a separate list entry rather than merging).
    """
    parts = []

    query = tool_args.get("query", "")
    if query:
        parts.append(query)

    queries = tool_args.get("queries") or []
    if queries:
        parts.append("\n\nAdditional queries to address:")
        for i, q in enumerate(queries, 1):
            parts.append(f"  {i}. {q}")

    context = tool_args.get("context", "")
    if context:
        parts.append(f"\n\nContext from prior research:\n{context}")

    return "\n".join(parts) if parts else query


def clean_query(s: str) -> str:
    """Collapse all internal whitespace (not just trim ends) and return the
    cleaned string. Shared normalization for query text — callers building
    a case-insensitive dedup key should also collapse whitespace this way,
    so "NOC  letter" (double space) and "NOC letter" count as one phrasing.
    """
    return " ".join((s or "").split())


def dedup_key(s: str) -> str:
    """Case-insensitive, whitespace-collapsed dedup key for a query string."""
    return clean_query(s).lower()


def compose_kendra_queries(tool_args: dict) -> list[str]:
    """Return `query` + `queries` as separate, deduped, whitespace-cleaned
    strings (not concatenated — each phrasing must be fired independently),
    capped at MAX_KENDRA_QUERIES. No context block, no PII.
    """
    candidates = [clean_query(tool_args.get("query") or "")]
    candidates.extend(clean_query(q) for q in (tool_args.get("queries") or []))

    seen: set[str] = set()
    deduped: list[str] = []
    for q in candidates:
        if not q:
            continue
        key = q.lower()
        if key in seen:
            continue
        seen.add(key)
        deduped.append(q)

    return deduped[:MAX_KENDRA_QUERIES]
