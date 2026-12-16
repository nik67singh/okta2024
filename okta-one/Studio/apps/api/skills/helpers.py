"""Private helpers backing skills/routes.py: Bedrock prompts, utterance/topic/embedding
persistence, and the SSE streaming machinery shared by the /stream route variants.
"""

import asyncio
import json
import os
import re
import uuid
from typing import Dict, List, Optional

from sqlalchemy import bindparam, delete, select, text, update
from sqlalchemy.ext.asyncio import AsyncSession

from config import BEDROCK_SKILLS_MODEL_ID, BEDROCK_THINKING_MODEL_ID, get_bedrock_client
from database import DocumentCollections, Skill, SkillCategory, SkillUtterance
from observability import get_logger
from schemas import UtteranceResponse

logger = get_logger(__name__)

SKILLS_SYSTEM_PROMPT = """You are a Solutions Architect for an AI agent platform.
Your job is to read a requirements document and decompose it into skills and tools.

## Core Concepts

### What is a Skill?
A skill is a self-contained unit of capability that the AI assistant can be routed to
based on what the user is asking. Think of it like a specialist — each skill handles
one domain well.

### What is a Tool?
A tool is an external system or API that a skill calls to read data or take actions.
Tools are MCP (Model Context Protocol) servers that expose operations to the agent.

## Tool Referencing Rules
1. You will be given a list of EXISTING TOOLS already registered in the platform.
   ALWAYS check if an existing tool covers the needed capability before creating a new one.
   If it does, reference the existing tool by its exact name in tools_needed.
2. If the requirements describe a capability that needs an external integration
   (e.g. "manage devices", "reset passwords") and NO existing tool covers it,
   create a new tool entry. Name it after the capability, not a specific vendor
   (e.g. "device-management" not "jamf-api") unless the requirements explicitly
   name the vendor.
3. For any skill that needs to search documents, knowledge bases, wikis, or FAQs,
   check if a RAG/search tool already exists before creating a new one.

## Grouping Rules — CRITICAL
Aim for 4-7 skills total. This is the sweet spot for routing accuracy.

Group intents into skills by the INTEGRATION or WORKFLOW they share, not by
individual sub-tasks. Think of each skill as owning a tool or a domain of action.

MERGE intents into ONE skill when they:
- Use the same primary tool/API (e.g. password reset + account unlock both use
  Okta API → one skill)
- Share the same diagnosis flow (e.g. "can't access app" and "VPN not working"
  are the same troubleshooting funnel → one skill)
- Are read-only KB lookups in the same domain (e.g. MacOS setup + device
  enrollment + BYOD are all device topics → one skill)

Create SEPARATE skills when:
- The primary tool/integration is different (e.g. Okta API vs Jamf API)
- The workflow is fundamentally different (e.g. troubleshooting an issue vs
  submitting a request on someone's behalf)
- The escalation path and guardrails differ significantly

Things that are NOT skills:
- Fallback actions like "create a support ticket when resolution fails" — this
  is cross-cutting behavior. Mention it in cross_cutting_concerns, not as a skill.
- Escalation-only behaviors like "escalate security incidents" or "escalate
  hardware failures" — these are guardrails. Put them in cross_cutting_concerns.
- Pure routing decisions — if the only action is "hand off to another team",
  that's a guardrail, not a skill.

## Output Format
You MUST respond with a single JSON object and nothing else — no markdown, no explanation,
no code fences. The JSON must conform to this exact schema:

{
  "skills": [
    {
      "skill_name": "lowercase-hyphenated-name",
      "skill_description": "1-2 sentence description for routing",
      "category_name": "domain category like HR, IT, Finance",
      "sample_utterances": ["5-10 realistic user messages"],
      "guardrails": ["topics to block"],
      "escalation_triggers": ["scenarios requiring human handoff"],
      "tools_needed": ["tool-name-1"]
    }
  ],
  "tools": [
    {
      "tool_name": "lowercase-hyphenated-name",
      "description": "what this tool provides",
      "operations": ["list of specific actions"],
      "requires_confirmation": false
    }
  ],
  "cross_cutting_concerns": ["concerns that apply across all skills"],
  "implementation_notes": ["ambiguities, dependencies, phased delivery notes"]
}

Rules:
- skill_name: lowercase, hyphenated, e.g. "leave-policy"
- sample_utterances: 5-10 diverse, realistic messages per skill
- tools_needed: reference tool_name values from the tools array. MUST use the exact name
  of an existing tool when one applies.
- The tools array should ONLY contain tools that are NOT already in the existing tools list.
  Do NOT re-list existing tools — just reference them by name in tools_needed.
- Output ONLY the JSON object — no text before or after it.
"""


