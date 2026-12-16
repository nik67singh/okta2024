"""
PII Anonymizer - Core Detection and Masking Logic

Uses Presidio Analyzer and Anonymizer with spaCy NLP for PII detection and anonymization.
The spaCy model (en_core_web_md) is loaded from the container's cache directory.
"""

import functools
import os
import logging
import threading
import warnings
from typing import List, Optional, Set

from presidio_analyzer import PatternRecognizer, Pattern, AnalyzerEngine, RecognizerResult
from presidio_anonymizer import AnonymizerEngine
from presidio_anonymizer.entities import OperatorConfig
from observability import get_logger

from .patterns import (
    SUPPORTED_ENTITIES,
    ENTITY_ALIASES,
    get_custom_entity_config,
)

logger = get_logger(__name__)

# Suppress Presidio's verbose logging and warnings
presidio_logger = logging.getLogger('presidio_analyzer')
presidio_logger.setLevel(logging.ERROR)
warnings.filterwarnings('ignore', category=UserWarning)


@functools.cache
def get_pii_anonymizer() -> "PIIAnonymizer":
    """Return the process-level singleton PIIAnonymizer, initializing it on first call."""
    return PIIAnonymizer()


def _build_analyzer() -> AnalyzerEngine:
    """
    Build a Presidio AnalyzerEngine backed by the en_core_web_md spaCy model.

    The model is resolved from SPACY_MODEL_PATH (a local directory mounted into
    the container) when set; otherwise the default model name is used and
    Presidio loads it from the spaCy cache.

    Returns:
        Configured AnalyzerEngine with the spaCy NLP engine.
    """
    from presidio_analyzer.nlp_engine import SpacyNlpEngine

    model_path = os.getenv("SPACY_MODEL_PATH")
    model_name = model_path if model_path and os.path.isdir(model_path) else "en_core_web_md"

    logger.info(f"Loading spaCy model: {model_name}")

    nlp_engine = SpacyNlpEngine(models=[{"lang_code": "en", "model_name": model_name}])

    return AnalyzerEngine(nlp_engine=nlp_engine)


class PIIAnonymizer:
    """
    PII detection and anonymization engine using Presidio and spaCy.

    Supports detection of:
    - Presidio built-in entities: PERSON, EMAIL_ADDRESS, PHONE_NUMBER
    - Custom Okta entities: ORG_ID, SKU_ID, IP_ADDRESS, TOKEN
    """

    def __init__(self) -> None:
        """Initialize the anonymizer engines. AnalyzerEngine (spaCy) is built lazily on first NLP use."""
        self._analyzer: Optional[AnalyzerEngine] = None
        self._analyzer_lock = threading.Lock()
        self.anonymizer = AnonymizerEngine()
        self.custom_config = get_custom_entity_config()
        self._recognizers = self._build_recognizers()

    def _get_analyzer(self) -> AnalyzerEngine:
        """Build and cache the AnalyzerEngine on first call (defers the spaCy model load)."""
        if self._analyzer is None:
            with self._analyzer_lock:
                if self._analyzer is None:
                    self._analyzer = _build_analyzer()
        return self._analyzer

    def _build_recognizers(self) -> dict:
        """Pre-build PatternRecognizer objects for custom entities (avoids per-call overhead)."""
        recognizers = {}
        for entity_key, config in self.custom_config.items():
            pattern = Pattern(name=entity_key, regex=config["pattern"], score=config["score"])
            recognizers[entity_key] = PatternRecognizer(
                supported_entity=config["entity_name"],
                patterns=[pattern],
            )
        return recognizers

    def normalize_entities(self, entities: Optional[List[str]]) -> Set[str]:
        """
        Normalizes and validates entity type list.

        Args:
            entities: List of entity types to detect. If None, uses all supported entities.
                      If empty list, returns empty set (no detection).

        Returns:
            Set of normalized entity type names

        Raises:
            ValueError: If any entity type is not supported
        """
        if entities is None:
            return set(SUPPORTED_ENTITIES)

        if not entities:
            return set()

        normalized = {
            ENTITY_ALIASES.get(entity.strip().upper(), entity.strip().upper())
            for entity in entities
            if entity and entity.strip()
        }

        invalid_entities = normalized - SUPPORTED_ENTITIES
        if invalid_entities:
            raise ValueError(
                f"Unsupported entity types: {sorted(invalid_entities)}. "
                f"Supported values are: {sorted(SUPPORTED_ENTITIES)}"
            )

        return normalized

    def analyze_patterns(
        self,
        entity_key: str,
        text: str,
    ) -> List[RecognizerResult]:
        """
        Analyzes text using a pre-built PatternRecognizer.

        Args:
            entity_key: Key into self._recognizers (ORG_ID, SKU_ID, etc.)
            text: Text to analyze

        Returns:
            List of RecognizerResult objects for detected entities
        """
        recognizer = self._recognizers[entity_key]
        entity_name = self.custom_config[entity_key]["entity_name"]
        return recognizer.analyze(text=text, entities=[entity_name])

    def mask_presidio_entities(self, text: str, entities: Set[str]) -> str:
        """
        Masks Presidio built-in entities (PERSON, EMAIL_ADDRESS, PHONE_NUMBER).

        Args:
            text: Text to mask
            entities: Set of entity types to detect

        Returns:
            Text with Presidio entities anonymized
        """
        presidio_entities = [
            entity for entity in ["PERSON", "EMAIL_ADDRESS", "PHONE_NUMBER"]
            if entity in entities
        ]

        if not presidio_entities:
            return text

        analyzer_results = self._get_analyzer().analyze(
            text=text,
            entities=presidio_entities,
            language='en',
        )

        anonymizer_result = self.anonymizer.anonymize(
            text=text,
            analyzer_results=analyzer_results,
        )

        return anonymizer_result.text

    def mask_custom_entity(
        self,
        entity_key: str,
        text: str,
    ) -> str:
        """
        Masks a custom entity type using pattern-based recognition.

        Args:
            entity_key: Key from custom_config (ORG_ID, SKU_ID, etc.)
            text: Text to mask

        Returns:
            Text with custom entity anonymized
        """
        config = self.custom_config[entity_key]
        pattern_results = self.analyze_patterns(entity_key, text)

        anonymizer_result = self.anonymizer.anonymize(
            text=text,
            analyzer_results=pattern_results,
            operators={
                config["entity_name"]: OperatorConfig(
                    "replace",
                    {"new_value": config["replacement"]},
                )
            },
        )

        return anonymizer_result.text

    def anonymize(
        self,
        text: str,
        entities: Optional[List[str]] = None,
    ) -> str:
        """
        Detects and anonymizes PII in text.

        Args:
            text: Text to process
            entities: List of entity types to detect. If None, detects all supported types.

        Returns:
            Text with detected PII anonymized

        Raises:
            ValueError: If any entity type is not supported
        """
        selected_entities = self.normalize_entities(entities)

        # First pass: Presidio built-in entities (NLP-based detection)
        text = self.mask_presidio_entities(text, selected_entities)

        # Second pass: Custom pattern-based entities
        for entity_key in ["PHONE_NUMBER", "ORG_ID", "SKU_ID", "IP_ADDRESS", "TOKEN", "EXTERNAL_EMAIL"]:
            if entity_key in selected_entities:
                text = self.mask_custom_entity(entity_key, text)

        return text
