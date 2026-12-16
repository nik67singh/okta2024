"""
Intent Check Node - Fast-path vs Reasoner-path decision gate.

Uses the existing SkillRouter's utterance/embedding matching to classify user
intent, then decides:

  1. FAST PATH  — High-confidence single skill match → direct skill execution
  2. REASONER   — Ambiguous / multi-step / low confidence → engage Reasoner loop
  3. FALLBACK   — Nothing matched at all → generic fallback

Fast-path criteria (all must be true):
  - Top utterance/embedding similarity ≥ UTTERANCE_HIGH_CONFIDENCE (0.82)
  - Only 1 skill matched

If multiple skills matched, or sub_questions were provided by followup_check,
the Reasoner gets the shortlisted skills and decides which to call.

Injected: SkillRegistry, SkillRouter
"""
import asyncio
import os
import random
import re
from observability import get_logger, ensure_request_context, emit_metric
import time
from typing import Optional
from langgraph.runtime import Runtime
from agent_core.core.errors import AgentError, ErrorCode
from agent_core.core.prompt_config import PromptConfig
from agent_core.graph.state import AgentState, UserContext
from agent_core.utils.env import env_bool
from agent_core.services.skills.registry import SkillRegistry
from agent_core.services.skills.router import SkillRouter
from agent_core.services.status import push_thinking_step

logger = get_logger(__name__)


class PinnedScopeError(AgentError):
    """The requested skill and category pin scope cannot be routed."""

    def __init__(self, message: str, **context: object) -> None:
        super().__init__(
            message,
            error_code=ErrorCode.PINNED_SCOPE_INVALID,
            context=context,
        )


async def _resolve_pinned_scope(
    registry: SkillRegistry,
    pinned_skill_ids: list[str],
    pinned_category_ids: list[str],
) -> tuple[list[dict], Optional[list[str]]]:
    """Resolve request pins into router metadata and an exact SQL scope."""
    if pinned_skill_ids:
        # Explicit skill pins retain the existing draft-skill behavior.
        available_skills = await registry.get_skills_by_ids(pinned_skill_ids)
        if pinned_category_ids:
            resolved_skill_ids = {
                str(skill["skill_id"]) for skill in available_skills
            }
            resolved_category_ids = {
                str(skill["category_id"])
                for skill in available_skills
                if skill.get("category_id")
            }
            if (
                resolved_skill_ids != set(pinned_skill_ids)
                or resolved_category_ids != set(pinned_category_ids)
            ):
                raise PinnedScopeError(
                    "Pinned skill IDs and category IDs do not match: every pinned "
                    "skill must belong to a pinned category, and every pinned "
                    "category must contain a pinned skill.",
                    requested_skill_ids=sorted(set(pinned_skill_ids)),
                    resolved_skill_ids=sorted(resolved_skill_ids),
                    requested_category_ids=sorted(set(pinned_category_ids)),
                    resolved_category_ids=sorted(resolved_category_ids),
                )
    elif pinned_category_ids:
        # The router view admits active skills only, even if a category has drafts.
        available_skills = await registry.get_active_skills_by_category_ids(
            pinned_category_ids
        )
        if not available_skills:
            raise PinnedScopeError(
                "Pinned category has no active skills available. Choose a category "
                "with an active skill or remove the category pin.",
                requested_category_ids=sorted(set(pinned_category_ids)),
            )
    else:
        return await registry.get_enabled_skills(), None

    candidate_skill_ids = list(
        dict.fromkeys(str(skill["skill_id"]) for skill in available_skills)
    )
    logger.info(
        "Pinned routing scope resolved",
        pinned_skill_count=len(pinned_skill_ids),
        pinned_category_count=len(pinned_category_ids),
        candidate_count=len(candidate_skill_ids),
    )
    return available_skills, candidate_skill_ids


def _skill_is_in_scope(
    skill: dict,
    candidate_skill_ids: Optional[list[str]],
) -> bool:
    """Return whether a prior skill may be reused within the current pin scope."""
    skill_id = skill.get("skill_id")
    if not skill_id:
        return False
    return candidate_skill_ids is None or str(skill_id) in candidate_skill_ids


