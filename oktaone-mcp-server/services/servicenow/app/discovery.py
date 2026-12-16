import re
from typing import Any, Literal

import structlog
from pydantic import BaseModel, Field

from app.catalog import Category, CategoryCache

logger = structlog.get_logger(__name__)

_GENERAL_INQUIRY_ID = "27c78de49f331200d9011977677fcfb3"


class Candidate(BaseModel):
    form_id: str
    reason: str = ""


class FormClassification(BaseModel):
    """Structured output from the Haiku classifier."""
    status: Literal["matched", "ambiguous", "no_match"]
    selected_form_id: str | None = None
    confidence: Literal["high", "medium", "low"] = "low"
    candidates: list[Candidate] = Field(default_factory=list)
    clarifying_question: str | None = None


class FormOption(BaseModel):
    form_id: str
    form_name: str
    description: str | None = None


class DiscoveryOutcome(BaseModel):
    status: Literal["matched", "needs_clarification", "no_match"]
    selected: FormOption | None = None
    confidence: Literal["high", "medium", "low"] = "low"
    options: list[FormOption] = Field(default_factory=list)
    clarifying_question: str | None = None
    suggestions: list[str] = Field(default_factory=list)


SYSTEM_PROMPT = (
    "You are an HR form routing classifier.\n"
    "Your job is to select the best matching HR form for the user's request from the list provided.\n"
    "Rules:\n"
    "- Only select form_ids from the provided list.\n"
    "- Do not invent or guess form IDs.\n"
    '- If one form clearly matches, return status "matched".\n'
    '- If multiple forms are plausible, return status "ambiguous".\n'
    '- If no form matches, return status "no_match".'
)


def render_catalog(categories: list[Category]) -> str:
    return "\n".join(f"{c.id} | {c.name} | {c.short_description or ''}" for c in categories)


def _build_user_prompt(categories: list[Category], query: str) -> str:
    return f"User request:\n{query}\n\nAvailable HR forms:\n{render_catalog(categories)}"


def _normalize(text: str) -> str:
    text = re.sub(r"[^\w\s]", " ", text.lower().strip())
    return re.sub(r"\s+", " ", text).strip()


def _exact_match(message: str, categories: list[Category]) -> Category | None:
    """Strong match = the normalized form name appears in the normalized message.

    Forward-only (name-in-message): a one-word "badge" must not match "Badge Request".
    More than one distinct hit => None (fall through to the model).
    """
    norm_msg = _normalize(message)
    hits = [c for c in categories if (n := _normalize(c.name)) and n in norm_msg]
    return hits[0] if len(hits) == 1 else None


def _to_option(c: Category) -> FormOption:
    return FormOption(form_id=c.id, form_name=c.name, description=c.short_description)


def discover(runnable: Any, catalog: CategoryCache, user_message: str) -> DiscoveryOutcome:
    """Exact-match -> Haiku classify -> confidence routing. Pure; no I/O beyond runnable + cache."""
    categories = catalog.get()
    by_id = catalog.by_id()

    hit = _exact_match(user_message, categories)
    if hit is not None:
        logger.info("discover_exact_match", form_id=hit.id)
        opt = _to_option(hit)
        return DiscoveryOutcome(status="matched", selected=opt, confidence="high", options=[opt])

    messages = [("system", SYSTEM_PROMPT), ("human", _build_user_prompt(categories, user_message))]
    verdict: FormClassification = runnable.invoke(messages)

    valid_candidates = [c for c in verdict.candidates if c.form_id in by_id]
    for c in verdict.candidates:
        if c.form_id not in by_id:
            logger.warning("discover_unknown_id", form_id=c.form_id)

    if verdict.status == "matched" and verdict.selected_form_id in by_id:
        opt = _to_option(by_id[verdict.selected_form_id])
        if verdict.confidence == "high":
            return DiscoveryOutcome(status="matched", selected=opt, confidence="high", options=[opt])
        return DiscoveryOutcome(status="needs_clarification", confidence=verdict.confidence, options=[opt],
                                clarifying_question=verdict.clarifying_question or f"Did you mean {opt.form_name}?")

    if verdict.status == "ambiguous" and valid_candidates:
        options = [_to_option(by_id[c.form_id]) for c in valid_candidates]
        return DiscoveryOutcome(status="needs_clarification", confidence=verdict.confidence,
                                options=options, clarifying_question=verdict.clarifying_question)

    if verdict.status == "matched":
        logger.warning("discover_unknown_id", form_id=verdict.selected_form_id)
    gen = by_id.get(_GENERAL_INQUIRY_ID)
    return DiscoveryOutcome(status="no_match", confidence=verdict.confidence,
            suggestions=["form name : " + gen.name + " and form_id : " + gen.id] if gen else ["form name : General Inquiry and form_id : "+ _GENERAL_INQUIRY_ID])


def build_discovery_runnable(client: Any, model_id: str, max_tokens: int = 600) -> Any:
    """Bind FormClassification structured output onto a Bedrock model."""
    from app.bedrock import BedrockStructuredRunnable

    return BedrockStructuredRunnable(
        client, model_id, FormClassification,
        tool_name="classify_form",
        tool_description="Select the best matching HR form for the user's request.",
        max_tokens=max_tokens,
    )
