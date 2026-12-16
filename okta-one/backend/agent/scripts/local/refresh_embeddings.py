#!/usr/bin/env python3
"""
Refresh skill utterance embeddings and regenerate topics.

For every skill (all statuses by default; pass --only-active to restrict to
status='active'):
  1. Re-embed all existing utterances (utterance_type='utterance'): re-encodes
     the stored utterance_text with the current embedding model and overwrites
     the embedding column in-place. Utterance text is never modified.
  2. Regenerate topics (utterance_type='topic'): extracts fresh high-level topics
     from the current skill description and existing utterances (Bedrock Claude),
     embeds them, and replaces all existing topic rows. Existing regular utterances
     are not touched. Topic count auto-scales with utterance coverage.

Re-runs are idempotent. Self-contained: no agent_core imports — reads
DEFAULT_MODEL, AWS_REGION, EMBEDDING_MODEL_NAME, and FASTEMBED_CACHE_PATH
directly from .env; connects to Postgres via LOCAL_DB_* / DATABASE_URL.

Usage (from anywhere):
    uv run backend/agent/scripts/local/refresh_embeddings.py
    uv run backend/agent/scripts/local/refresh_embeddings.py --dry-run
    uv run backend/agent/scripts/local/refresh_embeddings.py --skill Expensepert
    uv run backend/agent/scripts/local/refresh_embeddings.py --skip-topics
    uv run backend/agent/scripts/local/refresh_embeddings.py --skip-utterances
    uv run backend/agent/scripts/local/refresh_embeddings.py --skill-ids uuid1,uuid2,uuid3
    uv run backend/agent/scripts/local/refresh_embeddings.py --only-active
    uv run backend/agent/scripts/local/refresh_embeddings.py --topic-count 20
    uv run backend/agent/scripts/local/refresh_embeddings.py --utterance-text "reset my password"
    uv run backend/agent/scripts/local/refresh_embeddings.py --missing-only
    uv run backend/agent/scripts/local/refresh_embeddings.py --reembed-only
    uv run backend/agent/scripts/local/refresh_embeddings.py --match-phrase "reset my password"
    uv run backend/agent/scripts/local/refresh_embeddings.py \\
        --database-url postgresql://agent:localdev@localhost:5433/agent

Connection resolution order: --database-url  →  $DATABASE_URL  →  $DATABASE_URI
  →  built from LOCAL_DB_HOST/PORT/USER/PASS/NAME (defaults localhost:5433 / agent).
Phrase-match source connection: --source-db-url  →  $SYNC_SOURCE_DB_URL  →  built
    from SYNC_SOURCE_DB_HOST/PORT/USER/PASS/NAME (defaults localhost:5433 / agent).
LLM model: $DEFAULT_MODEL (default: us.anthropic.claude-sonnet-4-6).
Embedding model: $EMBEDDING_MODEL_NAME (default: sentence-transformers/all-MiniLM-L6-v2).
"""
import argparse
import asyncio
import os
import sys
from pathlib import Path
from typing import List

import psycopg
from psycopg.conninfo import conninfo_to_dict
from psycopg.rows import dict_row

AGENT_DIR = Path(__file__).resolve().parents[2]  # backend/agent — for .env location only

from dotenv import load_dotenv
_ENV = AGENT_DIR / ".env"
if _ENV.exists():
    load_dotenv(_ENV)
    print(f"Loaded env from: {_ENV}")
else:
    print(f"Warning: .env not found at {_ENV}")

CREATED_BY = "system"

# ── Inline prompt templates (keep in sync with agent_core/core/prompts/ if updating) ──

_TOPIC_SYSTEM_PROMPT = (
    "You are a topic extraction system for skill routing. You reduce text to a short, "
    "canonical list of high-level topics (concise noun phrases) that can be matched against user queries."
)

