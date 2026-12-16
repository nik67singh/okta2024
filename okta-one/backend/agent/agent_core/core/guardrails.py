"""
Guardrails - Input and output safety checks.

Responsibilities:
- Input guardrails (setup node): Bedrock prompt injection + profanity
- PII detection (load_skill node): Local Presidio + spaCy, per-skill policy
- Output guardrails (postprocess node): Bedrock profanity check
- Return structured result: { passed: bool, reason: str, modified_content: str }
"""
import os
from observability import get_logger, emit_metric
import asyncio
import boto3
from botocore.config import Config as BotoConfig
from botocore import exceptions as botocore_exceptions
from dataclasses import dataclass
from typing import Optional, List

logger = get_logger(__name__)


@dataclass
class GuardrailResult:
    passed: bool
    reason: Optional[str] = None
    modified_content: Optional[str] = None  # if guardrail modifies text (e.g. redacts PII)
    category: Optional[str] = None  # coarse block cause: "profanity" | "topic" | "content" (None on pass)


class GuardrailService:
    """
    Safety checks using AWS Bedrock Guardrails and local PII detection.

    Pipeline:
    - check_input(): Bedrock (prompt injection, profanity)
    - check_pii(): Local PII detection (Presidio + spaCy) — called by load_skill
    - check_output(): Bedrock (profanity only)
    """

    def __init__(self, region_name: Optional[str] = None, pii_service=None):
        self.region_name = region_name or os.getenv("AWS_REGION", "us-west-2")
        self._boto_config = BotoConfig(
            connect_timeout=3,
            read_timeout=3,
            tcp_keepalive=True,
            retries={"max_attempts": 3, "mode": "adaptive"},
        )
        self._bedrock_client = None  # lazy-init on first use
        self.pii_service = pii_service  # lazy-init on first use
        logger.info(f"GuardrailService initialized (region={self.region_name})")

    @property
    def bedrock_client(self):
        """Lazy-init Bedrock client; avoids eager boto3 creation on cold-start."""
        if self._bedrock_client is None:
            self._bedrock_client = boto3.client(
                service_name="bedrock-runtime",
                region_name=self.region_name,
                config=self._boto_config,
            )
        return self._bedrock_client

    # ── Core sync call (runs in thread) ────────────────────────────────────
    def _apply_sync(
        self,
        text: str,
        source: str,
        guardrail_id: Optional[str] = None,
        guardrail_version: Optional[str] = None,
    ) -> GuardrailResult:
        """
        Call Bedrock apply_guardrail synchronously.
        Returns GuardrailResult.
        """
        gid = guardrail_id or os.getenv("GUARDRAIL_IDENTIFIER")
        gver = guardrail_version or os.getenv("GUARDRAIL_VERSION")

        if not gid or not gver:
            logger.info("No guardrail config — passing through")
            return GuardrailResult(passed=True)

        try:
            response = self.bedrock_client.apply_guardrail(
                guardrailIdentifier=gid,
                guardrailVersion=gver,
                source=source,
                content=[{"text": {"text": text}}],
            )

            action = response.get("action", "NONE")
            if action == "GUARDRAIL_INTERVENED":
                reason = response.get("actionReason", "Content blocked by guardrail")
                outputs = response.get("outputs", [])
                modified = outputs[0]["text"] if outputs and "text" in outputs[0] else None

                # Determine whether this is a hard BLOCK (content/word/topic policy) or a
                # PII mask (sensitive info policy rewrites the text in-place).
                # Bedrock returns a non-empty output for both cases, so we must inspect
                # the assessments to distinguish them — content policy filters with
                # action=="BLOCKED" mean a hard block, not a masking pass-through.
                assessments = response.get("assessments", [])
                content_blocked = any(
                    f.get("action") == "BLOCKED"
                    for a in assessments
                    for f in a.get("contentPolicy", {}).get("filters", [])
                )
                topic_blocked = any(
                    t.get("action") == "BLOCKED"
                    for a in assessments
                    for t in a.get("topicPolicy", {}).get("topics", [])
                )
                word_blocked = any(
                    w.get("action") == "BLOCKED"
                    for a in assessments
                    for w in (
                        a.get("wordPolicy", {}).get("customWords", [])
                        + a.get("wordPolicy", {}).get("managedWordLists", [])
                    )
                )

                if content_blocked or topic_blocked or word_blocked:
                    # Hard block from a content/topic/word filter — never pass through.
                    # Category drives the user-facing explanation. Kept coarse (no
                    # specific policy/topic name) so the message can't be used to
                    # reverse-engineer the guardrail.
                    if word_blocked:
                        category = "profanity"
                    elif topic_blocked:
                        category = "topic"
                    else:
                        category = "content"
                    logger.warning(f"Guardrail blocked ({source}): {reason} [category={category}]")
                    return GuardrailResult(passed=False, reason=reason, category=category)

                # Sensitive info masking: Bedrock rewrote the text in-place (e.g. {NAME}).
                # Treat as pass with the sanitised content substituted for the original.
                if modified and modified.strip():
                    logger.info(f"Guardrail masked content ({source}): {reason}")
                    return GuardrailResult(passed=True, reason=reason, modified_content=modified)

                # Intervention with no usable output — hard block.
                logger.warning(f"Guardrail blocked ({source}): {reason}")
                return GuardrailResult(passed=False, reason=reason)

            return GuardrailResult(passed=True)

        except (
            botocore_exceptions.ConnectTimeoutError,
            botocore_exceptions.ReadTimeoutError,
            botocore_exceptions.EndpointConnectionError,
        ) as e:
            emit_metric("GuardrailError", 1, unit="Count", dimensions={"source": source, "error_class": type(e).__name__, "reason": "bedrock_unreachable"})
            # Fail open — don't block the user because guardrails are down
            return GuardrailResult(passed=True)
        except Exception as e:
            emit_metric("GuardrailError", 1, unit="Count", dimensions={"source": source, "error_class": type(e).__name__, "reason": "unexpected_error"})
            return GuardrailResult(passed=True)

    # ── PII detection (local) ─────────────────────────────────────────────

    def _get_pii_service(self):
        """Lazy-init PII service on first use (avoids loading spaCy model at startup)."""
        if self.pii_service is None:
            from agent_core.core.pii import PIIService
            logger.info("Initializing PII service (loading spaCy model...)")
            self.pii_service = PIIService()
        return self.pii_service

    async def check_pii(
        self,
        text: str,
        policy: str = "allow",
        entities: Optional[List[str]] = None,
    ) -> GuardrailResult:
        """
        Local PII detection and masking using Presidio.

        Args:
            text: Text to check
            policy: "allow" (pass through), "mask-and-log" (anonymize), "block" (reject)
            entities: Entity types to detect (None = all supported types)

        Returns:
            GuardrailResult with PII detection results
        """
        if policy == "allow":
            return GuardrailResult(passed=True)

        pii_service = self._get_pii_service()
        result = await asyncio.to_thread(
            pii_service.check_and_anonymize,
            text,
            entities,
        )

        if not result.has_pii:
            return GuardrailResult(passed=True)

        if policy == "block":
            logger.warning(f"PII detected — blocking per policy (entities: {result.entities_detected})")
            return GuardrailResult(
                passed=False,
                reason="PII detected in content",
            )

        if policy == "mask-and-log":
            logger.info(f"PII detected — masking per policy (entities: {result.entities_detected})")
            return GuardrailResult(
                passed=True,
                reason="PII masked",
                modified_content=result.anonymized_text,
            )

        return GuardrailResult(passed=True)

    # ── Public async API ──────────────────────────────────────────────────

    async def check_input(
        self, text: str, user_id: str, context: Optional[str] = None
    ) -> GuardrailResult:
        """
        Run input safety checks before processing.

        Runs Bedrock guardrails (prompt injection, profanity) on the input.
        PII detection is handled separately in load_skill (per-skill policy).

        Args:
            text: The current user message (what we're guarding).
            user_id: User identifier.
            context: Optional recent-question transcript
                ("question 1: ...\\nquestion 2: ...") wrapping ``text``. When
                provided, this wrapped block is what Bedrock evaluates, so the
                prompt-attack filter judges short imperatives (e.g. "create it")
                alongside the prior question instead of in isolation. The
                pass/block verdict still applies to the turn; any PII masking of
                the wrapped transcript is discarded here (the isolated message
                can't be reconstructed from a masked blob — input PII is masked
                per-skill in load_skill).

        Returns:
            GuardrailResult with check results
        """
        guard_text = context or text
        logger.info(f"Running input guardrail for user={user_id} ({len(text)} chars)")

        bedrock_result = await asyncio.to_thread(self._apply_sync, guard_text, "INPUT")
        # When a wrapped transcript was guarded, a mask intervention rewrote the
        # whole blob (not the isolated current message), so it can't be mapped
        # back onto ``question``. Use the call for its pass/block verdict only.
        if context:
            bedrock_result.modified_content = None
        return bedrock_result

    async def check_output(self, text: str) -> GuardrailResult:
        """
        Run output safety checks before returning to user.

        Runs Bedrock guardrails (profanity, content policy) on the output.
        PII detection is handled at input time (in load_skill node).

        Args:
            text: Output text to check

        Returns:
            GuardrailResult with check results
        """
        logger.info(f"Running output guardrail ({len(text)} chars)")

        bedrock_result = await asyncio.to_thread(self._apply_sync, text, "OUTPUT")
        return bedrock_result