# Randomized variants for pure-filler status labels. Semantic-carrying strings
# (parameterized f-strings with skill/domain names) stay inline where they are.
_RETRY_PREVIOUS_SKILL_VARIANTS = [
    "No better match found — retrying previous skill with the user's clarification",
    "Sticking with the previous skill and factoring in your clarification...",
    "Continuing with the same skill using your latest input...",
    "Best match is still the previous skill — trying again with new context...",
    "Refining the previous skill run with your clarification...",
    "Same skill, updated input — retrying...",
    "Reusing the earlier skill with your new details...",
    "Applying your clarification to the previous attempt...",
    "Rerunning the previous skill with the extra context...",
    "Feeding your clarification back into the same skill...",
]

_NO_COVERAGE_VARIANTS = [
    "I don't have specific coverage for this — I'll do my best to help.",
    "No dedicated skill for this one — I'll try my best anyway.",
    "Nothing specific matches — let me see what I can do.",
    "I don't have a purpose-built skill here — I'll improvise.",
    "No exact match — doing my best with what I have.",
    "There's no direct coverage for this — let me try a general approach.",
    "No specialized skill lined up — I'll still try to help.",
    "Nothing perfectly matches — attempting a best-effort answer.",
    "Off the beaten path — I'll do what I can.",
    "No exact skill for this — I'll give it my best shot.",
]

_MULTI_TOPIC_GENERIC_VARIANTS = [
    "Your question covers a few topics — I'll evaluate all relevant skills and combine the results.",
    "Looks like this spans a few areas — I'll check each and pull it together.",
    "Multiple topics detected — I'll gather answers from each and combine.",
    "This one touches several things — let me check them all and blend the results.",
    "Cross-topic question — I'll consult every relevant skill and stitch a reply.",
    "Several areas at play here — assembling answers from each.",
    "A multi-part query — I'll work through each part and combine.",
    "Question spans a few domains — I'll cover each and merge the findings.",
    "Broad question — let me check each relevant area separately.",
    "Multiple facets here — collecting answers and pulling them together.",
]

# Fields each consumer actually reads from admitted_skills entries.
# skill_type rides along because reasoner_think needs a HITL "can-gate" signal
# at fan-out time: only skills that run the model loop (action / hybrid) can
# pause for approval or ask_user; pure `rag` skills route straight to retrieval
# and never gate. It also shapes each skill's reasoner tool ("a2a" → single-query
# tool; anything else → local query tool). Other fields stay routing-phase-only.
_ADMITTED_FIELDS = ("skill_id", "skill_name", "skill_description", "category_name", "skill_type")


def _slim_skills(skills: list[dict]) -> list[dict]:
    """Strip skill dicts to only the fields downstream nodes consume."""
    return [{k: s.get(k, "") for k in _ADMITTED_FIELDS} for s in skills]


def _shortlist(matches: list[dict], available_skills: list[dict]) -> list[dict]:
    """Admitted-skills shortlist for the reasoner, built from the matches.

    Router matches carry every _ADMITTED_FIELDS value, so the shortlist is taken
    from the match itself and `available_skills` only fills gaps. Intersecting
    the two instead would drop any skill the live search returned but the 300s
    get_enabled_skills cache has not picked up yet — the reasoner would then be
    unable to select a skill the router had just matched.
    """
    by_id = {str(s["skill_id"]): s for s in available_skills}
    shortlisted = []
    for m in matches:
        meta = by_id.get(str(m["skill_id"]), {})
        shortlisted.append({
            k: (m.get(k) or meta.get(k) or "") for k in _ADMITTED_FIELDS
        })
    return shortlisted


def _full_selection(shortlisted: list[dict], available_skills: list[dict]) -> list[dict]:
    """Every skill for REASONER_FULL_SKILL_SELECTION: live matches first, then the cache.

    Starts from the match-derived shortlist so a skill the live search returned
    but the 300s cache has not picked up yet is still admitted.
    """
    seen = {str(s["skill_id"]) for s in shortlisted}
    return shortlisted + [
        s for s in _slim_skills(available_skills) if str(s["skill_id"]) not in seen
    ]


