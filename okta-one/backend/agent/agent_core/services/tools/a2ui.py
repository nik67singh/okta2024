"""
a2ui — component delegation for domain MCP servers (e.g. Revenue AI).

A domain MCP tool can return an A2UI envelope instead of data:

    {"type": "a2ui",
     "content": {"scope": "revai", "component": "pull_engagement_history",
                 "parameters": {...}}}

That is a request for the *client* to render a domain-owned UI component, not
a result for the model to read. It is content, not a pause (no HITL):
execute_mcp_tool collects the payload into ``a2ui_components`` and ends the
skill; postprocess attaches it to the turn's AIMessage
(``response_metadata.a2ui``, alongside ``sources``) and the run completes. The
client renders the component under that message; submitting it is a NEW turn,
pinned back to ``skill_id`` so it reaches the same skill.

The agent never enumerates the component's fields — the domain package owns
layout and state (see the "Revenue AI - Standardizing Micro-Frontends with the
A2UI Protocol" RFD).
"""
import json
from typing import Any, Optional

A2UI_ENVELOPE_TYPE = "a2ui"

# Answer text for a turn that ends on a component. Clients without the
# component (or without A2UI support at all) still get a sensible reply.
DEFAULT_A2UI_PROMPT = "Fill in the details below to continue."


def extract_a2ui_payload(result: Any) -> Optional[dict]:
    """Return ``{scope, component, parameters}`` when ``result`` is an A2UI envelope, else None.

    Accepts the structured dict (MCP ``structured_content``) or its JSON string
    form (text-only content). Requires a non-empty ``scope`` and ``component``;
    anything else is treated as an ordinary tool result.
    """
    if isinstance(result, str):
        stripped = result.strip()
        if not stripped.startswith("{"):
            return None
        try:
            result = json.loads(stripped)
        except ValueError:
            return None
    if not isinstance(result, dict) or result.get("type") != A2UI_ENVELOPE_TYPE:
        return None
    content = result.get("content")
    if not isinstance(content, dict):
        return None
    scope = content.get("scope")
    component = content.get("component")
    if not isinstance(scope, str) or not scope or not isinstance(component, str) or not component:
        return None
    parameters = content.get("parameters")
    return {
        "scope": scope,
        "component": component,
        "parameters": parameters if isinstance(parameters, dict) else {},
    }


def a2ui_prompt(components: list[dict]) -> str:
    """Answer text for a turn that ends on ``components``.

    Uses the first component's ``parameters.prompt`` when the domain supplied
    one, else ``DEFAULT_A2UI_PROMPT``.
    """
    for component in components:
        prompt = (component.get("parameters") or {}).get("prompt")
        if isinstance(prompt, str) and prompt.strip():
            return prompt.strip()
    return DEFAULT_A2UI_PROMPT
