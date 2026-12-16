"""
Skill Router - Classifies user intent and selects the appropriate skill.

Hybrid routing system:
        Embedding similarity search (pgvector)
        LLM fallback for ambiguous cases

The router skips the LLM when embeddings are confident enough and
falls back to the LLM when results are ambiguous or no embeddings match.
"""
import asyncio
import json
from observability import get_logger, emit_metric
import os
import time
from typing import List, Dict, Any, Optional, Tuple

from pydantic import BaseModel, Field, field_validator
from langchain_core.messages import SystemMessage, HumanMessage

from agent_core.core.errors import ErrorCode, error_log_fields
from agent_core.core.llm import get_router_llm
from agent_core.core.prompt_config import PromptConfig
from agent_core.services.skills.query_topic_extractor import QueryTopicExtractor
from agent_core.utils.env import env_bool

logger = get_logger(__name__)

# Imported from PromptConfig — edit in src/core/prompt_config.py
ROUTER_SYSTEM_PROMPT = PromptConfig.ROUTER_SYSTEM_PROMPT


class SkillSelection(BaseModel):
    """A single skill match from the router."""
    skill_number: int = Field(
        description="The number shown before the skill's name in the list, e.g. 1, 2, 3"
    )
    reasoning: str = Field(description="One sentence explaining why this skill was selected")
    confidence: float = Field(description="Confidence score between 0.0 and 1.0")


class SkillSelectionList(BaseModel):
    """Wrapper for multi-match router output."""
    matches: list[SkillSelection] = Field(
        default_factory=list,
        description="Ranked list of matching skills (best first). 0-3 items.",
    )

    @field_validator("matches", mode="before")
    @classmethod
    def _coerce_json_string(cls, v: Any) -> Any:
        """Accept a JSON-encoded array where a real array was expected.

        The small router model (Nova Lite) occasionally double-encodes this
        nested list, emitting ``{"matches": "[{\\"skill_number\\": 1, ...}]"}``
        — a complete, correct answer wrapped in a string. Pydantic rejects that
        with ``list_type``, langchain's tool parser raises, and _route_by_llm
        returns [] — which on the LLM-rescue path (similarity found nothing)
        means the turn falls through to the fallback node even though the model
        had picked the right skill at high confidence. Observed roughly 1 turn
        in 400 at temperature 0; ``with_structured_output`` alone does not
        prevent it, which is why the two tiny-model callers in this package
        (QueryTopicExtractor, TopicClassifier) parse tolerant JSON instead.

        Widening only: a well-formed list is returned untouched. A string that
        is not valid JSON is also returned untouched so the original
        ``list_type`` error still surfaces rather than being masked — the
        caller's retry then gets its chance.
        """
        if isinstance(v, str):
            try:
                return json.loads(v)
            except (json.JSONDecodeError, TypeError):
                return v
        return v


# ── Routing Configuration ──────────────────────────────────────────────────