# ==============================================
# SKILLS — Utterance generation via Bedrock
# ==============================================


def _reply_text(result: dict) -> str:
    """The text of a Claude reply from Bedrock's invoke_model, skipping thinking blocks.

    The model may answer with a ``thinking`` block before the ``text`` block, and whether it does
    depends on the input (a request carrying many existing utterances did every time; one with none
    never did). Reading ``content[0]["text"]`` then raised ``KeyError: 'text'`` for some skills and
    not others (BTGAI-4150). A block with no ``type`` counts as text, as older replies and the test
    fakes shape it. Raises ``ValueError`` when the reply has no text at all, so a caller's own
    error handling sees a real message and not a bare KeyError.
    """
    blocks = result.get("content") if isinstance(result, dict) else None
    texts = [
        block["text"]
        for block in blocks or []
        if isinstance(block, dict)
        and block.get("type", "text") == "text"
        and isinstance(block.get("text"), str)
    ]
    if not texts:
        kinds = [block.get("type") for block in blocks or [] if isinstance(block, dict)]
        raise ValueError(f"The model reply had no text block (blocks: {kinds or 'none'})")
    return "".join(texts)


UTTERANCE_SYSTEM_PROMPT = """You are an expert in conversational AI and natural language understanding.
Your job is to generate realistic sample utterances (example user messages) for an AI assistant skill.

Generate diverse utterances that:
- Vary in phrasing, length, and formality
- Cover different ways a user might ask about the same topic
- Include both direct questions and indirect requests
- Sound like real users, not test data
- Are specific enough to clearly map to this skill (not generic)

Output ONLY a JSON array of strings — no explanation, no numbering, no markdown.
Example format: ["utterance 1", "utterance 2", "utterance 3"]
"""


async def _get_collection_name(db: AsyncSession, collection_id) -> Optional[str]:
    """Return the collection_name for a collection_id, or None."""
    if not collection_id:
        return None
    # nosemgrep: python.fastapi.db.generic-sql-fastapi
    result = await db.execute(
        select(DocumentCollections.collection_name).where(
            DocumentCollections.collection_id == collection_id
        )
    )
    return result.scalar_one_or_none()


async def _get_primary_category(db: AsyncSession, skill_id) -> Optional[Dict]:
    """Return the category for a skill via Skill.category_id FK, or None."""
    # nosemgrep: python.fastapi.db.generic-sql-fastapi
    result = await db.execute(
        select(SkillCategory)
        .join(Skill, Skill.category_id == SkillCategory.category_id)
        .where(Skill.skill_id == skill_id)
        .where(SkillCategory.deleted_at.is_(None))
        .limit(1)
    )
    cat = result.scalar_one_or_none()
    if not cat:
        return None
    return {
        "category_id": str(cat.category_id),
        "category_name": cat.category_name,
        "category_display_name": cat.display_name,
    }


