"""Utility for generating concise thread titles from user prompts.

Strategy
--------
Uses Amazon Bedrock (Nova Micro) to generate a short title via the Converse
API.  Nova Micro is fast and low-cost, making it well-suited for this
lightweight task.

If Bedrock is unavailable (no credentials, network error, etc.) the call
falls back to an extractive algorithm: proper nouns first, then end-of-prompt
content words, re-sorted to natural reading order.

The boto3 client is lazy-loaded on first call (thread-safe).
"""

from __future__ import annotations

import json
import os
import re
import threading
from typing import TYPE_CHECKING, Any

from observability import get_logger

if TYPE_CHECKING:
    import boto3 as boto3_type  # pragma: no cover

logger = get_logger(__name__)

# ── Model config ──────────────────────────────────────────────────────────────

_DEFAULT_MODEL_ID = "us.amazon.nova-micro-v1:0"
_MODEL_ID = os.environ.get("TITLE_GENERATOR_MODEL", _DEFAULT_MODEL_ID)

_SYSTEM_PROMPT = """\
Generate a concise 2-5 word title for a chat conversation based on the user's message.
Examples:
- "I keep getting an error when installing packages with pip" → Pip install error
- "Best places to visit in Japan during spring" → Japan spring travel
- "Explain compound interest in simple terms" → Compound interest basics
Reply with only the title, nothing else."""

# ── Stop words (extractive fallback) ─────────────────────────────────────────

_STOP_WORDS = frozenset({
    "a", "an", "the", "and", "or", "but", "nor", "so", "yet", "both",
    "in", "on", "at", "to", "for", "of", "with", "by", "from", "into",
    "through", "about", "above", "after", "before", "between", "during",
    "is", "are", "was", "were", "be", "been", "being", "am",
    "have", "has", "had", "do", "does", "did", "will", "would", "could",
    "should", "may", "might", "shall", "can", "must", "need",
    "i", "you", "he", "she", "it", "we", "they", "me", "him", "her",
    "us", "them", "my", "your", "his", "its", "our", "their",
    "this", "that", "these", "those", "what", "which", "who", "how",
    "when", "where", "why", "not", "no", "get", "got", "just", "very",
    "also", "if", "as", "up", "out", "some", "any", "all", "please",
    "there", "here", "then", "than", "now", "still", "even", "only",
    "hi", "hey", "hello", "dear", "there",
})

# ── Bedrock client state ───────────────────────────────────────────────────────

_bedrock_client: Any = None
_client_lock = threading.Lock()


def _get_bedrock_client() -> Any:
    """Return the boto3 bedrock-runtime client, creating it on first call.

    Thread-safe via double-checked locking.  Raises if boto3 is unavailable
    or credentials are missing — the caller catches this and falls back.
    """
    global _bedrock_client  # noqa: PLW0603
    if _bedrock_client is not None:
        return _bedrock_client
    with _client_lock:
        if _bedrock_client is None:
            import boto3  # type: ignore[import-untyped]

            region = os.environ.get("AWS_REGION", "us-east-1")
            logger.info("title_generator.bedrock_client_init", region=region, model=_MODEL_ID)
            _bedrock_client = boto3.client("bedrock-runtime", region_name=region)
    return _bedrock_client


# ── Core helpers ──────────────────────────────────────────────────────────────


def _prompted_title(prompt: str) -> str | None:
    """Generate a title via Bedrock Nova Micro.

    Returns ``None`` when the model output doesn't look like a valid title
    (empty, too long, or just whitespace) so the caller can fall back.
    """
    try:
        client = _get_bedrock_client()
    except Exception as exc:
        logger.warning("title_generator.bedrock_unavailable", error=str(exc))
        return None

    try:
        response: dict[str, Any] = client.converse(
            modelId=_MODEL_ID,
            system=[{"text": _SYSTEM_PROMPT}],
            messages=[{"role": "user", "content": [{"text": f'"{prompt}"'}]}],
            inferenceConfig={"maxTokens": 20, "temperature": 0.0},
        )
    except Exception as exc:
        logger.warning("title_generator.bedrock_call_failed", error=str(exc))
        return None

    raw: str = response["output"]["message"]["content"][0]["text"].strip()

    # Strip surrounding quotes the model occasionally adds.
    raw = raw.strip('"\'')

    title = raw.strip().split("\n")[0].strip()
    title = re.sub(r"[.?!,;:]+$", "", title)

    # Title-case each word. Use w[0].upper() + w[1:] instead of str.title()
    # so contractions like "don't" render as "Don't" not "Don'T".
    title = " ".join(w[0].upper() + w[1:] for w in title.split() if w)

    if title and 1 <= len(title.split()) <= 8:
        return title
    return None


def _extractive_title(prompt: str, max_words: int = 5) -> str:
    """Return a naturally ordered phrase of the most meaningful words in *prompt*.

    Selection priority:
      1. Proper nouns (capitalised mid-sentence) — up to 3 (product/brand names).
      2. Content words from the END of the prompt — where the request usually is.

    Words are re-sorted by their last position in the original text so the
    title reads left-to-right.  Uses ``w[0].upper() + w[1:]`` instead of
    ``w.title()`` so contractions like "don't" render as "Don't" not "Don'T".
    """
    words = re.findall(r"[a-zA-Z']+", prompt)
    if not words:
        return prompt.strip().capitalize()

    last_pos: dict[str, int] = {}
    for i, w in enumerate(words):
        last_pos[w.lower()] = i

    proper: list[str] = []
    for i, w in enumerate(words):
        if i == 0:
            continue
        if w[0].isupper() and w.lower() not in _STOP_WORDS and len(w) > 2:
            proper.append(w)

    common_from_end: list[str] = []
    for w in reversed(words):
        if w[0].islower() and w.lower() not in _STOP_WORDS and len(w) > 2:
            common_from_end.append(w[0].upper() + w[1:])

    seen: set[str] = set()
    result: list[str] = []

    for w in proper[:3]:
        if w.lower() not in seen:
            seen.add(w.lower())
            result.append(w)

    for w in common_from_end:
        if len(result) >= max_words:
            break
        if w.lower() not in seen:
            seen.add(w.lower())
            result.append(w)

    result.sort(key=lambda w: last_pos.get(w.lower(), 0))

    title = " ".join(result)
    return re.sub(r"[.?!,;:]+$", "", title) if title else prompt.strip().capitalize()


# ── Public API ────────────────────────────────────────────────────────────────


def generate_thread_title(prompt: str) -> str:
    """Return a concise title derived from *prompt*.

    * < 5 words → capitalised as-is (no model needed).
    * Otherwise  → Bedrock Nova Micro generation; falls back to extractive
                   if the call fails or the output is unusable.
    """
    if len(prompt.split()) < 5:
        return prompt.strip().capitalize()

    title = _prompted_title(prompt)
    if title:
        return title

    return _extractive_title(prompt)
