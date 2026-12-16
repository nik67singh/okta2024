"""
Configuration: blocklist phrases, stop words, thresholds
"""

import os
from typing import List, Set

DEFAULT_BLOCKLIST = [
    # Navigation & UI (help.okta.com)
    "{#offcanvas}",
    "skip to main content",
    " logout ",
    "* placeholder",
    "filter:",
    "* all files",
    "submit search",

    # Footer & Legal
    "© 2026 okta",
    "© okta",
    "all rights reserved",
    "various trademarks held by their respective owners",

    # Meta/Editor
    "edit this page on github",
    "edit this page",
    "{#edit-link}",

    # Developer site promotional
    "join us at okta developer connect",
    "join us at",
    "close",
    "loading...",
    "### on this page",

    # Marketing/Promotional
    "sign up for free",
    "start free trial",
    "contact sales",
    "register now",

    # Common documentation boilerplate
    "was this article helpful",
    "rate this page",
    "last updated",
    "share on twitter",
    "share on linkedin",
    "share on facebook",
]


def load_blocklist() -> List[str]:
    """
    Load blocklist from environment variable or S3 if configured.
    Falls back to DEFAULT_BLOCKLIST.
    """
    blocklist_uri = os.getenv("BLOCKLIST_S3_URI")

    if blocklist_uri:
        pass

    return DEFAULT_BLOCKLIST


def get_stop_words() -> Set[str]:
    """
    Get English stop words, minus domain-specific words that are meaningful in Okta context.
    """
    try:
        import nltk
        from nltk.corpus import stopwords

        # Point NLTK at bundled data in Lambda (/var/task/nltk_data)
        nltk_data_path = os.path.join(os.environ.get('LAMBDA_TASK_ROOT', '/var/task'), 'nltk_data')
        if nltk_data_path not in nltk.data.path:
            nltk.data.path.insert(0, nltk_data_path)

        try:
            stop_words = set(stopwords.words('english'))
        except LookupError:
            nltk.download('stopwords', quiet=True)
            stop_words = set(stopwords.words('english'))

        domain_words = {
            "user", "users", "group", "groups", "policy", "rule", "rules",
            "access", "app", "apps", "application", "applications",
            "factor", "factors", "device", "devices", "password", "passwords",
            "account", "accounts", "admin", "administrator",
        }

        return stop_words - domain_words

    except ImportError:
        return {
            "the", "a", "an", "and", "or", "but", "in", "on", "at", "to", "for",
            "of", "with", "by", "from", "up", "about", "into", "through", "during",
            "is", "are", "was", "were", "be", "been", "being", "have", "has", "had",
            "do", "does", "did", "will", "would", "should", "could", "may", "might",
            "this", "that", "these", "those", "it", "its", "they", "them", "their",
        }


# Per-line thresholds (Stage 3)
MIN_CONTENT_WORDS = 3
MIN_TOTAL_TOKENS = 6
MIN_SENTENCE_LENGTH = 25

# Blocklist noise threshold (Stage 2)
# A sentence is dropped only if blocklist phrases make up > this ratio of its chars
BLOCKLIST_NOISE_THRESHOLD = 0.4

# Chunk-level ratio thresholds (Stage 4 - computed over entire chunk)
STOP_WORD_RATIO_THRESHOLD = 0.85
ALPHANUMERIC_RATIO_THRESHOLD = 0.5
TITLE_CASE_RATIO_THRESHOLD = 0.8
AVG_WORD_LENGTH_THRESHOLD = 15

# Chunk-level size thresholds (after cleaning)
MIN_CHUNK_CHARS = 20
MIN_CHUNK_CONTENT_WORDS = 3


def get_config_for_domain(domain: str) -> dict:
    """
    Return domain-specific threshold configuration.

    Args:
        domain: Source domain (e.g., 'developer.okta.com', 'help.okta.com')

    Returns:
        Config dict with thresholds appropriate for that domain
    """
    if "developer.okta.com" in domain:
        return {
            "MIN_CONTENT_WORDS": 0,
            "MIN_TOTAL_TOKENS": 0,
            "MIN_SENTENCE_LENGTH": 0,
            "BLOCKLIST_NOISE_THRESHOLD": BLOCKLIST_NOISE_THRESHOLD,
            "STOP_WORD_RATIO_THRESHOLD": 1.0,
            "ALPHANUMERIC_RATIO_THRESHOLD": 0,
            "TITLE_CASE_RATIO_THRESHOLD": 1.0,
            "AVG_WORD_LENGTH_THRESHOLD": 999,
            "MIN_CHUNK_CHARS": 1,
            "MIN_CHUNK_CONTENT_WORDS": 0,
            "BLOCKLIST_ONLY": True,
        }

    elif "help.okta.com" in domain:
        return {
            "MIN_CONTENT_WORDS": MIN_CONTENT_WORDS,
            "MIN_TOTAL_TOKENS": MIN_TOTAL_TOKENS,
            "MIN_SENTENCE_LENGTH": MIN_SENTENCE_LENGTH,
            "BLOCKLIST_NOISE_THRESHOLD": BLOCKLIST_NOISE_THRESHOLD,
            "STOP_WORD_RATIO_THRESHOLD": STOP_WORD_RATIO_THRESHOLD,
            "ALPHANUMERIC_RATIO_THRESHOLD": ALPHANUMERIC_RATIO_THRESHOLD,
            "TITLE_CASE_RATIO_THRESHOLD": TITLE_CASE_RATIO_THRESHOLD,
            "AVG_WORD_LENGTH_THRESHOLD": AVG_WORD_LENGTH_THRESHOLD,
            "MIN_CHUNK_CHARS": MIN_CHUNK_CHARS,
            "MIN_CHUNK_CONTENT_WORDS": MIN_CHUNK_CONTENT_WORDS,
        }

    else:
        return {
            "MIN_CONTENT_WORDS": MIN_CONTENT_WORDS,
            "MIN_TOTAL_TOKENS": MIN_TOTAL_TOKENS,
            "MIN_SENTENCE_LENGTH": MIN_SENTENCE_LENGTH,
            "BLOCKLIST_NOISE_THRESHOLD": BLOCKLIST_NOISE_THRESHOLD,
            "STOP_WORD_RATIO_THRESHOLD": STOP_WORD_RATIO_THRESHOLD,
            "ALPHANUMERIC_RATIO_THRESHOLD": ALPHANUMERIC_RATIO_THRESHOLD,
            "TITLE_CASE_RATIO_THRESHOLD": TITLE_CASE_RATIO_THRESHOLD,
            "AVG_WORD_LENGTH_THRESHOLD": AVG_WORD_LENGTH_THRESHOLD,
            "MIN_CHUNK_CHARS": MIN_CHUNK_CHARS,
            "MIN_CHUNK_CONTENT_WORDS": MIN_CHUNK_CONTENT_WORDS,
        }