async def _set_primary_category(db: AsyncSession, skill_id, category_id: Optional[str]) -> None:
    """Set the category_id FK on the skill directly. None clears it."""
    validated_category_id: Optional[uuid.UUID] = uuid.UUID(category_id) if category_id else None
    # nosemgrep: python.fastapi.db.generic-sql-fastapi
    await db.execute(
        update(Skill)  # nosemgrep: python.fastapi.db.generic-sql-fastapi
        .where(Skill.skill_id == skill_id)  # nosemgrep: python.fastapi.db.generic-sql-fastapi
        .values(
            category_id=validated_category_id
        )  # nosemgrep: python.fastapi.db.generic-sql-fastapi
    )


async def _generate_utterances_via_bedrock(
    skill_name: str,
    skill_description: str,
    existing_utterances: List[str],
    count: int = 12,
    document_context: Optional[str] = None,
) -> List[str]:
    """Call Bedrock to generate utterances. Returns list of strings."""
    existing_str = ""
    if existing_utterances:
        existing_str = f"\n\nAlready have these utterances (do NOT duplicate them):\n" + "\n".join(
            f"- {u}" for u in existing_utterances
        )

    doc_str = ""
    if document_context:
        doc_str = f"\n\nReference document content (use this as context for generating relevant utterances):\n{document_context[:8000]}"

    user_message = (
        f"Skill name: {skill_name}\n"
        f"Skill description: {skill_description}\n"
        f"{existing_str}"
        f"{doc_str}\n\n"
        f"Generate {count} realistic sample utterances for this skill."
    )
    bedrock = get_bedrock_client()
    body = json.dumps(
        {
            "anthropic_version": "bedrock-2023-05-31",
            "max_tokens": 2048,
            "system": UTTERANCE_SYSTEM_PROMPT,
            "messages": [{"role": "user", "content": user_message}],
        }
    )
    response = bedrock.invoke_model(modelId=BEDROCK_SKILLS_MODEL_ID, body=body)
    result = json.loads(response["body"].read())
    raw = _reply_text(result).strip()

    # Parse the JSON array from the response
    import ast

    try:
        utterances = json.loads(raw)
        if isinstance(utterances, list):
            return [str(u) for u in utterances if u]
    except Exception:
        pass
    # Fallback: extract quoted strings if JSON parse fails
    return re.findall(r'"([^"]+)"', raw)


async def _locking_rows_for_utterance_mutations(
    db: AsyncSession,
    skill_id: uuid.UUID,
    utterance_ids: Optional[List[uuid.UUID]] = None,
) -> tuple[Optional[Skill], List[SkillUtterance]]:
    """Lock the active parent, then authored rows in ID order, until caller commit/rollback.

    None locks all authored rows; an empty list locks only the parent. The parent
    serializes mutations even when there are no utterances yet. NOWAIT also avoids
    waiting on transactions that do not participate in this protocol.
    """
    result = await db.execute(
        select(Skill)
        .where(Skill.skill_id == bindparam("skill_id"))
        .where(Skill.deleted_at.is_(None))
        .with_for_update(nowait=True)
        .execution_options(populate_existing=True),
        {"skill_id": skill_id},
    )
    skill = result.scalar_one_or_none()
    if skill is None or utterance_ids == []:
        return skill, []

    query = (
        select(SkillUtterance)
        .where(SkillUtterance.skill_id == bindparam("skill_id"))
        .where(SkillUtterance.utterance_type == "utterance")
        .order_by(SkillUtterance.utterance_id)
        .with_for_update(nowait=True)
        .execution_options(populate_existing=True)
    )
    params: dict[str, uuid.UUID | List[uuid.UUID]] = {"skill_id": skill_id}
    if utterance_ids is not None:
        query = query.where(
            SkillUtterance.utterance_id.in_(bindparam("utterance_id", expanding=True))
        )
        params["utterance_id"] = utterance_ids
    result = await db.execute(query, params)
    return skill, list(result.scalars().all())


