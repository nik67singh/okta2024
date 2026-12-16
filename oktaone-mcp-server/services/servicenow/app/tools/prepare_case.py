import time
from typing import Any, Literal

import structlog
from pydantic import BaseModel, Field

from app.auth.config import BedrockConfig, CatalogConfig, ValkeyConfig
from app.catalog import CategoryCache
from app.discovery import FormOption, build_discovery_runnable, discover
from app.schema import FormField, FormSchema, is_masked, validate_fields

logger = structlog.get_logger(__name__)

_GENERAL_INQUIRY = "General Inquiry"
_ASKABLE_EXCLUDE = {"binary"}  # not collected as a normal value


class ExtractedValues(BaseModel):
    values: dict[str, str] = Field(default_factory=dict)


class MissingField(BaseModel):
    name: str
    label: str | None = None
    normalized_type: str
    required: bool = True
    options: list[str] = Field(default_factory=list)
    question: str


class PrepareResult(BaseModel):
    status: Literal["needs_clarification", "needs_info", "ready_to_submit", "no_match"]
    form_id: str | None = None
    form_name: str | None = None
    options: list[FormOption] = Field(default_factory=list)
    clarifying_question: str | None = None
    collected_data: dict = Field(default_factory=dict)
    missing_fields: list[MissingField] = Field(default_factory=list)
    summary: list[dict] = Field(default_factory=list)
    message: str | None = None
    suggestions: list[str] = Field(default_factory=list)


_EXTRACT_SYSTEM = (
    "You extract HR form field values from a user's message and their profile context.\n"
    "Rules:\n"
    "- Only use field names from the provided list.\n"
    "- Include a field only if its value is clearly stated in the message OR unambiguously\n"
    "  determined by the user context (e.g. a \"Full Name\"/\"requested for\" field -> the user's name).\n"
    "- Do NOT guess. Omit any field you are unsure about.\n"
    '- Return values as strings; for yes/no fields use "true"/"false".'
)


def _render_fields(fields: list[FormField]) -> str:
    return "\n".join(
        f"{f.name} | {f.type} | {f.label or ''}"
        for f in fields if f.type not in _ASKABLE_EXCLUDE
    )


def _render_context(user_context: dict) -> str:
    return "\n".join(f"{k}: {v}" for k, v in (user_context or {}).items())


def _question_for(field: FormField) -> str:
    label = field.label or field.name
    t = field.type
    if t == "boolean":
        return f"{label}? (yes/no)"
    if t == "enum":
        return f"What is the {label}? (please specify a value)"
    if t == "date":
        return f"What date for {label}? (YYYY-MM-DD)"
    if t == "datetime":
        return f"What date and time for {label}?"
    if t == "reference":
        return f"Who/what for {label}? (name or email)"
    if t == "binary":
        return f"{label} requires an attachment, which is handled separately."
    return f"What is the {label}?"


def _to_missing(field: FormField) -> MissingField:
    return MissingField(
        name=field.name, label=field.label, normalized_type=field.type,
        required=field.mandatory, options=field.options, question=_question_for(field),
    )


