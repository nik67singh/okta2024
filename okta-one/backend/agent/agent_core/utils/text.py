"""
Shared text helpers used across graph nodes and services.
"""
import re
from datetime import datetime, timezone
from typing import Any, List, Optional, Union

from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, SystemMessage


# Max chars of the PRIOR user question included as input-guardrail context. The
# current question is never truncated (an injection in it must always be scanned).
_GUARDRAIL_CONTEXT_MAXCHARS = 1500



# Header + guard-rail preamble for the identity block that gets injected into
# every LLM system prompt. Kept as a module constant (single source of truth)
# so ``build_user_info`` can be called from any node — including nodes running
# on a HITL-resume Runtime where ``SetupNode`` never fired.
_USER_INFO_PREAMBLE = (
    "[USER IDENTITY CONTEXT - Source: Okta OIDC login]\n"
    "This is a lightweight snapshot from the user's login token. Use it to know WHO "
    "the user is (name, email) and for disambiguation. It is NOT the source of truth "
    "for employment details. For anything about the user's current employment — leave/PTO "
    "balance, job title, compensation, manager or reporting chain, job details, "
    "employment status, cost center, hire date, business unit, legal entity, work site, "
    "or company, and any request to change these — do NOT answer from this block. It may "
    "be stale. Instead, dispatch the People Ops skill, which pulls live data from Workday. "
    "If the user disputes a value here, verify against Workday via People Ops rather than "
    "treating this snapshot as final.\n"
)


def build_user_info(user_meta: Optional[dict]) -> str:
    """Render ``user_meta`` into the identity block that gets injected into
    the LLM's system prompt.

    Returns "" when ``user_meta`` is missing/empty or has no truthy values
    (in which case ``inject_user_info_into_system_messages`` short-circuits
    and nothing is added to the prompt). Pure function of the input — safe to
    call anywhere, on any Runtime, at any point in a run.
    """
    if not isinstance(user_meta, dict) or not user_meta:
        return ""
    parts = [f"  - {k}: {v}" for k, v in user_meta.items() if v]
    if not parts:
        return ""
    return _USER_INFO_PREAMBLE + "\n".join(parts)


def resolve_user_info(runtime: Any) -> str:
    """Return the identity block for this run, deriving on demand when needed.

    Preferred path: ``SetupNode`` ran at graph entry and cached the block on
    ``runtime.context["user_info"]``. Fallback path: no cache present (e.g.
    this is a HITL-resume Runtime — LangGraph creates a fresh Runtime for the
    resume, and ``SetupNode`` doesn't fire again), so we rebuild from
    ``user_meta`` which the API guarantees on every run body. Result is the
    same string either way — the LLM's system prompt is identical on a fresh
    turn and a resumed turn.
    """
    if runtime is None or getattr(runtime, "context", None) is None:
        return ""
    cached = runtime.context.get("user_info")
    if isinstance(cached, str) and cached:
        return cached
    return build_user_info(runtime.context.get("user_meta") or {})


def normalize_content(content: Union[str, list, None]) -> str:
    """Normalize LLM message content to a plain string.

    LLMs may return content as a plain str, a list of content blocks
    (e.g. [{'type': 'text', 'text': 'Hi'}]), or None.
    This function handles all cases consistently.
    """
    if content is None:
        return ""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = []
        for block in content:
            if isinstance(block, dict):
                if block.get("type") == "text":
                    parts.append(block.get("text", ""))
                elif "text" in block:
                    parts.append(block.get("text", ""))
            elif isinstance(block, str):
                parts.append(block)
            else:
                parts.append(str(block))
        return " ".join(parts).strip()
    return str(content)


_INTERNAL_TOOL_TAGS = (
    "function_calls",
    "tool_calls",
    "tool_call",
    "function_results",
    "tool_results",
    "tool_result",
    "invoke",
    "parameter",
)


def strip_internal_tool_markup(text: str) -> str:
    """Remove model-internal XML-like tool protocol from user-visible text.

    Some provider/prompt fallback combinations serialize tool calls and raw
    results into ordinary text instead of ``AIMessage.tool_calls``. These
    blocks are implementation details and can contain untrusted raw payloads;
    they must never be persisted as an assistant answer.
    """
    cleaned = text
    for tag in _INTERNAL_TOOL_TAGS:
        block = re.compile(
            rf"<\s*{tag}\b[^>]*>.*?</\s*{tag}\s*>",
            re.IGNORECASE | re.DOTALL,
        )
        cleaned = block.sub("", cleaned)

    # Fail closed for a truncated opening block: retain prose before it and
    # discard the incomplete protocol payload after it.
    opening = re.compile(
        rf"<\s*(?:{'|'.join(_INTERNAL_TOOL_TAGS)})\b",
        re.IGNORECASE,
    ).search(cleaned)
    if opening:
        cleaned = cleaned[:opening.start()]

    cleaned = re.sub(r"[ \t]+\n", "\n", cleaned)
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned)
    return cleaned.strip()


