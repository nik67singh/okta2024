"""
Topic Classifier - LLM-based semantic classification of user questions
against per-skill blocked topics and escalation rules.

Replaces the regex-based ``_detect_blocked_topic`` matcher with a single
LLM call that handles paraphrasing, synonyms, and intent ("I'm being
mistreated at work" matches the topic "reporting workplace abuse" without
needing keyword overlap).

Output shape:
    {
        "category": "allowed" | "blocked" | "escalation",
        "matched_rule": <rule name>          # only when category == "escalation"
        "matched_topic": <description>       # the topic string that matched (for logging)
        "reason": <short rationale>          # for audit trail
    }

The classifier is invoked by ``LoadSkillNode``. If a skill has no blocked
topics and no escalation rules, the call is skipped entirely (no LLM cost).
"""
import html
import json
from observability import get_logger
from typing import Optional, Any
from pydantic import BaseModel, Field, StrictInt


from langchain_core.messages import SystemMessage, HumanMessage

from agent_core.core.llm import get_followup_llm
from agent_core.core.prompt_config import PromptConfig

logger = get_logger(__name__)

class TopicMatchOutput(BaseModel):
    """Which of the numbered topics match the user's current intent."""
    # reason comes first so the model writes it before committing to the numbers.
    reason: str = Field(default="", description="One sentence, at most 25 words: the user's current intent and what decided the match.")
    matched: list[StrictInt] = Field(default_factory=list, description="1-based numbers of every matching topic, or [] if none.")


