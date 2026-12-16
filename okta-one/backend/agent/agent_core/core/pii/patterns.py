"""
Custom Entity Patterns for PII Detection

Defines regex patterns for Okta-specific entities and enhanced detection patterns.
"""

import os
from typing import Dict, Any

# Entity types supported by this module
PRESIDIO_ENTITIES = {"PERSON", "PHONE_NUMBER", "EMAIL_ADDRESS"}
CUSTOM_ENTITIES = {"ORG_ID", "SKU_ID", "IP_ADDRESS", "TOKEN", "EXTERNAL_EMAIL"}
SUPPORTED_ENTITIES = PRESIDIO_ENTITIES | CUSTOM_ENTITIES

# Domains trusted in addition to okta.com/service-now.com — addresses on these
# domains are never redacted by EXTERNAL_EMAIL (e.g. rego.co.in is Okta's
# vendor for India office travel bookings).
EXTERNAL_EMAIL_TRUSTED_DOMAINS = ("rego.co.in",)


def get_custom_entity_config() -> Dict[str, Dict[str, Any]]:
    """
    Returns configuration for custom entity recognizers.

    Each entity config contains:
    - pattern: regex pattern for detection (env-configurable)
    - entity_name: entity type label (env-configurable)
    - replacement: anonymization placeholder (env-configurable)
    - score: confidence score for pattern matches
    """
    return {
        "ORG_ID": {
            "pattern": os.getenv("ORG_PATTERN", r'org_id\s*:\s*([^",\s]+)'),
            "entity_name": os.getenv("ORG_ENTITY_NAME", "ORG_ID"),
            "replacement": os.getenv("ORG_VALUE_TO_REPLACE", "<ORG_ID>"),
            "score": float(os.getenv("PATTERN_CONFIDENCE_SCORE", "0.8")),
        },
        "SKU_ID": {
            "pattern": os.getenv("SKU_PATTERN", r'skus\s*:\s*(\d+(?:,\s*\d+)*)'),
            "entity_name": os.getenv("SKU_ENTITY_NAME", "SKU_ID"),
            "replacement": os.getenv("SKU_VALUE_TO_REPLACE", "<SKU_ID>"),
            "score": float(os.getenv("PATTERN_CONFIDENCE_SCORE", "0.8")),
        },
        "IP_ADDRESS": {
            "pattern": os.getenv(
                "IP_ADDRESS_PATTERN",
                r'\b(25[0-5]|2[0-4]\d|1\d\d|[1-9]?\d)(\.(25[0-5]|2[0-4]\d|1\d\d|[1-9]?\d)){3}\b',
            ),
            "entity_name": os.getenv("IP_ADDRESS_ENTITY_NAME", "IP_ADDRESS"),
            "replacement": os.getenv("IP_ADDRESS_VALUE_TO_REPLACE", "<IP_ADDRESS>"),
            "score": float(os.getenv("PATTERN_CONFIDENCE_SCORE", "0.8")),
        },
        "TOKEN": {
            "pattern": os.getenv(
                "TOKEN_PATTERN",
                r'(eyJ[A-Za-z0-9-_=]+\.[A-Za-z0-9-_=]+\.?[A-Za-z0-9-_.+/=]*)|([a-fA-F0-9]{64,})|((sk|pk|api_key|secret)_[a-zA-Z0-9]{20,})',
            ),
            "entity_name": os.getenv("TOKEN_ENTITY_NAME", "TOKEN"),
            "replacement": os.getenv("TOKEN_VALUE_TO_REPLACE", "<TOKEN>"),
            "score": float(os.getenv("PATTERN_CONFIDENCE_SCORE", "0.8")),
        },
        "PHONE_NUMBER": {
            "pattern": os.getenv(
                "PHONE_NUMBER_PATTERN",
                # Lookarounds keep it from matching inside a dotted IP ("192.168.1.1").
                r'(?<![\d.])(?:(?:\+|00)[1-9]\d{0,2}[\s.-]?)?(?:\(?\d{1,4}\)?[\s.-]?)?\d{3,}[\s.-]?\d{3,}(?!\.\d)',
            ),
            "entity_name": os.getenv("PHONE_NUMBER_ENTITY_NAME", "PHONE_NUMBER"),
            "replacement": os.getenv("PHONE_NUMBER_VALUE_TO_REPLACE", "<PHONE_NUMBER>"),
            "score": float(os.getenv("PATTERN_CONFIDENCE_SCORE", "0.8")),
        },
        "EXTERNAL_EMAIL": {
            "pattern": os.getenv(
                "EXTERNAL_EMAIL_PATTERN",
                # The trailing lookahead makes a trusted domain match only as the
                # whole domain ("okta.com.attacker.com" is still redacted), while
                # a sentence-ending period after it is allowed.
                r'(?i)\b[A-Za-z0-9._%+-]+@(?!(?:okta\.com|service-now\.com|'
                + "|".join(d.replace(".", r"\.") for d in EXTERNAL_EMAIL_TRUSTED_DOMAINS)
                + r')(?![A-Za-z0-9-]|\.[A-Za-z0-9]))\b[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b',
            ),
            "entity_name": os.getenv("EXTERNAL_EMAIL_ENTITY_NAME", "EXTERNAL_EMAIL"),
            "replacement": os.getenv("EXTERNAL_EMAIL_VALUE_TO_REPLACE", "[REDACTED EMAIL]"),
            "score": float(os.getenv("PATTERN_CONFIDENCE_SCORE", "0.8")),
        },
    }


# Entity name aliases for user convenience
ENTITY_ALIASES = {
    "NAME": "PERSON",
}