_TOPIC_GENERATION_PROMPT = """\
Extract the high-level topics this skill handles, so incoming user queries can be routed to it by matching topics.

Skill Name: {skill_name}
Skill Description: {skill_description}
Category: {category_context}
{utterances_block}
Produce up to {count} topics. Requirements:
1. Each topic is a concise noun phrase (1-4 words) naming a subject area the skill covers — e.g. "VPN connectivity", "expense limits", "password reset", "hotel booking policy".
2. Topics must be high-level and reusable — the kind of phrase a user's intent would naturally reduce to. Do NOT copy long sentences from the description.
3. Cover the distinct capabilities the skill handles; if it spans several areas, list one topic per area.
4. No duplicates or near-duplicates. No numbering, no prefixes, no explanations.
5. Prefer the domain's standard terminology over clever synonyms, so query topics land on the same phrasing.
6. When example queries are provided, use them as grounding signal — the topics should cover the subject areas those queries represent.

Return ONLY the structured output with the topics list.\
"""

# ── Lazy embedding model ──────────────────────────────────────────────────────

_emb_model = None


def _get_embedding_model():
    global _emb_model
    if _emb_model is None:
        from fastembed import TextEmbedding
        model_name = os.getenv("EMBEDDING_MODEL_NAME", "sentence-transformers/all-MiniLM-L6-v2")
        cache_path = os.getenv("FASTEMBED_CACHE_PATH")
        print(f"  Loading embedding model: {model_name}")
        if cache_path:
            _emb_model = TextEmbedding(model_name, cache_dir=cache_path)
        else:
            _emb_model = TextEmbedding(model_name)
    return _emb_model


def encode_batch(texts: List[str]) -> List:
    return list(_get_embedding_model().embed(texts))


# ── DB URL ────────────────────────────────────────────────────────────────────

def db_url(args) -> str:
    if args.database_url:
        return args.database_url
    env_url = os.getenv("DATABASE_URL") or os.getenv("DATABASE_URI")
    if env_url:
        return env_url
    host = os.getenv("LOCAL_DB_HOST", "localhost")
    port = os.getenv("LOCAL_DB_PORT", "5433")
    user = os.getenv("LOCAL_DB_USER", "agent")
    pw   = os.getenv("LOCAL_DB_PASS", "localdev")
    name = os.getenv("LOCAL_DB_NAME", "agent")
    return f"postgresql://{user}:{pw}@{host}:{port}/{name}"


def source_db_url(args) -> str:
    if args.source_db_url:
        return args.source_db_url
    env_url = os.getenv("SYNC_SOURCE_DB_URL")
    if env_url:
        return env_url
    host = os.getenv("SYNC_SOURCE_DB_HOST", "localhost")
    port = os.getenv("SYNC_SOURCE_DB_PORT", "5433")
    user = os.getenv("SYNC_SOURCE_DB_USER", "agent")
    pw = os.getenv("SYNC_SOURCE_DB_PASS", "localdev")
    name = os.getenv("SYNC_SOURCE_DB_NAME", "agent")
    return f"postgresql://{user}:{pw}@{host}:{port}/{name}"


def redact_db_target(conn_url: str) -> str:
    """Return a safe display value for URI and libpq-style connection strings."""
    try:
        details = conninfo_to_dict(conn_url)
    except Exception:
        return "[redacted]"

    host = details.get("host")
    dbname = details.get("dbname")
    if not host or not dbname:
        return "[redacted]"

    port = details.get("port")
    authority = f"{host}:{port}" if port else host
    return f"{authority}/{dbname}"


def vec_literal(vec) -> str:
    return "[" + ",".join(f"{x:.10f}" for x in vec) + "]"


# ── Core operations ───────────────────────────────────────────────────────────

def find_source_similarity_matches(conn_url: str, query_embedding: List[float], limit: int = 5) -> List[dict]:
    """Return the closest embedded utterances and topics in the source database."""
    with psycopg.connect(conn_url) as conn:
        with conn.cursor(row_factory=dict_row) as cur:
            cur.execute(
                "WITH q AS (SELECT %s::vector AS vec) "
                "SELECT s.skill_name, s.status, su.utterance_type, "
                "su.utterance_text AS matched_text, "
                "1 - (su.embedding <=> q.vec) AS similarity "
                "FROM skill_utterance su "
                "JOIN skill s ON s.skill_id = su.skill_id "
                "CROSS JOIN q "
                "WHERE s.deleted_at IS NULL "
                "AND su.embedding IS NOT NULL "
                "ORDER BY su.embedding <=> q.vec "
                "LIMIT %s",
                (vec_literal(query_embedding), limit),
            )
            return cur.fetchall()