async def _fetch_utterances(db: AsyncSession, skill_id) -> List[UtteranceResponse]:
    # nosemgrep: python.fastapi.db.generic-sql-fastapi
    result = await db.execute(
        select(SkillUtterance)
        .where(SkillUtterance.skill_id == skill_id)
        .where(SkillUtterance.utterance_type == "utterance")
        .order_by(SkillUtterance.created_at)
    )
    rows = result.scalars().all()
    return [
        UtteranceResponse(
            utterance_id=str(r.utterance_id),
            utterance_text=r.utterance_text,
            last_updated_by=r.last_updated_by,
            created_by=r.created_by,
            created_at=r.created_at,
            updated_at=r.updated_at,
        )
        for r in rows
    ]


# Ceiling on 'utterance'-type rows per skill (topics are unlimited — a handful of
# extracted subject areas, not user-authored volume). 985 is the largest live skill
# today (People Team Knowledge); 2000 leaves headroom without being unbounded. Enforced
# in _save_utterances so every writer (create_skill, update_skill) gets it for free.
MAX_UTTERANCES_PER_SKILL = 2000


class UtteranceLimitExceeded(Exception):
    """Raised by _save_utterances when a write would push a skill's utterance
    count past MAX_UTTERANCES_PER_SKILL. Callers translate this to a 422 —
    kept as a distinct type (rather than ValueError) so it isn't swallowed by
    the broad `except Exception -> 500` at the end of the route handlers.
    """

    def __init__(self, current_count: int, requested: int, limit: int):
        self.current_count = current_count
        self.requested = requested
        self.limit = limit
        super().__init__(
            f"Skill has {current_count} utterances; adding {requested} more would "
            f"exceed the limit of {limit}."
        )


async def _save_utterances(
    db: AsyncSession,
    skill_id,
    texts: List[str],
    current_user: str = "system",
    utterance_type: str = "utterance",
) -> int:
    """Insert rows into skill_utterance with their embeddings; returns how many were inserted.

    Computes a per-row embedding (same model/dim as the backend router) and
    writes it via raw SQL — the ORM model has no pgvector column. This is what
    makes Studio-authored skills routable: previously Studio left
    skill_utterance.embedding NULL, so utterance/topic routing never matched
    them. Dedups (case-insensitive) against rows already present for the skill.

    Always ADDS — never deletes or re-embeds rows already present. Callers that
    want to replace a skill's utterance set must delete first themselves; the
    bulk skill-update path deliberately stopped doing that (see update_skill)
    because re-embedding every existing row on every save of a skill with
    hundreds of utterances is what made "add 3 utterances" slow.

    utterance_type: 'utterance' for authored/synthetic phrasings, 'topic' for
    extracted subject areas (topic-to-topic routing). The MAX_UTTERANCES_PER_SKILL
    cap only applies to utterance_type='utterance' — topic rows are few and
    system-generated, not a growth vector.
    """
    # nosemgrep: python.fastapi.db.generic-sql-fastapi
    existing_result = await db.execute(
        select(SkillUtterance.utterance_text)
        .where(SkillUtterance.skill_id == skill_id)
        .where(SkillUtterance.utterance_type == utterance_type)
    )
    existing_texts = {row[0].strip().lower() for row in existing_result}
    current_count = len(existing_texts)

    new_texts: List[str] = []
    for t in texts:
        t = t.strip()
        if t and t.lower() not in existing_texts:
            new_texts.append(t)
            existing_texts.add(t.lower())

    if not new_texts:
        return 0

    if utterance_type == "utterance" and current_count + len(new_texts) > MAX_UTTERANCES_PER_SKILL:
        raise UtteranceLimitExceeded(current_count, len(new_texts), MAX_UTTERANCES_PER_SKILL)

    # Embed all new rows in one batch. model.embed(list) -> generator of 1-D
    # arrays; list() materialises all vectors before any SQL writes.
    model = _get_embedding_model()
    vectors = list(model.embed(new_texts))

    # Single multi-row INSERT instead of one round-trip per row. asyncpg cannot
    # parse `:param::cast` — the `::` cast confuses its named-parameter
    # tokeniser — so each row still uses CAST(:param AS vector), just as
    # distinctly-numbered params (:emb0, :emb1, ...) inside one statement.
    # 5 distinct params/row (usr is reused for both created_by and
    # last_updated_by) x MAX_UTTERANCES_PER_SKILL (2000) = 10,000, well under
    # asyncpg's ~32,767 bind-parameter ceiling, so one statement is always enough.
    value_clauses = []
    params: dict = {}
    for i, (t, vec) in enumerate(zip(new_texts, vectors)):
        vector_str = "[" + ",".join(str(v) for v in vec.tolist()) + "]"
        value_clauses.append(
            f"(:sid{i}, :txt{i}, CAST(:emb{i} AS vector), :utype{i}, :usr{i}, :usr{i})"
        )
        params.update(
            {
                f"sid{i}": str(skill_id),
                f"txt{i}": t,
                f"emb{i}": vector_str,
                f"utype{i}": utterance_type,
                f"usr{i}": current_user,
            }
        )

    # nosemgrep: python.fastapi.db.generic-sql-fastapi
    await db.execute(
        text(
            "INSERT INTO skill_utterance "
            "(skill_id, utterance_text, embedding, utterance_type, created_by, last_updated_by) "
            "VALUES " + ", ".join(value_clauses)
        ),
        params,
    )
    return len(new_texts)