# When enabled, the reasoner receives ALL active skills (not just the router
# shortlist) so it can discover relevant skills that embeddings/LLM routing
# missed.  Set to "1" to activate, "0" (default) to use shortlisted skills only.
_REASONER_FULL_SKILL_SELECTION = env_bool("REASONER_FULL_SKILL_SELECTION", False)

# Multi-intent signal patterns — suppress fast path for queries that likely
# span multiple domains (reuses the same heuristic from followup_check).
_MULTI_INTENT_SIGNALS = re.compile(
    r"\b(?:and also|as well as|additionally|along with|also need|plus)\b",
    re.IGNORECASE,
)


class IntentCheckNode:
    def __init__(self, registry: SkillRegistry, router: SkillRouter):
        self.registry = registry
        self.router = router
        # Read thresholds from the centralized RouterConfig (router.py)
        cfg = router._config
        self._fast_path_confidence = cfg.FAST_PATH_CONFIDENCE
        self._fast_path_gap = cfg.FAST_PATH_GAP
        # Topic matches are symmetric/high-precision, so they clear the fast path
        # at a lower cosine than utterance matches (short topic phrases score
        # lower than close utterance paraphrases).
        self._topic_fast_path_confidence = cfg.TOPIC_FAST_PATH_CONFIDENCE

    async def __call__(self, state: AgentState, runtime: Optional[Runtime[UserContext]] = None) -> dict:
        logger.debug("IntentCheckNode started")
        ensure_request_context(state)
        agent_name = state.get("agent_name")
        _routing_start = time.time()
        # Use resolved_request (the follow-up resolver's faithful rewrite, and the
        # merged clarification reply from human_input) when present; else the raw question.
        routing_query = state.get("resolved_request") or state["question"]

        # 1. Fetch lightweight skill list from DB. Feeds the LLM classifier's
        # prompt and admitted_skills — NOT a filter over similarity results.
        # Re-filtering against this list used to drop any skill activated within
        # get_enabled_skills' 300s cache TTL.
        pinned_skill_ids = state.get("_pinned_skill_ids") or []
        pinned_category_ids = state.get("_pinned_category_ids") or []
        available_skills, candidate_skill_ids = await _resolve_pinned_scope(
            self.registry,
            pinned_skill_ids,
            pinned_category_ids,
        )

        # Exclusions go into the search itself so they never consume a result
        # slot; still applied here so the LLM classifier is not offered a skill
        # the user just rejected.
        dissat_ctx = state.get("dissatisfaction_context") or {}
        excluded_ids = set(str(x) for x in (dissat_ctx.get("excluded_skill_ids") or []))
        previous_skill = state.get("previous_skill") or (state.get("previous_skills") or [{}])[0] or {}
        if excluded_ids:
            available_skills = [
                s for s in available_skills if str(s["skill_id"]) not in excluded_ids]
            logger.debug(f"Excluded skills from routing: {excluded_ids}")

        logger.debug(
            f"Available skills: {[s['skill_name'] for s in available_skills]}")

        # 2. Handle sub-questions from followup_check (multi-intent split)
        sub_questions = state.get("sub_questions") or []
        if len(sub_questions) > 1:
            return await self._route_sub_questions(
                sub_questions, available_skills, _routing_start,
                excluded_ids, previous_skill, candidate_skill_ids,
                excluded_skill_ids=sorted(excluded_ids) or None,
            )

        # Use single sub-question as routing query if provided
        if len(sub_questions) == 1:
            routing_query = sub_questions[0]

        # 3. Route the user's question (returns ranked list).
        # For a follow-up, routing_query is the generated standalone query; also
        # search the original user message so a weak rewrite can't drop a good
        # topic/utterance match. Additive only when a generated query exists and
        # there are no sub-questions (sub-questions are already self-contained).
        _additional_queries = None
        _aug = state.get("augmented_question")
        _orig = state.get("question")
        if (
            isinstance(_aug, str) and _aug
            and not sub_questions
            and isinstance(_orig, str) and _orig
            and _orig != routing_query
        ):
            _additional_queries = [_orig]
        router_results = await self.router.route(
            routing_query, available_skills,
            additional_queries=_additional_queries,
            candidate_skill_ids=candidate_skill_ids,
            excluded_skill_ids=sorted(excluded_ids) or None,
        )

        # Push thinking steps to UI
        if not router_results:
            # If we're rerouting from dissatisfaction and no alternate skill matched,
            # fall back to retrying the previous skill with the augmented query.
            if excluded_ids and _skill_is_in_scope(
                previous_skill,
                candidate_skill_ids,
            ):
                logger.info(
                    "Reroute found no alternate skill — falling back to previous skill")
                push_thinking_step(
                    "intent_check", random.choice(_RETRY_PREVIOUS_SKILL_VARIANTS))
                _routing_latency = round((time.time() - _routing_start) * 1000)
                emit_metric("IntentRoutingLatency", _routing_latency, unit="Milliseconds", dimensions={
                            "routing_path": "dissatisfaction_retry_fallback"})
                emit_metric("FallbackRouting", 1, unit="Count", dimensions={"routing_path": "dissatisfaction_retry_fallback"})
                return {
                    "router_result": {
                        "skill_id": previous_skill["skill_id"],
                        "skill_name": previous_skill.get("skill_name", ""),
                        "category_name": previous_skill.get("category_name", ""),
                        "admitted_skills": _slim_skills(available_skills),
                    },
                    "is_fast_path": True,
                    "reasoning_steps": [],
                    "near_miss_skills": [],
                }

            _routing_latency = round((time.time() - _routing_start) * 1000)
            logger.info("Routing decision",
                        event_type="routing_decision",
                        routing_path="fallback",
                        domain="unknown",
                        confidence_score=0.0,
                        matched_skills=[],
                        is_fast_path=False,
                        latency_ms=_routing_latency,
                        )
            emit_metric("IntentRoutingLatency", _routing_latency,
                        unit="Milliseconds", dimensions={"routing_path": "fallback"})
            emit_metric("FallbackRouting", 1, unit="Count", dimensions={"routing_path": "fallback"})
            logger.info("No skill matched — routing to fallback")
            push_thinking_step(
                "intent_check", random.choice(_NO_COVERAGE_VARIANTS))
            return {

                "router_result": None,
                "is_fast_path": False,
                "reasoning_steps": [],
                "near_miss_skills": [],
            }

        # 4. Evaluate: fast path / reasoner?
        top_match = router_results[0]
        top_confidence = top_match.get("confidence", 0.0)
        second_confidence = router_results[1].get(
            "confidence", 0.0) if len(router_results) > 1 else 0.0
        gap = top_confidence - second_confidence

        # Fast path ONLY when there's exactly 1 match with high confidence
        # AND the query doesn't look like a multi-domain question.
        # If 2+ skills matched, always engage the reasoner — even if the gap is
        # large. A large gap means the first skill is MORE relevant, not that the
        # second skill is IRRELEVANT (multi-intent queries like "VPN issue + hotel
        # limit" legitimately need both skills).
        _looks_multi_intent = (
            _MULTI_INTENT_SIGNALS.search(routing_query)
            or routing_query.count("?") >= 2
        )
        # Gated by ENABLE_INTENT_FAST_PATH (independent of the followup-reuse
        # fast-path in followup_check). When False, single-skill matches still
        # fall through to the reasoner so prior-turn context can influence
        # skill selection.
        # A confident topic match uses the (lower) topic fast-path threshold;
        # other sources (utterance/llm) keep the stricter utterance threshold.
        top_source = top_match.get("source", "")
        _fast_path_threshold = (
            self._topic_fast_path_confidence
            if top_source == "topic"
            else self._fast_path_confidence
        )
        is_fast_path = (
            PromptConfig.ENABLE_INTENT_FAST_PATH
            and len(router_results) == 1
            and top_confidence >= _fast_path_threshold
            and not _looks_multi_intent
        )

        if is_fast_path:
            _routing_latency = round((time.time() - _routing_start) * 1000)
            top_domain = top_match.get("category_name") or top_match["skill_name"]
            logger.info("Routing decision",
                        event_type="routing_decision",
                        domain=top_domain,
                        confidence_score=round(top_confidence, 4),
                        matched_skills=[{"skill_name": m["skill_name"], "confidence": round(
                            m["confidence"], 4)} for m in router_results],
                        is_fast_path=True,
                        routing_path="fast_path",
                        latency_ms=_routing_latency,
                        )
            emit_metric("IntentRoutingLatency", _routing_latency,
                        unit="Milliseconds", dimensions={"routing_path": "fast_path"})
            logger.info(
                f"FAST PATH: {top_match['skill_name']} "
                f"(confidence={top_confidence:.3f}, gap={gap:.3f})"
            )
            skill_name = top_match['skill_name']
            domain_suffix = f" ({top_domain} domain)" if top_domain != skill_name else ""
            push_thinking_step(
                "intent_check",
                f"I should consult the {skill_name}{domain_suffix} skill to get the best answer for this."
            )
            return {
                "router_result": {
                    "skill_id": top_match["skill_id"],
                    "skill_name": top_match["skill_name"],
                    "category_name": top_match.get("category_name", ""),
                    "admitted_skills": _slim_skills(available_skills),
                },
                "is_fast_path": True,
                "reasoning_steps": [],
                "near_miss_skills": [],
                "_domains_routed": [top_domain],
            }
        else:
            domain_to_skills = {}
            for m in router_results:
                domain = m.get("category_name") or m["skill_name"]
                domain_to_skills.setdefault(domain, []).append(m["skill_name"])

            match_summary = ", ".join(
                f"{', '.join(dict.fromkeys(skills))} from the {domain} domain"
                for domain, skills in domain_to_skills.items()
            )
            _routing_latency = round((time.time() - _routing_start) * 1000)
            logger.info("Routing decision",
                        event_type="routing_decision",
                        domain=top_match.get(
                            "category_name", top_match["skill_name"]),
                        confidence_score=round(top_confidence, 4),
                        matched_skills=[{"skill_name": m["skill_name"], "confidence": round(
                            m["confidence"], 4)} for m in router_results],
                        is_fast_path=False,
                        routing_path="reasoner",
                        latency_ms=_routing_latency,
                        )
            emit_metric("IntentRoutingLatency", _routing_latency,
                        unit="Milliseconds", dimensions={"routing_path": "reasoner"})
            logger.info(
                f"REASONER PATH: ambiguous/complex — {len(router_results)} matches: {match_summary}"
            )
            if _REASONER_FULL_SKILL_SELECTION:
                push_thinking_step(
                    "intent_check",
                    random.choice(_MULTI_TOPIC_GENERIC_VARIANTS),
                )
            else:
                push_thinking_step(
                    "intent_check",
                    f"Your question covers a few topics — I'll look into each area ({', '.join(domain_to_skills.keys())}) and combine the results.",
                )

            shortlisted_skills = _shortlist(router_results, available_skills)

            # When full-skill selection is on, let the reasoner see every
            # active skill so it can pick up intents the router missed.
            reasoner_skills = _full_selection(shortlisted_skills, available_skills) if _REASONER_FULL_SKILL_SELECTION else shortlisted_skills
            if _REASONER_FULL_SKILL_SELECTION:
                logger.info(
                    f"REASONER_FULL_SKILL_SELECTION active: passing {len(reasoner_skills)} skills "
                    f"(shortlist had {len(shortlisted_skills)})"
                )

            near_misses = [
                {
                    "skill_name": m["skill_name"],
                    "confidence": round(m["confidence"], 2),
                    "source": m.get("source", "unknown"),
                }
                for m in router_results
            ]
            routed_domains = list(dict.fromkeys(
                m.get("category_name", m["skill_name"]) for m in router_results
            ))
            return {
                "router_result": {
                    "skill_id": top_match["skill_id"],
                    "skill_name": top_match["skill_name"],
                    "category_name": top_match.get("category_name", ""),
                    "admitted_skills": reasoner_skills,
                },
                "is_fast_path": False,
                "reasoning_steps": [],
                "near_miss_skills": near_misses,
                "_domains_routed": routed_domains,
            }

    async def _route_sub_questions(
        self,
        sub_questions: list[str],
        available_skills: list[dict],
        _routing_start: float,
        excluded_ids: set,
        previous_skill: dict,
        candidate_skill_ids: Optional[list[str]],
        excluded_skill_ids: Optional[list[str]] = None,
    ) -> dict:
        """Route each sub-question independently and aggregate results.

        All sub-questions are routed in parallel. If they all collapse to a
        single skill with high confidence the Reasoner is skipped (fast path).
        Otherwise, ambiguous/multi-skill results go to the Reasoner.
        """
        all_matches: dict[str, dict] = {}  # skill_id → best match dict

        # Route all sub-questions in parallel to eliminate serial LLM latency.
        all_results = await asyncio.gather(
            *(
                self.router.route(
                    sub_q,
                    available_skills,
                    candidate_skill_ids=candidate_skill_ids,
                    excluded_skill_ids=excluded_skill_ids,
                )
                for sub_q in sub_questions
            )
        )
        for results in all_results:
            for m in results:
                sid = m["skill_id"]
                if sid not in all_matches or m["confidence"] > all_matches[sid]["confidence"]:
                    all_matches[sid] = m

        aggregated = sorted(all_matches.values(), key=lambda x: x["confidence"], reverse=True)

        if not aggregated:
            # No skills matched any sub-question — check dissatisfaction fallback
            if excluded_ids and _skill_is_in_scope(
                previous_skill,
                candidate_skill_ids,
            ):
                logger.info("Sub-question routing: no match after exclusions — falling back to previous skill")
                push_thinking_step(
                    "intent_check", random.choice(_RETRY_PREVIOUS_SKILL_VARIANTS))
                _routing_latency = round((time.time() - _routing_start) * 1000)
                emit_metric("IntentRoutingLatency", _routing_latency, unit="Milliseconds",
                            dimensions={"routing_path": "sub_questions_fallback"})
                return {
                    "router_result": {
                        "skill_id": previous_skill["skill_id"],
                        "skill_name": previous_skill.get("skill_name", ""),
                        "admitted_skills": _slim_skills(available_skills),
                    },
                    "is_fast_path": True,
                    "reasoning_steps": [],
                    "near_miss_skills": [],
                }

            _routing_latency = round((time.time() - _routing_start) * 1000)
            logger.info("Sub-question routing: no skills matched any sub-question")
            emit_metric("IntentRoutingLatency", _routing_latency, unit="Milliseconds",
                        dimensions={"routing_path": "sub_questions_fallback"})
            emit_metric("FallbackRouting", 1, unit="Count", dimensions={"routing_path": "sub_questions_fallback"})
            push_thinking_step(
                "intent_check", random.choice(_NO_COVERAGE_VARIANTS))
            return {
                "router_result": None,
                "is_fast_path": False,
                "reasoning_steps": [],
                "near_miss_skills": [],
            }

        top_match = aggregated[0]

        # If all sub-questions collapsed to a single skill with high confidence,
        # skip the Reasoner and load that skill directly (fast path).
        # This prevents the Reasoner from spawning duplicate parallel branches
        # for the same skill. Suppressed when REASONER_FULL_SKILL_SELECTION is
        # active so that sub-question routing never exits via this fast-path
        # when the flag is on.
        if not _REASONER_FULL_SKILL_SELECTION and len(aggregated) == 1 and top_match.get("confidence", 0.0) >= self._fast_path_confidence:
            _routing_latency = round((time.time() - _routing_start) * 1000)
            top_domain = top_match.get("category_name") or top_match["skill_name"]
            logger.info("Routing decision",
                        event_type="routing_decision",
                        routing_path="sub_questions_fast_path",
                        domain=top_domain,
                        confidence_score=round(top_match["confidence"], 4),
                        matched_skills=[{"skill_name": top_match["skill_name"],
                                         "confidence": round(top_match["confidence"], 4)}],
                        is_fast_path=True,
                        latency_ms=_routing_latency,
                        sub_question_count=len(sub_questions),
                        )
            emit_metric("IntentRoutingLatency", _routing_latency, unit="Milliseconds",
                        dimensions={"routing_path": "sub_questions_fast_path"})
            logger.info(
                f"SUB-QUESTION FAST PATH: all {len(sub_questions)} sub-questions → "
                f"single skill '{top_match['skill_name']}' (confidence={top_match['confidence']:.3f})"
            )
            skill_name = top_match["skill_name"]
            domain_suffix = f" ({top_domain} domain)" if top_domain != skill_name else ""
            push_thinking_step(
                "intent_check",
                f"I should consult the {skill_name}{domain_suffix} skill to get the best answer for this.",
            )
            return {
                "router_result": {
                    "skill_id": top_match["skill_id"],
                    "skill_name": top_match["skill_name"],
                    "category_name": top_match.get("category_name", ""),
                    "admitted_skills": _slim_skills(available_skills),
                },
                "is_fast_path": True,
                "reasoning_steps": [],
                "near_miss_skills": [],
                "_domains_routed": [top_domain],
            }

        domain_to_skills: dict[str, list[str]] = {}
        for m in aggregated:
            domain = m.get("category_name") or m["skill_name"]
            domain_to_skills.setdefault(domain, []).append(m["skill_name"])

        _routing_latency = round((time.time() - _routing_start) * 1000)
        logger.info("Routing decision",
                    event_type="routing_decision",
                    routing_path="sub_questions_reasoner",
                    domain=top_match.get("category_name", top_match["skill_name"]),
                    confidence_score=round(top_match["confidence"], 4),
                    matched_skills=[{"skill_name": m["skill_name"], "confidence": round(
                        m["confidence"], 4)} for m in aggregated],
                    is_fast_path=False,
                    latency_ms=_routing_latency,
                    sub_question_count=len(sub_questions),
                    )
        emit_metric("IntentRoutingLatency", _routing_latency, unit="Milliseconds",
                    dimensions={"routing_path": "sub_questions_reasoner"})
        logger.info(
            f"SUB-QUESTION REASONER: {len(sub_questions)} sub-questions → "
            f"{len(aggregated)} unique skills: {', '.join(domain_to_skills.keys())}"
        )
        if _REASONER_FULL_SKILL_SELECTION:
            push_thinking_step(
                "intent_check",
                "Your question covers a few topics — I'll evaluate all relevant skills and combine the results.",
            )
        else:
            push_thinking_step(
                "intent_check",
                f"Your question covers a few topics — I'll look into each area ({', '.join(domain_to_skills.keys())}) and combine the results.",
            )

        shortlisted_skills = _shortlist(aggregated, available_skills)

        reasoner_skills = _full_selection(shortlisted_skills, available_skills) if _REASONER_FULL_SKILL_SELECTION else shortlisted_skills
        if _REASONER_FULL_SKILL_SELECTION:
            logger.info(
                f"REASONER_FULL_SKILL_SELECTION active (sub-questions): passing {len(reasoner_skills)} skills "
                f"(shortlist had {len(shortlisted_skills)})"
            )

        near_misses = [
            {
                "skill_name": m["skill_name"],
                "confidence": round(m["confidence"], 2),
                "source": m.get("source", "unknown"),
            }
            for m in aggregated
        ]
        routed_domains = list(dict.fromkeys(
            m.get("category_name", m["skill_name"]) for m in aggregated
        ))
        return {
            "router_result": {
                "skill_id": top_match["skill_id"],
                "skill_name": top_match["skill_name"],
                "category_name": top_match.get("category_name", ""),
                "admitted_skills": reasoner_skills,
            },
            "is_fast_path": False,
            "reasoning_steps": [],
            "near_miss_skills": near_misses,
            "_domains_routed": routed_domains,
        }