def match_phrase_in_source(args) -> None:
    """Embed a phrase and print its five closest source database records."""
    source_url = source_db_url(args)
    print(f"SOURCE DB: {redact_db_target(source_url)}")
    print(f"Matching phrase: {args.match_phrase!r}")

    vector = encode_batch([args.match_phrase])[0]
    matches = find_source_similarity_matches(source_url, vector.tolist())
    if not matches:
        print("No embedded utterances or topics found in the source database.")
        return

    print("\nTop 5 matches:")
    for index, match in enumerate(matches, start=1):
        print(
            f"{index}. score={match['similarity']:.4f} "
            f"skill={match['skill_name']!r} status={match['status']} "
            f"type={match['utterance_type']}\n"
            f"   {match['matched_text']}"
        )


def refresh_single_utterance(conn_url: str, utterance_text: str, dry_run: bool) -> int:
    """Re-encode and overwrite the embedding for row(s) matching utterance_text exactly."""
    with psycopg.connect(conn_url) as conn:
        with conn.cursor(row_factory=dict_row) as cur:
            cur.execute(
                "SELECT utterance_id, skill_id, utterance_text FROM skill_utterance "
                "WHERE utterance_text = %s",
                (utterance_text,),
            )
            rows = cur.fetchall()

    if not rows:
        print(f"✗ No rows found with utterance_text = {utterance_text!r}")
        return 0

    print(f"Found {len(rows)} matching row(s):")
    for r in rows:
        print(f"  utterance_id={r['utterance_id']} skill_id={r['skill_id']}")

    if dry_run:
        print("[DRY RUN] Would update embeddings for the above row(s)")
        return len(rows)

    vectors = encode_batch([r["utterance_text"] for r in rows])
    with psycopg.connect(conn_url) as conn:
        with conn.cursor() as cur:
            for row, vec in zip(rows, vectors):
                cur.execute(
                    "UPDATE skill_utterance SET embedding = %s::vector "
                    "WHERE utterance_id = %s",
                    (vec_literal(vec.tolist()), row["utterance_id"]),
                )
        conn.commit()
    print(f"✓ Updated {len(rows)} embedding(s)")
    return len(rows)


def refresh_utterance_embeddings(conn_url: str, skill: dict, dry_run: bool, missing_only: bool = False) -> int:
    """Re-encode utterance texts and overwrite their embeddings. Returns count updated.

    When missing_only is set, only rows with embedding IS NULL are touched.
    """
    sid = skill["skill_id"]
    null_clause = " AND embedding IS NULL" if missing_only else ""
    with psycopg.connect(conn_url) as conn:
        with conn.cursor(row_factory=dict_row) as cur:
            cur.execute(
                "SELECT utterance_id, utterance_text FROM skill_utterance "
                "WHERE skill_id = %s AND utterance_type = 'utterance'" + null_clause + " "
                "ORDER BY created_at",
                (sid,),
            )
            rows = cur.fetchall()

    if not rows:
        print("  (no utterances)" if not missing_only else "  (no utterances missing embeddings)")
        return 0

    texts = [r["utterance_text"] for r in rows]
    print(f"  Utterances ({len(rows)}): re-embedding...")
    if dry_run:
        print("  [DRY RUN] Would update embeddings for the above utterances")
        return len(rows)

    vectors = encode_batch(texts)
    with psycopg.connect(conn_url) as conn:
        with conn.cursor() as cur:
            for row, vec in zip(rows, vectors):
                cur.execute(
                    "UPDATE skill_utterance SET embedding = %s::vector "
                    "WHERE utterance_id = %s",
                    (vec_literal(vec.tolist()), row["utterance_id"]),
                )
        conn.commit()
    print(f"  ✓ Updated {len(rows)} utterance embeddings")
    return len(rows)