class TopicClassifier:
    """LLM-backed semantic topic classifier.

    Uses the cheap/fast follow-up LLM (Haiku 4.5 by default) so classification
    adds minimal latency to the load_skill node.
    """

    def __init__(self):
        # LLM is loaded lazily on first call to avoid blocking import.
        self._llm = None

    async def _get_llm(self):
        if self._llm is None:
            self._llm = await get_followup_llm()
        return self._llm

    async def match_topics(
        self, user_messages: "str | list[str]", topics: list[str], user_meta: Optional[dict] = None,
    ) -> TopicMatchOutput:
        """Return the 1-based numbers (ascending, in ``topics`` order) of every matching topic.

        Numbers the model invents outside the list are dropped; failures produce no matches.

        ``user_messages`` is the user's side of the conversation, oldest first; the last
        item is the message being answered. A plain string is treated as a single message.
        """
        if isinstance(user_messages, str):
            user_messages = [user_messages]
        user_messages = [message.strip() for message in user_messages if message and message.strip()]
        if not user_messages or not topics:
            return TopicMatchOutput(reason="empty question or topics")
        country = (user_meta or {}).get("country")
        # Escape < and > so user text can't close the tags the system prompt relies on.
        rendered_messages = "\n".join(
            "<message n=\"{}\"{}>{}</message>".format(
                number,
                ' latest="true"' if number == len(user_messages) else "",
                html.escape(message, quote=False),
            )
            for number, message in enumerate(user_messages, start=1)
        )
        user_prompt = (
            "<topics>\n"
            + "\n".join(f"{number}. {topic}" for number, topic in enumerate(topics, start=1))
            + "\n</topics>\n\n"
            + "<employee_context>"
            + json.dumps({"country": country if isinstance(country, str) else None})
            + "</employee_context>\n\n"
            + f"<user_messages>\n{rendered_messages}\n</user_messages>"
        )
        try:
            llm = await self._get_llm()
            output = await llm.with_structured_output(TopicMatchOutput).ainvoke([
                SystemMessage(content=PromptConfig.TOPIC_MATCHER_SYSTEM_PROMPT),
                HumanMessage(content=user_prompt),
            ])
            output.matched = sorted({number for number in output.matched if 1 <= number <= len(topics)})
            return output
        except Exception as exc:
            logger.warning("Topic matcher failed; returning no matches", exc_info=True,
                           event_type="topic_matcher_error")
            return TopicMatchOutput(reason=f"matcher error: {type(exc).__name__}")

    async def classify(
        self,
        question: str,
        blocked_topics: Optional[list[str]],
        escalation_rules: Optional[list[dict]],
    ) -> dict:
        """Classify a question against per-skill policy.

        Args:
            question: the user's raw input.
            blocked_topics: list of natural-language topic descriptions that
                should refuse handling. Empty/None = no blocked topics.
            escalation_rules: list of rule dicts in the form
                ``{"name": str, "topics": [str], "tool_id": str, "injected_params": dict}``.
                Empty/None = no escalation.

        Returns:
            ``{"category": ..., "matched_rule": ..., "matched_topic": ..., "reason": ...}``.

            When both inputs are empty, returns ``{"category": "allowed", ...}``
            without invoking the LLM.
        """
        blocked_topics = list(blocked_topics or [])
        escalation_rules = list(escalation_rules or [])

        # Fast-path: nothing configured → no LLM call.
        if not blocked_topics and not escalation_rules:
            return {
                "category": "allowed",
                "matched_rule": None,
                "matched_topic": None,
                "reason": "no policy configured",
            }

        if not question or not question.strip():
            return {
                "category": "allowed",
                "matched_rule": None,
                "matched_topic": None,
                "reason": "empty question",
            }

        policy_text = self._render_policy(blocked_topics, escalation_rules)
        user_prompt = (
            f"Skill policy:\n{policy_text}\n\n"
            f"User question: {question.strip()}\n\n"
            "Classify."
        )

        try:
            llm = await self._get_llm()
            response = await llm.ainvoke([
                SystemMessage(content=PromptConfig.TOPIC_CLASSIFIER_SYSTEM_PROMPT),
                HumanMessage(content=user_prompt),
            ])
            raw = getattr(response, "content", "") or ""
            if isinstance(raw, list):  # some Bedrock responses come back as content blocks
                raw = "".join(part.get("text", "") if isinstance(part, dict) else str(part) for part in raw)
            parsed = self._parse_response(raw)
        except Exception as e:
            # On any classifier failure, fall through to allowed — never block
            # the user on a guardrail outage. Logged for monitoring.
            logger.warning(
                f"TopicClassifier failed; defaulting to 'allowed': {e}",
                exc_info=True,
                event_type="topic_classifier_error",
            )
            return {
                "category": "allowed",
                "matched_rule": None,
                "matched_topic": None,
                "reason": f"classifier error: {type(e).__name__}",
            }

        logger.info(
            "Topic classifier result",
            event_type="topic_classified",
            category=parsed.get("category"),
            matched_rule=parsed.get("matched_rule"),
            matched_topic=parsed.get("matched_topic"),
        )
        return parsed

    @staticmethod
    def _render_policy(blocked_topics: list[str], escalation_rules: list[dict]) -> str:
        """Render policy into a compact prompt section the LLM can match against."""
        sections: list[str] = []

        if blocked_topics:
            sections.append("Blocked topics (refuse to handle):")
            for t in blocked_topics:
                sections.append(f"  - {t}")

        if escalation_rules:
            sections.append("\nEscalation rules (hand off to human):")
            for rule in escalation_rules:
                name = rule.get("name") or "(unnamed)"
                topics = rule.get("topics") or []
                if not topics:
                    continue
                sections.append(f"  rule: {name}")
                for t in topics:
                    sections.append(f"    - {t}")

        return "\n".join(sections) if sections else "(no policy)"

    @staticmethod
    def _parse_response(raw: str) -> dict:
        """Parse the LLM's JSON output, tolerating optional markdown fences."""
        text = raw.strip()
        if text.startswith("```"):
            # Strip ```json ... ``` fences.
            parts = text.split("```")
            if len(parts) >= 2:
                inner = parts[1]
                if inner.lstrip().lower().startswith("json"):
                    inner = inner.split("\n", 1)[1] if "\n" in inner else ""
                text = inner.strip()

        try:
            data = json.loads(text)
        except (json.JSONDecodeError, TypeError):
            logger.warning(
                "TopicClassifier returned non-JSON output; defaulting to 'allowed'",
                raw_output=raw[:200],
            )
            return {
                "category": "allowed",
                "matched_rule": None,
                "matched_topic": None,
                "reason": "unparseable classifier output",
            }

        category = (data.get("category") or "allowed").lower()
        if category not in ("allowed", "blocked", "escalation"):
            category = "allowed"

        return {
            "category": category,
            "matched_rule": data.get("matched_rule"),
            "matched_topic": data.get("matched_topic"),
            "reason": data.get("reason") or "",
        }


def find_escalation_rule(escalation_rules: list[dict], rule_name: Optional[str]) -> Optional[dict]:
    """Return the rule dict whose ``name`` matches ``rule_name``, else None.

    Falls back to the first rule if there's only one configured and the name
    doesn't match — handles the case where the LLM picked an unnamed rule.
    """
    if not escalation_rules:
        return None
    if rule_name:
        for rule in escalation_rules:
            if rule.get("name") == rule_name:
                return rule
    if len(escalation_rules) == 1:
        return escalation_rules[0]
    return None