class RouterConfig:
    """Configuration for routing thresholds. All values can be overridden via environment variables."""

    # Utterance-based routing (multi-utterance path)
    ENABLE_UTTERANCE_ROUTING: bool = env_bool("ROUTER_ENABLE_UTTERANCE_ROUTING", True)
    # Single gate for the utterance path, applied in SQL. No per-skill override.
    UTTERANCE_MIN_SIMILARITY: float = float(os.getenv("ROUTER_UTTERANCE_MIN_SIMILARITY", "0.70"))

    # Topic-to-topic routing (query topics vs skill topics — symmetric match).
    # Both sides are short topic phrases so comparison is high-precision.
    # Defaults are STARTING POINTS for all-MiniLM cosine; re-tune per env.
    ENABLE_TOPIC_ROUTING: bool = env_bool("ROUTER_ENABLE_TOPIC_ROUTING", True)
    TOPIC_MIN_SIMILARITY: float = float(os.getenv("ROUTER_TOPIC_MIN_SIMILARITY", "0.45"))
    TOPIC_FAST_PATH_CONFIDENCE: float = float(os.getenv("ROUTER_TOPIC_FAST_PATH_CONFIDENCE", "0.62"))

    # LLM fallback
    LLM_MIN_CONFIDENCE: float = float(os.getenv("ROUTER_LLM_MIN_CONFIDENCE", "0.70"))

    # Weak-similarity adjudication band.
    # When the TOP similarity confidence lands below this, similarity is no
    # longer treated as the final semantic answer: the LLM classifier also runs
    # and its matches are merged in (see `route`). Deliberately a separate knob
    # from LLM_MIN_CONFIDENCE — they share a default by coincidence, not meaning,
    # and need to be tuned independently.
    ADJUDICATION_CONFIDENCE: float = float(os.getenv("ROUTER_ADJUDICATION_CONFIDENCE", "0.70"))

    # Intent-check thresholds (used by IntentCheckNode)
    FAST_PATH_CONFIDENCE: float = float(os.getenv("ROUTER_FAST_PATH_CONFIDENCE", "0.82"))
    FAST_PATH_GAP: float = float(os.getenv("ROUTER_FAST_PATH_GAP", "0.15"))

    # Feature flags
    ENABLE_LLM_FALLBACK: bool = env_bool("ROUTER_ENABLE_LLM_FALLBACK", True)