def refresh_topic_embeddings_inplace(conn_url: str, skill: dict, dry_run: bool, missing_only: bool = True) -> int:
    """Re-encode existing topic rows and overwrite their embedding column in place.

    Never calls the LLM and never adds/removes/changes any topic rows — only the
    embedding vectors are updated. When ``missing_only`` is set, restricts to rows
    with embedding IS NULL (backfill); otherwise re-embeds every existing topic row
    (use after an embedding-model change)."""
    sid = skill["skill_id"]
    null_clause = " AND embedding IS NULL" if missing_only else ""
    with psycopg.connect(conn_url) as conn:
        with conn.cursor(row_factory=dict_row) as cur:
            cur.execute(
                "SELECT utterance_id, utterance_text FROM skill_utterance "
                "WHERE skill_id = %s AND utterance_type = 'topic'" + null_clause + " "
                "ORDER BY created_at",
                (sid,),
            )
            rows = cur.fetchall()

    if not rows:
        print("  (no topics missing embeddings)" if missing_only else "  (no topics)")
        return 0

    texts = [r["utterance_text"] for r in rows]
    print(f"  Topics ({len(rows)}): "
          + ("backfilling missing embeddings..." if missing_only else "re-embedding in place..."))
    if dry_run:
        print("  [DRY RUN] Would update embeddings for the above topics")
        return len(rows)

    vectors = encode_batch(texts)
    with psycopg.connect(conn_url) as conn:
        with conn.cursor() as cur:
            for row, vec in zip(rows, vectors):
                cur.execute(
                    "UPDATE skill_utterance SET embedding = %s::vector "
                    "WHERE utterance_id = %s",
                    (vec_literal(vec.tolist()), row["utterance_id"]),
                )
        conn.commit()
    print(f"  ✓ Updated {len(rows)} topic embeddings")
    return len(rows)


async def _call_llm_for_topics(
    skill_name: str,
    skill_description: str,
    category_context: str,
    utterances: List[str],
    count: int,
    model_id: str,
    region: str,
) -> List[str]:
    """Direct Bedrock call — no agent_core dependency."""
    from langchain_aws import ChatBedrockConverse
    from pydantic import BaseModel, Field
    from langchain_core.messages import SystemMessage, HumanMessage

    class GeneratedTopics(BaseModel):
        topics: List[str] = Field(
            description="High-level topics (concise noun phrases) this skill handles"
        )

    MAX_GROUNDING_UTTERANCES = 50
    if utterances:
        grounding = utterances[:MAX_GROUNDING_UTTERANCES]
        lines = "\n".join(f"- {u}" for u in grounding)
        utterances_block = f"\nExample user queries this skill handles:\n{lines}\n"
    else:
        utterances_block = ""

    prompt_text = _TOPIC_GENERATION_PROMPT.format(
        count=count,
        skill_name=skill_name,
        skill_description=skill_description,
        category_context=category_context,
        utterances_block=utterances_block,
    )

    import boto3
    client = boto3.client("bedrock-runtime", region_name=region)
    llm = ChatBedrockConverse(client=client, model=model_id, temperature=0)
    raw = await llm.with_structured_output(GeneratedTopics).ainvoke([
        SystemMessage(content=_TOPIC_SYSTEM_PROMPT),
        HumanMessage(content=prompt_text),
    ])
    result: GeneratedTopics = raw  # type: ignore[assignment]

    if not result or not result.topics:
        return []

    seen: set = set()
    unique: List[str] = []
    for t in result.topics:
        t = (t or "").strip()
        key = t.lower()
        if t and key not in seen:
            seen.add(key)
            unique.append(t)
    return unique