# CommonMark fences: an opener of 3+ backticks/tildes (up to 3 spaces of indent);
# a closer must use the same character, be at least as long, and carry no info string.
_FENCE_OPEN_RE = re.compile(r"^ {0,3}(`{3,}|~{3,})(.*)$")
_FENCE_CLOSE_RE = re.compile(r"^ {0,3}(`{3,}|~{3,})[ \t]*$")
_INLINE_CODE_RE = re.compile(r"(`[^`\n]+`)")

# '#', '##', '###' at line start (up to 3 spaces of indent), followed by whitespace.
_LARGE_HEADER_RE = re.compile(r"^ {0,3}#{1,3}(?=[ \t])", re.MULTILINE)
_HEADER_REPLACEMENT = "####"

# Returned when an answer consisted only of emoji/emoticons. Deliberately neutral:
# the original could have meant success or failure, so it claims neither.
EMPTY_ANSWER_FALLBACK = "I wasn't able to put together a text response for that. Please try again."

# Pictographs, dingbats, symbols/flags, plus joiners and variation selectors.
_EMOJI = (
    "["
    "\U0001F000-\U0001FAFF"  # emoticons, pictographs, transport, supplemental
    "☀-➿"          # misc symbols + dingbats (includes check/cross marks)
    "⭐⭕⌚⌛⏩-⏳"
    "‍️⃣"     # ZWJ, variation selector-16, keycap
    "]+"
)

# ':)' ';-)' '=D' ':(' ':P' only when standalone (whitespace/start before,
# no word char after) so URLs, 'Note:(a)' and code-like text are untouched.
_EMOTICON = r"(?<!\S)[:;=]-?[)(DPp](?!\w)"


def _removal_re(token: str) -> re.Pattern:
    """Match a run of ``token`` (space-separated tokens count as one run) together
    with the horizontal whitespace around it and an optional line break, so the
    gap the removal leaves can be repaired locally."""
    return re.compile(
        rf"(?P<pre>[ \t]*)(?:{token})(?:[ \t]*(?:{token}))*(?P<post>[ \t]*)(?P<nl>\r?\n)?"
    )


_EMOJI_REMOVAL_RE = _removal_re(_EMOJI)
_EMOTICON_REMOVAL_RE = _removal_re(_EMOTICON)


def _remove_tokens(pattern: re.Pattern, text: str, bol: bool, eol: bool) -> str:
    """Delete every ``pattern`` match, repairing only the gap each one leaves.

    Whitespace that is not adjacent to a removed token (hard line breaks,
    indented code, blank lines) is never touched. ``bol``/``eol`` say whether the
    chunk starts/ends at a line boundary of the full text.
    """
    def repl(m: re.Match) -> str:
        pre, post, nl = m.group("pre"), m.group("post"), m.group("nl")
        line_start = m.start() > 0 and text[m.start() - 1] == "\n" or (m.start() == 0 and bol)
        line_end = nl is not None or (m.end() == len(text) and eol)
        if line_start and line_end:
            return ""                      # the line held only the token: drop it
        if line_start:
            return pre                     # keep indentation, drop the gap after
        if line_end:
            return nl or ""                # drop the gap before, keep the line break
        return " " if (pre or post) else ""  # mid-line: leave one space, or none if glued

    return pattern.sub(repl, text)


def _split_fences(text: str) -> list[tuple[bool, str]]:
    """Split ``text`` into ``(is_code, chunk)`` segments on fenced code blocks.

    Line-oriented: tracks the opener's marker and length, so a four-backtick
    fence can contain a triple-backtick snippet. An opener that is never closed
    makes the rest of the text code, as in CommonMark.
    """
    segments: list[tuple[bool, str]] = []
    buf: list[str] = []
    in_code = False
    marker = ""

    def flush(is_code: bool) -> None:
        if buf:
            segments.append((is_code, "".join(buf)))
            buf.clear()

    for line in text.splitlines(keepends=True):
        stripped = line.rstrip("\r\n")
        if not in_code:
            m = _FENCE_OPEN_RE.match(stripped)
            # A backtick fence's info string may not contain a backtick
            # (otherwise it is inline code such as ```x``` on one line).
            if m and not (m.group(1)[0] == "`" and "`" in m.group(2)):
                flush(False)
                in_code, marker = True, m.group(1)
            buf.append(line)
        else:
            buf.append(line)
            m = _FENCE_CLOSE_RE.match(stripped)
            if m and m.group(1)[0] == marker[0] and len(m.group(1)) >= len(marker):
                flush(True)
                in_code = False
    flush(in_code)
    return segments