async def _generate_topics_via_bedrock(
    skill_name: str,
    skill_description: str,
) -> List[str]:
    """Extract high-level topics from a skill description via Bedrock (Claude).

    The skill side of topic-to-topic routing: reduce the description to a short
    list of canonical topics that incoming query topics can match against.
    Returns [] on failure — topics are additive to utterance routing.
    """
    user_message = (
        f"Skill name: {skill_name}\n"
        f"Skill description: {skill_description}\n\n"
        "Extract up to 20 high-level topics (concise noun phrases, 1-4 words each) "
        'naming the subject areas this skill handles — e.g. "VPN connectivity", '
        '"expense limits", "password reset". Cover each distinct capability. '
        "Use standard domain terminology, not long sentences."
    )
    try:
        bedrock = get_bedrock_client()
        body = json.dumps(
            {
                "anthropic_version": "bedrock-2023-05-31",
                "max_tokens": 1024,
                "system": (
                    "You reduce a skill description to a short list of high-level topics "
                    "(concise noun phrases) for intent routing. Output ONLY a JSON array "
                    "of strings — no explanation, no numbering, no markdown. "
                    'Example: ["VPN connectivity", "remote access", "password reset"]'
                ),
                "messages": [{"role": "user", "content": user_message}],
            }
        )
        response = bedrock.invoke_model(modelId=BEDROCK_SKILLS_MODEL_ID, body=body)
        result = json.loads(response["body"].read())
        raw = _reply_text(result).strip()
        # Parse by locating the FIRST complete JSON array, not by matching markdown
        # fence syntax and not with a greedy [.*] regex. The system prompt says "no
        # markdown", but the model wraps the array in a fence anyway — fence-matching
        # alone misses a leading "Here are the topics:", trailing prose after the
        # closing fence, and ```JSON / ```python labels. A greedy [.*] has its own
        # failure: text after the array containing another "[...]" shape (a markdown
        # link, a bracketed aside) makes the match span both and fail to parse as JSON.
        # json.JSONDecoder.raw_decode, tried from each "[" in turn, finds the first
        # array that is actually valid JSON regardless of what surrounds it.
        decoder = json.JSONDecoder()
        for start in (i for i, ch in enumerate(raw) if ch == "["):
            try:
                topics, _end = decoder.raw_decode(raw, start)
            except json.JSONDecodeError:
                continue
            if isinstance(topics, list):
                parsed = [str(t).strip() for t in topics if str(t).strip()]
                if parsed:
                    return parsed
                break  # a valid-but-empty array is the model's real answer, not a parse miss
        # No parseable, non-empty array found. Returning [] here (rather than falling
        # back to "every quoted substring in the response") matters because the caller,
        # _replace_topics, treats a non-empty return as a successful regeneration and
        # deletes the skill's existing topic rows first — a fallback that can mistake
        # prose for topics (e.g. a response like '[]\nNo topics found; see
        # "documentation"' would hand back ["documentation"]) would silently replace
        # real topics with garbage instead of leaving them alone.
        return []
    except Exception as e:
        logger.warning("skill_topic_extraction_failed", skill_name=skill_name, error=str(e))
        return []