class SkillRouter:
    """
    Hybrid Skill Router.
    
    Embedding similarity search via pgvector
    LLM fallback for ambiguous cases
    """
    
    def __init__(self, db_manager=None, embedding_service=None):
        """
        Initialize router with optional dependency injection.
        
        Args:
            db_manager: DatabaseManager instance (for pgvector search)
            embedding_service: EmbeddingService instance (for query encoding)
        """
        # LLM is created lazily on first route() call
        self._llm = None
        self._db = db_manager
        self._embedding_service = embedding_service
        self._config = RouterConfig()
        # Query-time topic extractor (Nova Micro). Lazy LLM init inside.
        self._topic_extractor = QueryTopicExtractor()
        
        logger.info(
            f"SkillRouter initialized (topic={self._config.ENABLE_TOPIC_ROUTING}, "
            f"utterance={self._config.ENABLE_UTTERANCE_ROUTING}, "
            f"llm_fallback={self._config.ENABLE_LLM_FALLBACK})"
        )
    
    def _get_db(self):
        """Return the injected database manager. Fails fast if not provided."""
        if self._db is None:
            raise RuntimeError(
                "SkillRouter requires a DatabaseManager instance. "
                "Pass db_manager= to the constructor."
            )
        return self._db
    
    def _get_embedding_service(self):
        """Return the injected embedding service. Fails fast if not provided."""
        if self._embedding_service is None:
            raise RuntimeError(
                "SkillRouter requires an EmbeddingService instance. "
                "Pass embedding_service= to the constructor."
            )
        return self._embedding_service

    async def _get_llm(self):
        """Lazy-init the structured-output router LLM.

        include_raw=True keeps the raw AIMessage (and its usage_metadata)
        alongside the parsed result — with_structured_output()'s default
        parsed-only return discards token usage entirely.
        """
        if self._llm is None:
            base_llm = await get_router_llm()
            self._llm = base_llm.with_structured_output(SkillSelectionList, include_raw=True)
            logger.info("Router LLM created with SkillSelectionList structured output")
        return self._llm

    # ── Similarity-based routing (shared logic) ──────────────────────────

    def _to_matches(
        self,
        rows: List[Dict[str, Any]],
        *,
        source: str,
    ) -> List[Dict[str, Any]]:
        """Shape search rows into match dicts.

        The SQL floors (UTTERANCE_MIN_SIMILARITY and TOPIC_MIN_SIMILARITY) are
        the only similarity gates. There is no per-skill gate. Rows arrive
        already scoped by the SQL candidate predicate, so this does NOT
        re-filter against a separately fetched skill list — see
        ``search_utterances_by_embedding`` for why that was harmful.
        """
        matched: List[Dict[str, Any]] = []
        for r in rows:
            matched.append({
                "skill_id": r["skill_id"],
                "skill_name": r["skill_name"],
                "category_name": r.get("category_name") or "",
                # Carried so callers can build the reasoner's admitted-skills
                # shortlist from the match itself. Intersecting matches with a
                # separately fetched skill list reintroduces the stale-cache
                # drop this search was changed to avoid.
                "skill_description": r.get("skill_description") or "",
                "skill_type": r.get("skill_type") or "",
                "reasoning": (
                    f"{source.capitalize()} similarity: {r['similarity']:.3f} "
                    f"(matched: '{r.get('matched_utterance', '')}', "
                    f"count={r.get('match_count', 1)})"
                ),
                "confidence": r["similarity"],
                "source": source,
            })
        return matched

    # ── Utterance-based routing ─────────────────────────────────────────────

    async def _route_by_utterance(
        self,
        query_embedding: Any,
        candidate_skill_ids: Optional[List[str]] = None,
        excluded_skill_ids: Optional[List[str]] = None,
    ) -> List[Dict[str, Any]]:
        """Route using utterance embedding similarity (20-30 utterances per skill)."""
        db = self._get_db()
        start = time.time()
        try:
            rows = await asyncio.to_thread(
                db.search_utterances_by_embedding,
                query_embedding,
                limit=5,
                min_similarity=self._config.UTTERANCE_MIN_SIMILARITY,
                candidate_skill_ids=candidate_skill_ids,
                excluded_skill_ids=excluded_skill_ids,
            )
        except Exception as e:
            logger.warning(f"Utterance routing failed: {e}, falling back")
            return []

        matched = self._to_matches(rows, source="utterance")
        if matched:
            logger.info(
                f"Utterance route: {len(matched)} matches, top={matched[0]['confidence']:.3f} "
                f"(total={(time.time()-start)*1000:.1f}ms)"
            )
        return matched

    # ── Topic-based routing ───────────────────────────────────────────────

    async def _route_by_topic(
        self,
        topic_vecs: List[List[float]],
        candidate_skill_ids: Optional[List[str]] = None,
        excluded_skill_ids: Optional[List[str]] = None,
    ) -> List[Dict[str, Any]]:
        """Route by matching query-topic vectors against skill 'topic' rows.

        Each extracted query topic is searched independently and results are
        unioned per skill_id, keeping the best similarity across topics — so a
        multi-intent query surfaces every skill whose topic matched any of the
        query's topics (native multi-intent routing, no sub-question splitting).
        """
        if not topic_vecs:
            return []

        db = self._get_db()
        start = time.time()
        try:
            search_results = await asyncio.gather(*[
                asyncio.to_thread(
                    db.search_topics_by_embedding,
                    tv,
                    5,
                    self._config.TOPIC_MIN_SIMILARITY,
                    candidate_skill_ids=candidate_skill_ids,
                    excluded_skill_ids=excluded_skill_ids,
                )
                for tv in topic_vecs
            ])
        except Exception as e:
            logger.warning(f"Topic routing failed: {e}, falling back")
            return []

        # Union per skill, keeping the best-matching topic per skill.
        by_id: Dict[str, Dict[str, Any]] = {}
        for results in search_results:
            for r in results:
                sid = r["skill_id"]
                if sid not in by_id or r["similarity"] > by_id[sid]["similarity"]:
                    by_id[sid] = r

        rows = sorted(by_id.values(), key=lambda r: r["similarity"], reverse=True)
        matched = self._to_matches(rows, source="topic")
        if matched:
            logger.info(
                f"Topic route: {len(matched)} matches, top={matched[0]['confidence']:.3f} "
                f"({len(topic_vecs)} query topics, total={(time.time()-start)*1000:.1f}ms)"
            )
        return matched

    # ── LLM-based routing ─────────────────────────────────────────────────

    async def _route_by_llm(
        self,
        question: str,
        available_skills: List[Dict[str, Any]],
    ) -> List[Dict[str, Any]]:
        """
        Route using LLM classification.
        
        Args:
            question: User query
            available_skills: List of available skills
            
        Returns:
            List of matched skills with confidence scores
        """
        start = time.time()

        # Build a numbered skill list for the prompt. Numbers (not names) are
        # what the LLM is asked to return — Nova Lite is prone to mangling long
        # or punctuated skill names (truncation, paraphrasing, casing drift),
        # which silently drops a correct pick at the skills_by_number lookup
        # below. A small integer can't be misspelled the same way.
        skill_lines = []
        for i, s in enumerate(available_skills, start=1):
            skill_lines.append(
                f"### {i}. {s['skill_name']}\n"
                f"- Description: {s.get('skill_description', '')}"
            )
        skill_list_str = "\n\n".join(skill_lines)
        skills_by_number = {i: s for i, s in enumerate(available_skills, start=1)}

        system_prompt = ROUTER_SYSTEM_PROMPT.format(skill_list=skill_list_str)

        # NO user-identity injection: router.txt has exactly one placeholder
        # ({skill_list}) and never references the user, so the block was ~250
        # unused tokens landing after the prompt's closing instruction — the
        # recency slot before the question. Measured to distort the equivalent
        # classifier in followup_check; unproven here (different model), but the
        # value was unused either way. See followup_check for the evidence.
        invoke_messages = [
            SystemMessage(content=system_prompt),
            HumanMessage(content=question),
        ]
        _llm_start = time.time()

        # One retry. Second line of defence behind SkillSelectionList's
        # _coerce_json_string validator: that validator rescues the malformation
        # we have actually observed (a JSON-encoded nested array) without a
        # round-trip, so a rescued response never reaches this handler. The retry
        # covers what it cannot repair — a throttle, a timeout, a truncated
        # response, or a differently-shaped schema violation. Only the final
        # attempt returns [], which on the LLM-rescue path means the fallback
        # node, so it is worth one more call before conceding the turn.
        result: Optional[SkillSelectionList] = None
        raw_result = None
        for attempt in range(2):
            try:
                llm = await self._get_llm()
                raw_result = await llm.ainvoke(invoke_messages)
                result = raw_result["parsed"]
                if result is None:
                    raise raw_result["parsing_error"] or ValueError("SkillSelectionList parsing failed")
                break
            except Exception as e:
                _llm_latency_ms = round((time.time() - _llm_start) * 1000)
                is_final = attempt == 1
                logger.exception(
                    "Router LLM call failed" if is_final else "Router LLM call failed — retrying",
                    event_type="llm_invocation",
                    node_name="intent_check",
                    phase="core_agent",
                    latency_ms=_llm_latency_ms,
                    attempt=attempt + 1,
                    **error_log_fields(e, default_code=ErrorCode.SKILL_ROUTING_FAILED),
                )
                if not is_final:
                    # Dimensioned separately so a rising retry rate is visible
                    # before it turns into user-visible fallbacks.
                    emit_metric("LLMInvocationRetry", 1, unit="Count", dimensions={"node_name": "intent_check"})
                    continue
                emit_metric("LLMInvocationError", 1, unit="Count", dimensions={"node_name": "intent_check"})
                return []

        _llm_latency_ms = round((time.time() - _llm_start) * 1000)
        usage = getattr(raw_result["raw"], "usage_metadata", None) or {}
        logger.info(
            "Router LLM invocation",
            event_type="llm_invocation",
            node_name="intent_check",
            phase="core_agent",
            latency_ms=_llm_latency_ms,
            input_tokens=usage.get("input_tokens") or usage.get("prompt_tokens"),
            output_tokens=usage.get("output_tokens") or usage.get("completion_tokens"),
            total_tokens=usage.get("total_tokens"),
        )
        emit_metric("LLMInvocationLatency", _llm_latency_ms, unit="Milliseconds", dimensions={"node_name": "intent_check"})

        matched: List[Dict[str, Any]] = []
        for sel in result.matches:
            skill_meta = skills_by_number.get(sel.skill_number)
            if skill_meta is None:
                logger.warning(f"Router returned skill_number {sel.skill_number} but not found in available skills — skipping")
                continue

            min_conf = self._config.LLM_MIN_CONFIDENCE
            if sel.confidence < min_conf:
                logger.info(
                    f"Dropping '{skill_meta['skill_name']}' — LLM confidence {sel.confidence:.2f} < min_conf {min_conf:.2f}"
                )
                continue

            matched.append({
                "skill_id": skill_meta["skill_id"],
                "skill_name": skill_meta["skill_name"],
                "category_name": skill_meta.get("category_name", ""),
                "skill_description": skill_meta.get("skill_description", ""),
                "skill_type": skill_meta.get("skill_type", ""),
                "reasoning": sel.reasoning,
                "confidence": sel.confidence,
                "source": "llm",
            })

        # Sort descending by confidence
        matched.sort(key=lambda m: m["confidence"], reverse=True)

        llm_time = time.time() - start
        logger.info(
            f"LLM route: {len(matched)} matches "
            f"(time={llm_time*1000:.1f}ms)"
        )
        
        return matched

    # ── Main routing entry point ───────────────────────────────────────────

    async def route(
        self,
        question: str,
        available_skills: List[Dict[str, Any]],
        additional_queries: Optional[List[str]] = None,
        candidate_skill_ids: Optional[List[str]] = None,
        excluded_skill_ids: Optional[List[str]] = None,
    ) -> List[Dict[str, Any]]:
        """
          Hybrid Routing: Classify question → return ranked list of matched skills.

          Routing flow:
             1. Topic + utterance similarity search (pgvector), run in parallel
                 - Topic path: query topics (Nova Micro) vs skill topics
                 - Utterance path: raw query vs skill utterances
                 - If either is confident enough, return immediately (skip LLM)
             2. LLM fallback for ambiguous cases

        Args:
            question: User's question
            available_skills: Skill metadata used to build the LLM classifier's
                prompt. NOT used to filter similarity results — the SQL
                candidate predicate is the only place visibility is decided.
            candidate_skill_ids: Restrict the search to exactly these skills
                regardless of status. An empty list matches nothing; None on
                the production path searches active skills only. Category pins
                resolve to active skill IDs before this call.
            excluded_skill_ids: Subtract these from the candidate set (set from
                a dissatisfaction reroute).

        Returns:
            list[dict] of { skill_id, skill_name, reasoning, confidence, source }
            sorted by confidence DESC, filtered by the similarity and confidence floors.
            Empty list when nothing matches.
        """
        start = time.time()

        # No early return on an empty list: it only feeds the LLM prompt, and a
        # stale-empty cache must not stop the live search finding a skill
        # activated since. The LLM paths below check it themselves.
        if not available_skills:
            logger.warning("No cached skills for the LLM classifier; similarity search only")

        # ── Prepare query vectors (topic path + utterance path) ─────────────
        # Two DELIBERATELY DIFFERENT query representations keep each comparison
        # symmetric:
        #   • Topic path:     Nova-Micro-extracted query TOPICS  vs  skill topics
        #   • Utterance path: the RAW query embedding            vs  skill utterances
        # Query-topic extraction (LLM) and the raw-query encode run concurrently
        # so the utterance path never waits on the LLM hop.
        embedding_svc = self._get_embedding_service()

        # Query variants to search: the primary query plus any additional ones
        # (e.g. the original user message alongside a follow-up's generated
        # standalone query). Topic EXTRACTION (the only LLM hop here) runs on the
        # PRIMARY query alone — additional variants are embedded and searched
        # DIRECTLY against both the utterance and topic indices, no extra LLM.
        query_variants: List[str] = [question]
        for q in (additional_queries or []):
            if isinstance(q, str) and q and q not in query_variants:
                query_variants.append(q)

        async def _extract_topics():
            # Single topic-extraction call, on the primary query only.
            if not self._config.ENABLE_TOPIC_ROUTING:
                return []
            return await self._topic_extractor.extract(question)

        async def _encode_variants():
            # One embedding per query variant (batch, local embedding model —
            # not an LLM). Empty on failure so the utterance path is skipped,
            # matching prior single-query behaviour.
            try:
                arr = await asyncio.to_thread(embedding_svc.encode_batch, query_variants)
                return [row for row in arr]
            except Exception as e:
                logger.warning(f"Router: query encode failed: {e}")
                return []

        topics, query_embeddings = await asyncio.gather(_extract_topics(), _encode_variants())

        # Topic-search query vectors: the extracted (primary) query topics, PLUS
        # the raw embeddings of any additional variants (searched directly — no
        # extraction). Same model/dim as skill topics.
        topic_vecs: List[List[float]] = []
        if topics:
            try:
                arr = await asyncio.to_thread(embedding_svc.encode_batch, topics)
                topic_vecs = [row.tolist() for row in arr]
            except Exception as e:
                logger.warning(f"Router: topic encode failed: {e}")
        for emb in query_embeddings[1:]:  # additional variants only
            topic_vecs.append(emb.tolist() if hasattr(emb, "tolist") else list(emb))

        # ── Run utterance AND topic searches in parallel ────────────────────
        # Running both catches skills surfaced by one index but not the other
        # (topics = precision fast-path; utterances = phrasing recall backstop).
        async def _noop():
            return []

        async def _route_utterances_all():
            # Search each query variant's embedding against the utterance index,
            # then union the per-variant matches (keep-max confidence per skill).
            if not (self._config.ENABLE_UTTERANCE_ROUTING and query_embeddings):
                return []
            per_variant = await asyncio.gather(*[
                self._route_by_utterance(
                    emb,
                    candidate_skill_ids=candidate_skill_ids,
                    excluded_skill_ids=excluded_skill_ids,
                )
                for emb in query_embeddings
            ])
            merged: List[Dict[str, Any]] = []
            for variant_matches in per_variant:
                merged = self._merge_matches(merged, variant_matches)
            return merged

        topic_coro = (
            self._route_by_topic(
                topic_vecs,
                candidate_skill_ids=candidate_skill_ids,
                excluded_skill_ids=excluded_skill_ids,
            )
            if self._config.ENABLE_TOPIC_ROUTING else _noop()
        )

        utterance_matches, topic_matches = await asyncio.gather(_route_utterances_all(), topic_coro)

        # Merge topic + utterance results (union by skill_id, keep higher confidence)
        similarity_matches = self._merge_matches(topic_matches, utterance_matches)

        top_confidence = max((m["confidence"] for m in similarity_matches), default=0.0)

        # ── Strong similarity → trust it, skip the LLM classifier ───────────
        # A single confident match fast-paths in intent_check; multiple matches
        # (multi-intent) go straight to the reasoner, which disambiguates over
        # the shortlist.
        if similarity_matches and top_confidence >= self._config.ADJUDICATION_CONFIDENCE:
            total_time = time.time() - start
            logger.info(
                f"Router (similarity): {len(similarity_matches)} skill(s) in {total_time*1000:.1f}ms: "
                f"{[(m['skill_name'], round(m['confidence'], 3)) for m in similarity_matches]}"
            )
            return similarity_matches

        # ── Weak similarity → adjudicate with the LLM and MERGE ─────────────
        # Similarity is strong at TOPIC and blind to OPERATION. "Open a People
        # Ops case to investigate my missing overtime pay" embeds mostly as
        # payroll nouns, so a READ-ONLY knowledge skill can outrank the
        # case-filing skill on the very same topic — explain / open / update /
        # cancel share nearly identical vocabulary. Below the band we stop
        # treating a weak cosine hit as the final semantic decision: the LLM
        # reads the skill DESCRIPTIONS, and its matches are MERGED IN rather than
        # replacing the similarity candidates (a weak topic hit may still be the
        # right skill), so the reasoner adjudicates over both. Merged results are
        # tagged source="llm_adjudicated" so fast-pathing can refuse the
        # weakest-signal turns.
        if similarity_matches and available_skills and self._config.ENABLE_LLM_FALLBACK:
            llm_matches = await self._route_by_llm(question, available_skills)
            for m in llm_matches:
                m["source"] = "llm_adjudicated"
            merged = self._merge_matches(similarity_matches, llm_matches)
            total_time = time.time() - start
            _top_changed = bool(merged) and merged[0]["skill_id"] != similarity_matches[0]["skill_id"]
            logger.info(
                f"Router (adjudicated, top_similarity={top_confidence:.3f}, "
                f"top_changed={_top_changed}): {len(merged)} skill(s) in {total_time*1000:.1f}ms: "
                f"{[(m['skill_name'], round(m['confidence'], 3), m.get('source')) for m in merged]}"
            )
            emit_metric("RouterAdjudicationFired", 1, unit="Count")
            if _top_changed:
                emit_metric("RouterAdjudicationChangedTop", 1, unit="Count")
            return merged

        # Weak similarity but adjudication unavailable (disabled, or no cached
        # skills to prompt with) — return what we have rather than dropping the
        # only candidates found.
        if similarity_matches:
            total_time = time.time() - start
            logger.info(
                f"Router (similarity, weak top={top_confidence:.3f}, LLM fallback disabled): "
                f"{len(similarity_matches)} skill(s) in {total_time*1000:.1f}ms: "
                f"{[(m['skill_name'], round(m['confidence'], 3)) for m in similarity_matches]}"
            )
            return similarity_matches

        # ── LLM rescue — similarity found nothing at all ────────────────────
        if available_skills and self._config.ENABLE_LLM_FALLBACK:
            llm_matches = await self._route_by_llm(question, available_skills)
            total_time = time.time() - start
            logger.info(
                f"Router (LLM fallback): {len(llm_matches)} skill(s) in {total_time*1000:.1f}ms: "
                f"{[(m['skill_name'], round(m['confidence'], 2)) for m in llm_matches]}"
            )
            return llm_matches

        # Nothing matched and LLM fallback disabled.
        total_time = time.time() - start
        logger.info(
            f"Router (no match): 0 skill(s) in {total_time*1000:.1f}ms"
        )
        return []

    @staticmethod
    def _merge_matches(
        prior: List[Dict[str, Any]],
        llm: List[Dict[str, Any]],
    ) -> List[Dict[str, Any]]:
        """Merge prior (embedding/utterance) matches with LLM matches.

        Deduplicates by skill_id, keeping the higher confidence for any
        skill found by both sources.  Returns a list sorted by confidence DESC.

        Dedup is by skill_id, which is the whole of skill identity here: a
        clone is an independent skill with its own lifecycle, not a version of
        its source, so two clone-family members are two separate candidates and
        both belong in the shortlist.
        """
        by_id: Dict[str, Dict[str, Any]] = {}
        for m in prior:
            sid = m["skill_id"]
            if sid not in by_id or m["confidence"] > by_id[sid]["confidence"]:
                by_id[sid] = m
        for m in llm:
            sid = m["skill_id"]
            if sid not in by_id or m["confidence"] > by_id[sid]["confidence"]:
                by_id[sid] = m
        return sorted(by_id.values(), key=lambda x: x["confidence"], reverse=True)

