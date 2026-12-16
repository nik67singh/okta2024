"""
ask_user — model-callable tool for asking the end-user a clarifying question.

The tool itself is a sentinel.  It is bound to the LLM only for skills that
have at least one HITL-gated MCP tool (see ``skill_supports_ask_user``) so
the model can emit a tool call named `ask_user`, but the actual handling
lives in execute_mcp_tool: that node intercepts the call, sets
``pending_hitl = {"kind": "ask_user", ..., "status": "awaiting"}``, and
exits the subgraph.  The outer graph routes to HumanInputNode, which
suspends via ``interrupt()`` until the API resume endpoint feeds the
user's reply back in as ``pending_hitl["resume_text"]`` on the same
HitlRecord.

The Pydantic schema is what the LLM sees in its tool spec.  ``coroutine``
must exist for ``llm.bind_tools`` + LangChain's async path; raising
NotImplementedError is a defence-in-depth signal that the call should
have been intercepted upstream.

Two call shapes are supported:

* ``questions=[...]`` — backwards-compatible text-only questions; each becomes
  a required ``input_text`` field.
* ``fields=[{label, type, options?, required?}, ...]`` — structured fields for
  ``select`` / ``multi_select`` / ``toggle`` / ``date_picker`` (or mixed types).
  Options are emitted as ``list[str]`` by the LLM and auto-slugified to the
  wire shape ``[{label, value}, ...]``.

When both are provided, ``fields`` wins.
"""
from typing import Any, Literal, Optional

from langchain_core.tools import StructuredTool
from pydantic import BaseModel, Field, model_validator

ASK_USER_TOOL_NAME = "ask_user"


FieldType = Literal["input_text", "select", "multi_select", "toggle", "date_picker"]


class AskUserFieldSpec(BaseModel):
    """One structured field the LLM asks the user to fill.

    The wire shape emitted downstream is a plain dict (``component_type`` +
    ``options`` as ``[{label, value}, ...]``); this model is only the LLM-facing
    input schema.
    """

    label: str = Field(..., min_length=1, description="Question text shown to the user.")
    type: FieldType = Field(
        default="input_text",
        description=(
            "Field kind. Use 'select' for one choice from a short list; "
            "'multi_select' for zero-or-more; 'toggle' for yes/no; "
            "'date_picker' for a calendar date; default 'input_text' for free text."
        ),
    )
    options: Optional[list[str]] = Field(
        default=None,
        description=(
            "Choice labels for 'select' / 'multi_select' (2-10 short strings). "
            "Ignored for other types."
        ),
    )
    required: Optional[bool] = Field(
        default=None,
        description=(
            "Whether the user must fill this. Defaults: True for input_text / "
            "select / multi_select / date_picker; False for toggle."
        ),
    )

    @model_validator(mode="after")
    def _coerce_bad_select(self):
        # A select/multi_select with no usable options can't render as a picker;
        # gracefully degrade to input_text so the user still gets asked, rather
        # than looping the LLM on a Pydantic error for a recoverable mistake.
        needs_opts = self.type in {"select", "multi_select"}
        has_opts = any(isinstance(o, str) and o.strip() for o in (self.options or []))
        if needs_opts and not has_opts:
            self.type = "input_text"
            self.options = None
        elif not needs_opts:
            self.options = None
        return self


class _AskUserArgs(BaseModel):
    questions: Optional[list[str]] = Field(
        default=None,
        description=(
            "Text-only questions (backwards compatible). Each becomes one "
            "required text input. Prefer 'fields' when any answer belongs to a "
            "fixed set, is yes/no, or is a date."
        ),
    )
    fields: Optional[list[AskUserFieldSpec]] = Field(
        default=None,
        max_length=10,
        description=(
            "Structured fields for select / multi_select / toggle / date_picker "
            "(or mixed types). When both 'fields' and 'questions' are provided, "
            "'fields' is used."
        ),
    )

    @model_validator(mode="after")
    def _require_one(self):
        has_f = bool(self.fields)
        has_q = bool(self.questions) and any(
            isinstance(q, str) and q.strip() for q in self.questions
        )
        if not has_f and not has_q:
            raise ValueError(
                "ask_user requires either non-empty `fields` or non-empty `questions`."
            )
        return self


async def _ask_user_unreachable(**kwargs) -> str:
    raise NotImplementedError(
        "ask_user must be intercepted by ExecuteMCPToolNode — reaching this "
        "implementation indicates the interception path was bypassed."
    )