async def _replace_topics(
    db: AsyncSession,
    skill_id,
    skill_name: str,
    skill_description: str,
    current_user: str = "system",
) -> None:
    """Regenerate a skill's topic rows: extract fresh topics from the (possibly
    updated) description, then swap them in for the existing 'topic' rows.

    Generate BEFORE deleting. The delete used to run first, unconditionally, while
    the re-save was guarded by `if topics:` — so any generation failure (a retired
    Bedrock model, a throttle, a parse miss) wiped the skill's topics and put nothing
    back, silently disabling topic-to-topic routing for it. Extraction already
    returns [] rather than raising, so "no topics" is indistinguishable from
    "generation broke"; keeping the old rows is the safe reading of an empty result.
    """
    topics = await _generate_topics_via_bedrock(skill_name, skill_description)
    if not topics:
        logger.warning(
            "skill_topic_regeneration_skipped_keeping_existing",
            skill_name=skill_name,
        )
        return

    # nosemgrep: python.fastapi.db.generic-sql-fastapi
    await db.execute(
        delete(SkillUtterance)
        .where(SkillUtterance.skill_id == skill_id)
        .where(SkillUtterance.utterance_type == "topic")
    )
    await _save_utterances(db, skill_id, topics, current_user, utterance_type="topic")


# ---- Embedding model (lazy-loaded) ----
_embedding_model = None


def _get_embedding_model():
    global _embedding_model
    if _embedding_model is None:
        from fastembed import TextEmbedding

        # Kept in lockstep with the backend EmbeddingService (same EMBEDDING_MODEL_NAME
        # env and same fastembed ONNX runtime — vectors are byte-identical).
        model_name = os.getenv("EMBEDDING_MODEL_NAME", "sentence-transformers/all-MiniLM-L6-v2")
        _embedding_model = TextEmbedding(model_name)
        logger.info("skill_embedding_model_loaded", model_name=model_name)
    return _embedding_model


async def _generate_and_store_embedding(
    db: AsyncSession,
    skill_id,
    skill_name: str,
    description: str,
    utterances: Optional[List[str]] = None,
    *,
    raise_on_error: bool = False,
) -> None:
    """Generate a 384-dim embedding from skill name + description + utterances and store in the skill table."""
    try:
        model = _get_embedding_model()
        parts = [f"{skill_name}: {description}"]
        if utterances:
            parts.append(" | ".join(utterances))
        combined_text = " ".join(parts)
        vector = next(model.embed([combined_text])).tolist()
        # pgvector expects a string like '[0.1,0.2,...]'
        vector_str = "[" + ",".join(str(v) for v in vector) + "]"
        # nosemgrep: python.fastapi.db.generic-sql-fastapi
        await db.execute(
            text("UPDATE skill SET embedding = CAST(:emb AS vector) WHERE skill_id = :sid"),
            {"emb": vector_str, "sid": str(skill_id)},
        )
        logger.info("skill_embedding_stored", skill_id=skill_id)
    except Exception as e:
        logger.warning("skill_embedding_generation_failed", skill_id=skill_id, error=str(e))
        if raise_on_error:
            raise


# ── Shared streaming helper ───────────────────────────────────────────────────