class PrepareCaseTools:
    def __init__(self, discovery_runnable: Any, extraction_runnable: Any,
                 catalog: CategoryCache, schema_cache: Any) -> None:
        self._discovery = discovery_runnable
        self._extraction = extraction_runnable
        self._catalog = catalog
        self._schema_cache = schema_cache

    @classmethod
    def from_config(cls, bedrock: BedrockConfig, catalog: CatalogConfig,
                    valkey: ValkeyConfig | None = None) -> "PrepareCaseTools":
        from app.bedrock import BedrockStructuredRunnable, build_bedrock_client
        from app.cache import ValkeyStore
        from app.schema import FormSchemaCache

        # One bedrock-runtime client (timeouts + retries baked in) shared by both runnables.
        client = build_bedrock_client(bedrock.region)
        disc_runnable = build_discovery_runnable(client, bedrock.model_id, max_tokens=600)
        extract_runnable = BedrockStructuredRunnable(
            client, bedrock.model_id, ExtractedValues,
            tool_name="extract_values",
            tool_description="Extract HR form field values from the message and user context.",
            max_tokens=600,
        )

        store = ValkeyStore(valkey) if valkey is not None else None
        catalog_kwargs = {"l2_key": valkey.catalog_key} if valkey is not None else {}
        category_cache = CategoryCache(catalog, l2_store=store, **catalog_kwargs)
        schema_cache = FormSchemaCache(catalog, l2_store=store)
        return cls(disc_runnable, extract_runnable, category_cache, schema_cache)

    def register(self, mcp) -> None:
        mcp.tool(self.prepare_hr_case)

    def warmup(self) -> bool:
        """Exercise the Bedrock model once to defeat cold starts (best-effort).

        The discovery and extraction runnables share one bedrock-runtime client and
        model, so warming the discovery path also warms the connection pool and the
        model for extraction. Safe to call repeatedly (e.g. from a health check).
        """
        warm = getattr(self._discovery, "warmup", None)
        if warm is None:  # e.g. a test double without warmup
            return False
        return warm()

    def _extract(self, fields: list[FormField], user_message: str, user_context: dict) -> dict:
        rendered = _render_fields(fields)
        if not rendered.strip():
            return {}
        human = (f"User message:\n{user_message}\n\nUser context:\n{_render_context(user_context)}\n\n"
                 f"Form fields (name | type | label):\n{rendered}")
        result: ExtractedValues = self._extraction.invoke(
            [("system", _EXTRACT_SYSTEM), ("human", human)]
        )
        names = {f.name for f in fields}
        return {k: v for k, v in result.values.items() if k in names}

    def prepare_hr_case(
        self,
        user_message: str,
        user_context: dict,
        form_id: str | None = None,
        collected_data: dict | None = None,
    ) -> PrepareResult:
        """Prepare a ServiceNow HR case from a free-text message and the caller's profile.

        Resolves the form (exact-match -> Haiku -> confidence), fetches & caches its schema,
        extracts/auto-fills field values (one model call), validates per field type, and
        returns one of: `needs_clarification` (multiple forms — ask the question, present
        options), `needs_info` (form known, required fields missing/invalid — ask them),
        `ready_to_submit` (all required collected — show summary, confirm), or `no_match`
        (suggestions). Stateless: pass `form_id` and accumulated `collected_data` back on the
        next turn. The agent owns conversation state and asks the user.
        """
        collected_data = dict(collected_data or {})
        logger.info("prepare_called", has_form_id=form_id is not None)

        form_name: str | None = None
        if form_id is None:
            t0 = time.monotonic()
            outcome = discover(self._discovery, self._catalog, user_message)
            logger.info("discover_done", elapsed_ms=int((time.monotonic() - t0) * 1000),
                        status=outcome.status)
            if outcome.status == "needs_clarification":
                return PrepareResult(status="needs_clarification", options=outcome.options,
                                     clarifying_question=outcome.clarifying_question)
            if outcome.status == "no_match":
                return PrepareResult(status="no_match",
                                     message="Could not find a matching HR form.",
                                     suggestions=outcome.suggestions or [_GENERAL_INQUIRY])
            form_id = outcome.selected.form_id
            form_name = outcome.selected.form_name

        t0 = time.monotonic()
        schema: FormSchema = self._schema_cache.get(form_id)
        logger.info("schema_get_done", elapsed_ms=int((time.monotonic() - t0) * 1000))
        form_name = schema.name or form_name

        t0 = time.monotonic()
        extracted = self._extract(schema.fields, user_message, user_context)
        logger.info("extract_done", elapsed_ms=int((time.monotonic() - t0) * 1000))
        merged = {**extracted, **collected_data}  # collected_data wins

        normalized, invalid_names = validate_fields(schema.fields, merged)

        by_name = {f.name: f for f in schema.fields}
        invalid_fields = [by_name[n] for n in invalid_names if n in by_name]
        missing_required = [f for f in schema.fields if f.mandatory and f.name not in normalized]
        ask = list({f.name: f for f in (missing_required + invalid_fields)}.values())

        if ask:
            return PrepareResult(
                status="needs_info", form_id=form_id, form_name=form_name,
                collected_data=normalized,
                missing_fields=[_to_missing(f) for f in ask],
            )
        return PrepareResult(
            status="ready_to_submit", form_id=form_id, form_name=form_name,
            collected_data=normalized,
            summary=[
                {"label": f.label or f.name, "value": normalized[f.name]}
                for f in schema.fields
                if f.name in normalized and not is_masked(f)
            ],
        )