ASK_USER_TOOL = StructuredTool.from_function(
    coroutine=_ask_user_unreachable,
    name=ASK_USER_TOOL_NAME,
    description=(
        "Ask the user one or a few closely related clarifying questions and "
        "pause for their reply. Use only when required details are missing and "
        "cannot be inferred. Pass 'questions' for plain text prompts, or "
        "'fields' for structured pickers (select / multi_select / toggle / "
        "date_picker). The user's answers are returned as the tool result."
    ),
    args_schema=_AskUserArgs,
)


def clean_questions(questions: Any) -> list[str]:
    """Normalize the tool's ``questions`` arg into a list of non-empty strings.

    Tolerates a legacy single ``question`` string (wrapped into a one-item list)
    and drops blank/whitespace-only entries so the caller can treat an empty
    result as "malformed call".
    """
    if isinstance(questions, str):
        questions = [questions]
    if not isinstance(questions, list):
        return []
    return [q.strip() for q in questions if isinstance(q, str) and q.strip()]


def format_questions(questions: list[str]) -> str:
    """Render questions as a single text string (the ``question`` fallback).

    One question → returned verbatim (byte-identical to the legacy single-question
    behavior). Multiple → a numbered list so text-only clients still read cleanly.
    """
    if not questions:
        return ""
    if len(questions) == 1:
        return questions[0]
    return "\n".join(f"{i}. {q}" for i, q in enumerate(questions, start=1))


# ── Structured-field helpers ─────────────────────────────────────────────

_TYPE_DEFAULT_REQUIRED: dict[str, bool] = {
    "input_text": True,
    "select": True,
    "multi_select": True,
    "date_picker": True,
    "toggle": False,
}


def _slugify_option(label: str) -> str:
    """Turn an option label into a stable wire value (lowercase snake_case)."""
    safe = "".join(c if c.isalnum() else "_" for c in label.lower())
    safe = "_".join(part for part in safe.split("_") if part)
    return safe or "option"


def _options_to_wire(labels: list[str]) -> list[dict]:
    """Convert ``["Bonus pay", "Base salary"]`` → ``[{label, value}, ...]``.

    Dedupes by trimmed label (case-preserving). Slug collisions are disambiguated
    with a numeric suffix so every label maps to a unique value.
    """
    seen_labels: set[str] = set()
    seen_values: dict[str, int] = {}
    out: list[dict] = []
    for raw in labels or []:
        if not isinstance(raw, str):
            continue
        label = raw.strip()
        if not label or label in seen_labels:
            continue
        seen_labels.add(label)
        value = _slugify_option(label)
        n = seen_values.get(value, 0) + 1
        seen_values[value] = n
        if n > 1:
            value = f"{value}_{n}"
        out.append({"label": label, "value": value})
    return out


def _field_spec_to_wire(spec: Any, idx: int) -> dict:
    """Convert an ``AskUserFieldSpec`` or raw dict into the wire-shape field.

    Applies the type-based ``required`` default when the caller omitted it, and
    defensively downgrades select/multi_select to input_text when options end
    up empty (mirrors the Pydantic validator so raw-dict callers stay safe).
    """
    if isinstance(spec, AskUserFieldSpec):
        s = spec.model_dump()
    else:
        s = dict(spec or {})
    ftype = s.get("type") or "input_text"
    if ftype not in _TYPE_DEFAULT_REQUIRED:
        ftype = "input_text"
    required = s.get("required")
    if required is None:
        required = _TYPE_DEFAULT_REQUIRED.get(ftype, True)
    label = (s.get("label") or "").strip()
    wire: dict = {
        "id": f"q{idx}",
        "component_type": ftype,
        "label": label,
        "required": bool(required),
        "readonly": False,
    }
    if ftype in {"select", "multi_select"}:
        opts = _options_to_wire(s.get("options") or [])
        if not opts:
            wire["component_type"] = "input_text"
        else:
            wire["options"] = opts
    return wire