async def refresh_topics(
    conn_url: str,
    skill: dict,
    dry_run: bool,
    base_count: int,
    model_id: str,
    region: str,
) -> int:
    """Regenerate topics from description + utterances and replace topic rows. Returns count inserted."""
    sid = skill["skill_id"]
    name = skill["skill_name"]

    with psycopg.connect(conn_url) as conn:
        with conn.cursor(row_factory=dict_row) as cur:
            cur.execute(
                "SELECT utterance_text FROM skill_utterance "
                "WHERE skill_id = %s AND utterance_type = 'utterance' "
                "ORDER BY created_at",
                (sid,),
            )
            utterances = [r["utterance_text"] for r in cur.fetchall()]

    # Auto-scale: at least base_count, at most 30, roughly 1 topic per 5 utterances
    count = min(30, max(base_count, len(utterances) // 5)) if utterances else base_count
    print(f"  Generating up to {count} topics ({len(utterances)} utterances as grounding)...")

    topics = await _call_llm_for_topics(
        skill_name=name,
        skill_description=skill.get("skill_description") or "",
        category_context=skill.get("category_name") or "General",
        utterances=utterances,
        count=count,
        model_id=model_id,
        region=region,
    )
    if not topics:
        print("  ⚠ No topics extracted — skipping topic refresh")
        return 0

    print(f"  Topics ({len(topics)}): {topics}")
    if dry_run:
        print("  [DRY RUN] Would replace topic rows with the above")
        return len(topics)

    vectors = encode_batch(topics)
    with psycopg.connect(conn_url) as conn:
        with conn.cursor() as cur:
            cur.execute(
                "DELETE FROM skill_utterance WHERE skill_id = %s AND utterance_type = 'topic'",
                (sid,),
            )
            for t, v in zip(topics, vectors):
                cur.execute(
                    "INSERT INTO skill_utterance "
                    "(skill_id, utterance_text, embedding, utterance_type, created_by, last_updated_by) "
                    "VALUES (%s, %s, %s::vector, 'topic', %s, %s)",
                    (sid, t, vec_literal(v.tolist()), CREATED_BY, CREATED_BY),
                )
        conn.commit()
    print(f"  ✓ Replaced topic rows with {len(topics)} new topics")
    return len(topics)


# ── Main ──────────────────────────────────────────────────────────────────────

async def run(args) -> None:
    if args.match_phrase is not None:
        match_phrase_in_source(args)
        return

    url = db_url(args)
    print(f"DB: {url.rsplit('@', 1)[-1]}")

    if args.utterance_text is not None:
        refresh_single_utterance(url, args.utterance_text, args.dry_run)
        return

    model_id = os.getenv("DEFAULT_MODEL", "us.anthropic.claude-sonnet-4-6")
    region   = os.getenv("AWS_REGION", "us-west-2")
    if not args.skip_topics and not args.missing_only and not args.reembed_only:
        print(f"LLM: {model_id} (region: {region})")

    with psycopg.connect(url) as conn:
        with conn.cursor(row_factory=dict_row) as cur:
            if args.only_active:
                cur.execute(
                    "SELECT skill_id, skill_name, skill_description, category_name "
                    "FROM v_skill_router ORDER BY skill_name"
                )
            else:
                cur.execute(
                    "SELECT s.skill_id, s.skill_name, s.skill_description, s.status, "
                    "sc.category_name "
                    "FROM skill s "
                    "LEFT JOIN skill_category sc ON sc.category_id = s.category_id "
                    "  AND sc.deleted_at IS NULL "
                    "WHERE s.deleted_at IS NULL "
                    "ORDER BY s.skill_name"
                )
            skills = cur.fetchall()

    if args.skill:
        skills = [s for s in skills if s["skill_name"] == args.skill]
        if not skills:
            print(f"✗ Skill '{args.skill}' not found among enabled skills")
            sys.exit(1)

    if args.skill_ids:
        requested = {sid.strip() for sid in args.skill_ids.split(",") if sid.strip()}
        skills = [s for s in skills if str(s["skill_id"]) in requested]
        found = {str(s["skill_id"]) for s in skills}
        missing = requested - found
        if missing:
            print(f"✗ Skill ID(s) not found among enabled skills: {', '.join(sorted(missing))}")
            sys.exit(1)

    mode_parts = []
    if not args.skip_utterances:
        mode_parts.append("utterance embeddings" if not args.missing_only else "missing utterance embeddings")
    if not args.skip_topics:
        if args.missing_only:
            mode_parts.append("missing topic embeddings")
        elif args.reembed_only:
            mode_parts.append("topic embeddings (in place)")
        else:
            mode_parts.append("topics")
    mode_label = " + ".join(mode_parts) if mode_parts else "nothing"

    scope = "active skills only" if args.only_active else "all skills (all statuses)"
    print(f"Refreshing {mode_label} for {len(skills)} skill(s) [{scope}]"
          + (" (dry run)" if args.dry_run else ""))

    ok = 0
    failed = 0
    for skill in skills:
        name = skill["skill_name"]
        print(f"\n{'='*60}\n  Skill: {name}\n{'='*60}")
        try:
            if not args.skip_utterances:
                refresh_utterance_embeddings(url, skill, args.dry_run, missing_only=args.missing_only)
            if not args.skip_topics:
                if args.missing_only:
                    refresh_topic_embeddings_inplace(url, skill, args.dry_run, missing_only=True)
                elif args.reembed_only:
                    refresh_topic_embeddings_inplace(url, skill, args.dry_run, missing_only=False)
                else:
                    await refresh_topics(url, skill, args.dry_run, args.topic_count, model_id, region)
            ok += 1
        except Exception as e:
            print(f"  ✗ Failed for '{name}': {e}")
            failed += 1

    print(f"\n{'='*60}\n  Done: {ok} succeeded, {failed} failed\n{'='*60}")
    if failed:
        sys.exit(1)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Refresh utterance embeddings and regenerate skill topics"
    )
    parser.add_argument("--dry-run", action="store_true",
                        help="Show what would change without writing to the DB")
    parser.add_argument("--utterance-text", metavar="TEXT",
                        help="Re-embed only the row(s) whose utterance_text matches this exactly, "
                             "then exit (skips the whole skill/topic refresh flow)")
    parser.add_argument("--match-phrase", metavar="TEXT",
                        help="Embed TEXT and print its five closest utterances/topics from the "
                             "read-only SYNC_SOURCE_DB, then exit")
    parser.add_argument("--skill", help="Only refresh the skill with this exact name")
    parser.add_argument("--skill-ids", metavar="ID[,ID,...]",
                        help="Comma-separated skill IDs to refresh (e.g. uuid1,uuid2)")
    parser.add_argument("--only-active", action="store_true",
                        help="Only process skills with status='active' (default: all non-deleted skills)")
    parser.add_argument("--skip-utterances", action="store_true",
                        help="Skip re-embedding existing utterances")
    parser.add_argument("--skip-topics", action="store_true",
                        help="Skip topic regeneration")
    parser.add_argument("--missing-only", action="store_true",
                        help="Only backfill rows with embedding IS NULL; never generate new "
                             "utterances/topics or call the LLM (utterances re-embedded in place, "
                             "existing topic rows filled in, no topic regeneration)")
    parser.add_argument("--reembed-only", action="store_true",
                        help="Re-embed ALL existing utterances AND existing topic rows in place "
                             "(overwrite every embedding vector) without calling the LLM and "
                             "without deleting/regenerating any rows. Use after an embedding-model "
                             "change. Ignored if --missing-only is also set.")
    parser.add_argument("--topic-count", type=int, default=15, metavar="N",
                        help="Minimum topics to generate per skill (default: 15); "
                             "auto-scales up to 30 based on utterance count")
    parser.add_argument("--database-url",
                        help="Override DB URL (else LOCAL_DB_* / DATABASE_URL)")
    parser.add_argument("--source-db-url",
                        help="Override source DB for --match-phrase (else SYNC_SOURCE_DB_URL / "
                             "SYNC_SOURCE_DB_*)")
    args = parser.parse_args()

    if args.skip_utterances and args.skip_topics:
        print("Error: --skip-utterances and --skip-topics both set — nothing to do")
        sys.exit(1)

    asyncio.run(run(args))


if __name__ == "__main__":
    main()