def _map_outside_code(text: str, fn, *, inline: bool) -> str:
    """Apply ``fn(chunk, bol, eol)`` to ``text`` except inside fenced (and
    optionally inline) code. ``bol``/``eol`` flag chunks that start/end at a
    line boundary."""
    out: list[str] = []
    for is_code, chunk in _split_fences(text):
        if is_code:
            out.append(chunk)
        elif inline:
            sub = _INLINE_CODE_RE.split(chunk)
            last = len(sub) - 1
            for j in range(0, len(sub), 2):    # even indexes = non-inline-code
                sub[j] = fn(sub[j], j == 0, j == last)
            out.append("".join(sub))
        else:
            out.append(fn(chunk, True, True))
    return "".join(out)


def normalize_markdown(text: str) -> str:
    """Deterministic markdown cleanup for user-visible answers.

    Replaces what the tone-wrapper prompt used to enforce: demotes H1-H3
    headings to H4, and removes emoji and ASCII emoticons. Code blocks and
    inline code are left untouched. Pure and idempotent; never raises.

    Whitespace is repaired only around a removed emoji/emoticon; text without
    them (hard line breaks, indented code, blank lines) passes through unchanged.

    A non-empty input never normalizes to an empty string: an answer made only
    of emoji/emoticons gets ``EMPTY_ANSWER_FALLBACK`` so the user still gets a reply.
    """
    if not text:
        return text

    def _strip_emoji(s: str, bol: bool, eol: bool) -> str:
        s = _remove_tokens(_EMOJI_REMOVAL_RE, s, bol, eol)
        return _remove_tokens(_EMOTICON_REMOVAL_RE, s, bol, eol)

    cleaned = _map_outside_code(
        text, lambda s, bol, eol: _LARGE_HEADER_RE.sub(_HEADER_REPLACEMENT, s), inline=False
    )
    cleaned = _map_outside_code(cleaned, _strip_emoji, inline=True)

    if not cleaned.strip() and text.strip():
        return EMPTY_ANSWER_FALLBACK
    return cleaned


def build_guardrail_context(messages: List[BaseMessage], question: str) -> str:
    """Concatenate the recent user questions so the input guardrail's prompt-attack
    filter judges short imperatives ("create it") alongside the prior question that
    set them up, rather than in isolation.

    Format:
      - first turn (no prior user question): ``"question 1: <current>"``
      - later turns: ``"question 1: <prev>\\nquestion 2: <current>"``

    Only user (Human) turns are included; the current question is passed through
    untruncated so an attack within it is always scanned. Pure function of the
    inputs — safe to call from any node.
    """
    prior = None
    for msg in reversed(messages[:-1]):  # skip the current turn (messages[-1])
        if isinstance(msg, HumanMessage):
            content = normalize_content(msg.content).strip()
            if content:
                prior = content
                break
    if not prior:
        return f"question 1: {question}"
    if len(prior) > _GUARDRAIL_CONTEXT_MAXCHARS:
        prior = prior[:_GUARDRAIL_CONTEXT_MAXCHARS]
    return f"question 1: {prior}\nquestion 2: {question}"

# response_metadata key postprocess sets on an answer to the exact disclaimer
# block it appended (BTGAI-4126).
DISCLAIMER_BLOCK_KEY = "disclaimer_block"


def without_disclaimer_block(message: BaseMessage) -> str:
    """An answer's text minus the disclaimer block postprocess appended to it.

    Replayed history must not carry the disclaimers: the model would read them
    as part of its own past answers and start writing them itself, often
    shortened, and they would then appear twice. The user still sees them —
    only the copy sent back to an LLM is cleaned.
    """
    text = normalize_content(message.content)
    if not isinstance(message, AIMessage):
        return text
    block = (message.response_metadata or {}).get(DISCLAIMER_BLOCK_KEY)
    if isinstance(block, str) and block and text.endswith(block):
        return text[: -len(block)].rstrip()
    return text