def build_ask_user_form(
    questions: Optional[list[str]] = None,
    fields: Optional[list] = None,
    *,
    submit_label: str = "Continue",
    submit_variant: Optional[str] = "secondary",
) -> dict:
    """Build the structured ``form`` payload carried on the ask_user interrupt.

    Prefers ``fields`` when given (each becomes one wire field with its
    ``component_type`` and options). Otherwise falls back to ``questions``, where
    each entry becomes a required ``input_text`` field keyed ``q1..qN``.

    ``submit_label`` / ``submit_variant`` let callers override the primary
    button — e.g. clarification pauses use ``"Complete"`` + ``"secondary"`` so
    the CTA reads differently from an in-skill ask_user submit.
    """
    if fields:
        wire_fields = [_field_spec_to_wire(f, idx=i) for i, f in enumerate(fields, start=1)]
    else:
        wire_fields = [
            {
                "id": f"q{i}",
                "component_type": "input_text",
                "label": q,
                "required": True,
                "readonly": False,
            }
            for i, q in enumerate(questions or [], start=1)
        ]
    submit_action: dict = {
        "id": "submit",
        "label": submit_label,
        "action": "submit",
    }
    if submit_variant:
        submit_action["variant"] = submit_variant
    return {
        "title": "A few more details",
        "description": "Please answer so I can continue.",
        "fields": wire_fields,
        # Cancel + Submit. Cancel first (destructive/secondary), Submit last,
        # matching the tool_approval convention. v1 clients drop ``actions``
        # (v1 HitlForm doesn't declare it); v2 surfaces it verbatim. A cancel
        # click is expected to resume the thread with ``{"message": "cancel"}``
        # (see ``_handle_ask_user``).
        "actions": [
            {
                "id": "cancel",
                "label": "Cancel",
                "action": "cancel",
                "variant": "floating",
            },
            submit_action,
        ],
    }


def _label_for_value(options: Any, value: Any) -> Optional[str]:
    """Look up a value's label in a select/multi_select options list."""
    for opt in options or []:
        if isinstance(opt, dict) and opt.get("value") == value:
            return str(opt.get("label") or "")
    return None


def _render_one(ctype: str, raw: Any, field: dict) -> str:
    """Render a single field's submitted value into user-visible text."""
    if ctype == "toggle":
        if isinstance(raw, bool):
            return "Yes" if raw else "No"
        s = str(raw).strip().lower()
        if s in {"true", "yes", "1"}:
            return "Yes"
        if s in {"false", "no", "0"}:
            return "No"
        return ""

    if ctype == "select":
        if not isinstance(raw, str) or not raw.strip():
            return ""
        return _label_for_value(field.get("options"), raw) or raw

    if ctype == "multi_select":
        if not isinstance(raw, (list, tuple)):
            return ""
        labels: list[str] = []
        for v in raw:
            if not isinstance(v, (str, int, float)):
                continue
            labels.append(_label_for_value(field.get("options"), v) or str(v))
        return ", ".join(l for l in labels if l)

    if ctype == "date_picker":
        return str(raw).strip() if raw else ""

    # input_text (default): skip None and filter None entries from lists so
    # a JSON ``null`` never renders as the literal string "None".
    if raw is None:
        return ""
    if isinstance(raw, (list, tuple)):
        parts = [
            str(v).strip()
            for v in raw
            if v is not None and str(v).strip()
        ]
        return ", ".join(parts)
    return str(raw).strip()


def render_form_answers(form: dict, values: dict) -> str:
    """Render submitted form ``values`` into a markdown ``Submitted summary``.

    Emits a bold header + one bullet per field (``- **Label:** value``), using
    each field's ``label`` and dispatching on ``component_type`` so toggles
    render "Yes"/"No" and select values are replaced by their labels for
    readability. Skips fields the user left blank (or non-required fields
    absent from ``values``). Returns "" when nothing was submitted so the
    empty-answer paths (no HumanMessage / "(no answer provided)" tool result)
    still fire cleanly.

    Single source of truth: the same string flows to ``resume_text``,
    ``HumanMessage.content`` (LLM memory), and the ToolMessage tool result.
    """
    fields = (form or {}).get("fields") or []
    lines: list[str] = []
    for field in fields:
        if not isinstance(field, dict):
            continue
        fid = field.get("id")
        label = field.get("label") or fid or ""
        ctype = field.get("component_type") or "input_text"
        raw = values.get(fid, "") if isinstance(values, dict) else ""
        rendered = _render_one(ctype, raw, field)
        if rendered:
            lines.append(f"- **{label}:** {rendered}")
    if not lines:
        return ""
    return "**Submitted summary**\n\n" + "\n".join(lines)


def skill_supports_ask_user(tool_configs: list[dict] | None) -> bool:
    """Return True if any skill tool is HITL-gated.

    Keeping the predicate in one place means load_skill (prompt guidance) and
    model_node (tool binding) can never drift.
    """
    return any(
        (tool_config or {}).get("hitl_rules")
        for tool_config in (tool_configs or [])
    )