async def _bedrock_thinking_stream(
    prompt: str,
    result_parser,
    system: str = "",
    max_tokens: int = 8000,
    thinking_budget: int = 5000,
):
    """Async generator that calls Bedrock with extended thinking and yields SSE frames.

    boto3's EventStream iterator is synchronous, so we drain it in a background
    thread and forward each raw event onto an asyncio.Queue, allowing the async
    generator to yield each chunk to FastAPI immediately as it arrives instead of
    buffering the whole response.
    """
    body_obj = {
        "anthropic_version": "bedrock-2023-05-31",
        "max_tokens": max_tokens,
        "thinking": {"type": "enabled", "budget_tokens": thinking_budget},
        "messages": [{"role": "user", "content": prompt}],
    }
    if system:
        body_obj["system"] = system
    body_bytes = json.dumps(body_obj)

    loop = asyncio.get_event_loop()
    q: asyncio.Queue = asyncio.Queue()
    _SENTINEL = object()

    def _drain() -> None:
        """Run in a thread: iterate the boto3 EventStream and push events onto the queue."""
        try:
            bedrock = get_bedrock_client()
            response = bedrock.invoke_model_with_response_stream(
                modelId=BEDROCK_THINKING_MODEL_ID,
                body=body_bytes,
            )
            for event in response["body"]:
                loop.call_soon_threadsafe(q.put_nowait, event)
        except Exception as exc:
            loop.call_soon_threadsafe(q.put_nowait, exc)
        finally:
            loop.call_soon_threadsafe(q.put_nowait, _SENTINEL)

    # Start the drain thread without awaiting it — it pushes to the queue
    # while this coroutine consumes from it concurrently.
    loop.run_in_executor(None, _drain)

    raw_text = ""
    while True:
        item = await q.get()
        if item is _SENTINEL:
            break
        if isinstance(item, Exception):
            yield f"data: {json.dumps({'type': 'error', 'message': str(item)})}\n\n"
            return
        chunk = item.get("chunk")
        if not chunk:
            continue
        try:
            delta = json.loads(chunk["bytes"])
        except Exception:
            continue
        dtype = delta.get("type")
        if dtype == "content_block_delta":
            d = delta.get("delta", {})
            if d.get("type") == "thinking_delta":
                yield f"data: {json.dumps({'type': 'thinking', 'text': d['thinking']})}\n\n"
            elif d.get("type") == "text_delta":
                raw_text += d["text"]
                yield f"data: {json.dumps({'type': 'text', 'text': d['text']})}\n\n"
        elif dtype == "message_stop":
            try:
                result = result_parser(raw_text)
                yield f"data: {json.dumps({'type': 'done', 'result': result})}\n\n"
            except Exception as exc:
                yield f"data: {json.dumps({'type': 'error', 'message': str(exc)})}\n\n"


_SSE_HEADERS = {
    "Content-Type": "text/event-stream",
    "Cache-Control": "no-cache",
    "X-Accel-Buffering": "no",
}


def _coerce_injected_params(value: object) -> dict:
    """Some skill_tool_config rows have injected_params stored as a JSON-encoded
    string (e.g. '{}') instead of a native jsonb object — parse it back to a dict
    so SkillResponse validation doesn't reject the row."""
    if isinstance(value, dict):
        return value
    if isinstance(value, str):
        try:
            parsed = json.loads(value)
        except (TypeError, ValueError):
            return {}
        return parsed if isinstance(parsed, dict) else {}
    return {}


def _parse_json_array(raw_text: str) -> list:
    """Strip markdown code fences and parse a JSON array from LLM output."""
    raw = raw_text.strip()
    if raw.startswith("```"):
        raw = raw.split("```")[1]
        if raw.startswith("json"):
            raw = raw[4:]
        raw = raw.strip()
    result = json.loads(raw)
    if not isinstance(result, list):
        raise ValueError("Expected a JSON array")
    return result