def conversation_history(
    messages: Optional[List[BaseMessage]],
    *,
    exclude_text: str = "",
) -> List[BaseMessage]:
    """Return the prior Human/AI turns as plain-text copies, nothing else.

    Every node that replays the outer thread to an LLM (reasoner,
    retrieval_executor, model_node) wants the same thing: the conversation,
    without the machinery that rode along with it. Callers pass the slice they
    want (usually ``state["messages"][:-1]`` — the current question is added
    separately as its own HumanMessage).

    What gets dropped, and why:
      - ``response_metadata`` — postprocess stamps every answer it writes to
        ``state["messages"]`` with ``sources`` / ``source_docs`` /
        ``status_trail``, i.e. the retrieval payload for THAT turn. Replaying
        it alongside a new question reads as if those results were fetched for
        the question being answered now (BTGAI-2306).
      - ``tool_calls`` — a replayed tool_use block with no matching
        tool_result violates the ReAct invariant and Bedrock rejects it.
      - list-shaped content — flattened to text via ``normalize_content``.
      - the response disclaimer block — see ``without_disclaimer_block``.
      - empty turns — Bedrock rejects empty content blocks.

    ``exclude_text`` skips any turn whose text equals it. Callers pass the
    current question so history can never double up on the HumanMessage the
    node adds itself (the ``[:-1]`` slice misses this when the thread ends on
    an AIMessage, e.g. HITL resume).
    """
    history: List[BaseMessage] = []
    for m in messages or []:
        if not isinstance(m, (HumanMessage, AIMessage)):
            continue
        text = without_disclaimer_block(m)
        if not text or text == exclude_text:
            continue
        history.append(
            HumanMessage(content=text) if isinstance(m, HumanMessage)
            else AIMessage(content=text)
        )
    return history



def is_reasoner_answer(message: BaseMessage) -> bool:
    """True for the user's reply to a Reasoner-level ``ask_user`` pause.

    Stamped by ``HumanInputNode``. Such a reply is the last message in ``messages``
    but is NOT the current question: ``question`` / ``resolved_request`` still hold
    the original request, because the Reasoner pause has no resolver step.
    """
    return (
        isinstance(message, HumanMessage)
        and (message.additional_kwargs or {}).get("asked_by") == "reasoner"
    )


def outer_turns(
    messages: Optional[List[BaseMessage]],
    *,
    exclude_text: str = "",
) -> tuple[List[BaseMessage], bool]:
    """Outer-thread turns to replay ahead of a skill's own prompt.

    Returns ``(turns, includes_question)``.

    Normally the last message IS the current question, so it is dropped and the
    caller adds its own copy: ``(history, False)``. After a Reasoner ``ask_user``
    pause the last message is the user's answer, which must be kept. The request,
    the question and the answer then stay in their natural order, so the request is
    already in ``turns`` and the caller must not add it again: ``(history, True)``.
    """
    turns = list(messages or [])
    if turns and is_reasoner_answer(turns[-1]):
        return conversation_history(turns), True
    return conversation_history(turns[:-1], exclude_text=exclude_text), False


def inject_user_info_into_system_messages(
    messages: List[BaseMessage],
    user_info: str,
) -> List[BaseMessage]:
    """Append user_info to the first SystemMessage in `messages`.

    The user_info block is self-labeling (e.g. "[USER IDENTITY CONTEXT …]"),
    so it is appended after a blank line with no extra prefix. No-op when
    user_info is empty. If no SystemMessage is present, prepends one so callers
    don't need a fallback path. Returns a new list — never mutates input.
    """
    if not user_info:
        return list(messages)
    out = list(messages)
    for i, m in enumerate(out):
        if isinstance(m, SystemMessage):
            out[i] = SystemMessage(content=f"{m.content}\n\n{user_info}")
            return out
    return [SystemMessage(content=user_info)] + out


def inject_utc_date_into_system_messages(
    messages: List[BaseMessage],
) -> List[BaseMessage]:
    """Append the current UTC date as the last line of the first SystemMessage.

    Gives time-sensitive LLM calls (reasoner, skill model node) an anchor for
    "today"/"recent"/deadline reasoning. Computed at call time so cached LLM
    instances still get a fresh date. Returns a new list — never mutates input;
    prepends a SystemMessage if none is present.
    """
    date_line = (
        f"Current UTC Date: {datetime.now(timezone.utc).strftime('%Y-%m-%d (%A)')}"
    )
    out = list(messages)
    for i, m in enumerate(out):
        if isinstance(m, SystemMessage):
            out[i] = SystemMessage(content=f"{m.content}\n\n{date_line}")
            return out
    return [SystemMessage(content=date_line)] + out


def sanitize_skill_name(name: str) -> str:
    """Sanitize a skill name for use as a tool-calling function name.

    Converts to lowercase, replaces non-alphanumeric chars with underscores,
    strips leading/trailing underscores.
    """
    safe = "".join(c if c.isalnum() or c == "_" else "_" for c in name.lower())
    return safe.strip("_") or "skill"
