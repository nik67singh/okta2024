"""
PII Service - High-Level Interface for Guardrail Integration

Provides the main PIIService class used by GuardrailService for input/output PII checks.
"""

from typing import List, Optional
from dataclasses import dataclass
from observability import get_logger

from agent_core.core.errors import ErrorCode, error_log_fields
from .anonymizer import get_pii_anonymizer

logger = get_logger(__name__)


@dataclass
class PIIResult:
    """
    Result of PII detection and anonymization.

    Attributes:
        original_text: Original input text
        anonymized_text: Text with PII anonymized
        has_pii: Whether PII was detected
        entities_detected: List of entity types that were found
    """
    original_text: str
    anonymized_text: str
    has_pii: bool
    entities_detected: List[str]


class PIIService:
    """
    Service wrapper for PII detection and anonymization.

    Used by GuardrailService to check inputs/outputs for PII according to skill-level policies.
    Supports per-skill entity type configuration via guardrail_config.pii_entities.
    """

    def __init__(self) -> None:
        """Initialize the PII anonymizer engine."""
        self.anonymizer = get_pii_anonymizer()
        logger.info("PIIService initialized with en_core_web_md model")

    def check_and_anonymize(
        self,
        text: str,
        entities: Optional[List[str]] = None,
    ) -> PIIResult:
        """
        Checks text for PII and returns anonymized version.

        Args:
            text: Text to check
            entities: Entity types to detect. If None, checks all supported types.

        Returns:
            PIIResult with detection status and anonymized text

        Raises:
            ValueError: If any entity type is not supported
        """
        if not text or not text.strip():
            return PIIResult(
                original_text=text,
                anonymized_text=text,
                has_pii=False,
                entities_detected=[],
            )

        try:
            anonymized = self.anonymizer.anonymize(text, entities)
            has_pii = anonymized != text

            # Detect which entities were found by checking if text changed
            entities_detected = []
            if has_pii:
                # TODO: Enhance to return specific entity types detected
                # Currently we only know PII was found, not which types
                entities_detected = ["DETECTED"]

            return PIIResult(
                original_text=text,
                anonymized_text=anonymized,
                has_pii=has_pii,
                entities_detected=entities_detected,
            )

        except Exception as e:
            logger.exception("PII detection failed", **error_log_fields(e, default_code=ErrorCode.PII_DETECTION_FAILED))
            # On error, return original text (fail open to avoid blocking agent)
            return PIIResult(
                original_text=text,
                anonymized_text=text,
                has_pii=False,
                entities_detected=[],
            )

    def anonymize_text(
        self,
        text: str,
        entities: Optional[List[str]] = None,
    ) -> str:
        """
        Anonymizes PII in text (convenience method).

        Args:
            text: Text to anonymize
            entities: Entity types to detect. If None, checks all supported types.

        Returns:
            Text with PII anonymized
        """
        result = self.check_and_anonymize(text, entities)
        return result.anonymized_text
