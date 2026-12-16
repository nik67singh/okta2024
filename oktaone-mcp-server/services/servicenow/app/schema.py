import time
from collections.abc import Callable
from datetime import datetime
from typing import Any

import requests
import structlog
from pydantic import BaseModel, Field

from app.auth.config import CatalogConfig

logger = structlog.get_logger(__name__)


class FormField(BaseModel):
    name: str
    label: str | None = None
    type: str
    type_sn: str | None = None
    mandatory: bool = False
    order: float = 0.0
    reference: str | None = None
    options: list[str] = Field(default_factory=list)


class FormSchema(BaseModel):
    form_id: str
    name: str
    short_description: str | None = None
    fields: list[FormField]


def fetch_form_schema(config: CatalogConfig, form_id: str) -> "FormSchema":
    """GET the per-form schema, parse result.item, drop void fields, sort by order."""
    url = config.base_url.rstrip("/") + config.path.rstrip("/") + f"/{form_id}"
    logger.info("schema_fetch_start", form_id=form_id, url=url)
    response = requests.get(
        url=url, auth=(config.username, config.password),
        headers={"Accept": "application/json"}, timeout=30,
    )
    if not (200 <= response.status_code < 300):
        raise Exception(f"Schema fetch failed: {response.status_code} — {response.text[:500]}")

    body: dict[str, Any] = response.json()
    try:
        item = body["result"]["item"]
        variables = item["variables"]
    except (KeyError, TypeError) as e:
        raise ValueError(f"Malformed schema payload: missing result.item.variables ({e})") from e

    fields = [
        FormField(
            name=v["name"],
            label=v.get("label"),
            type=v["type"],
            type_sn=v.get("type_sn"),
            mandatory=bool(v.get("mandatory", False)),
            order=float(v.get("order", 0.0)),
            reference=v.get("reference"),
        )
        for v in variables
        if v.get("type") != "void"
    ]
    fields.sort(key=lambda f: f.order)
    logger.info("schema_fetch_ok", form_id=form_id, field_count=len(fields))
    return FormSchema(
        form_id=item.get("sys_id", form_id),
        name=item["name"],
        short_description=item.get("short_description"),
        fields=fields,
    )


_TRUE = {"true", "yes", "y", "1"}
_FALSE = {"false", "no", "n", "0"}


def is_masked(field: FormField) -> bool:
    """Masked fields must never be echoed in summaries (per the type table)."""
    return (field.type_sn or "").strip().lower() == "masked"


def _coerce(field: FormField, raw: Any) -> tuple[bool, Any]:
    """Return (ok, normalized_value) for one field value.

    Validated types (boolean, number, date, datetime, string, array) return ok=False on
    a value that cannot be coerced. Collect-but-don't-deeply-validate types
    (enum, reference, interval, binary, any, string_format) accept as-is (ok=True),
    rejecting only empty values.
    """
    t = field.type
    s = raw.strip() if isinstance(raw, str) else raw

    if t == "boolean":
        v = str(s).strip().lower()
        if v in _TRUE:
            return True, True
        if v in _FALSE:
            return True, False
        return False, None

    if t == "number":
        try:
            num = float(s)
            return True, int(num) if num.is_integer() else num
        except (TypeError, ValueError):
            return False, None

    if t == "date":
        try:
            return True, datetime.strptime(str(s), "%Y-%m-%d").strftime("%Y-%m-%d")
        except (TypeError, ValueError):
            return False, None

    if t == "datetime":
        for fmt in ("%Y-%m-%dT%H:%M:%S", "%Y-%m-%d %H:%M:%S"):
            try:
                return True, datetime.strptime(str(s), fmt).strftime("%Y-%m-%dT%H:%M:%S")
            except (TypeError, ValueError):
                continue
        return False, None

    if t == "string":
        text = str(s).strip()
        return (True, text) if text else (False, None)

    if t == "array":
        if isinstance(s, list):
            parts = [str(x).strip() for x in s if str(x).strip()]
        elif isinstance(s, str):
            parts = [p.strip() for p in s.split(",") if p.strip()]
        else:
            return False, None  # not a list or csv string (e.g. None)
        return (True, parts) if parts else (False, None)

    # enum / reference / interval / binary / any / string_format → accept as-is
    if s is None or (isinstance(s, str) and not s.strip()) or (isinstance(s, (list, dict)) and not s):
        return False, None
    return True, s


def validate_fields(fields: list[FormField], values: dict) -> tuple[dict, list[str]]:
    """Validate/normalize provided values against the schema.

    Returns (normalized, invalid_names). Only fields present in `values` AND in the schema
    are considered. Absent fields are neither normalized nor invalid (missing-required is the
    caller's job). Invalid values are excluded from `normalized`.
    """
    by_name = {f.name: f for f in fields}
    normalized: dict = {}
    invalid: list[str] = []
    for name, raw in values.items():
        field = by_name.get(name)
        if field is None:
            continue
        ok, val = _coerce(field, raw)
        if ok:
            normalized[name] = val
        else:
            invalid.append(name)
    return normalized, invalid


_SCHEMA_KEY_PREFIX = "servicenow:hr_form_schema:"


def _schema_to_json(schema: FormSchema) -> str:
    return schema.model_dump_json()


def _schema_from_json(raw: str) -> FormSchema:
    return FormSchema.model_validate_json(raw)


class FormSchemaCache:
    """Per-form schema cache: in-memory L1 (TTL) -> Valkey L2 (per-form key) -> API.

    Lazy per form_id (no eager load). A fetch failure for an uncached form raises
    (fail-closed for that form). Valkey errors degrade to the API path.
    """

    def __init__(
        self,
        config: CatalogConfig,
        ttl_seconds: int = 86400,
        fetch_fn: Callable[[CatalogConfig, str], FormSchema] = fetch_form_schema,
        l2_store: Any | None = None,
    ) -> None:
        self._config = config
        self._ttl = ttl_seconds
        self._fetch_fn = fetch_fn
        self._l2 = l2_store
        self._l1: dict[str, tuple[float, FormSchema]] = {}

    def _fresh(self, form_id: str) -> "FormSchema | None":
        entry = self._l1.get(form_id)
        if entry and (time.monotonic() - entry[0]) < self._ttl:
            return entry[1]
        return None

    def get(self, form_id: str) -> "FormSchema":
        cached = self._fresh(form_id)
        if cached is not None:
            return cached

        key = _SCHEMA_KEY_PREFIX + form_id
        schema = None
        if self._l2 is not None:
            schema = self._l2.get(key, _schema_from_json)
            if schema is not None:
                logger.info("schema_l2_hit", form_id=form_id)
        if schema is None:
            schema = self._fetch_fn(self._config, form_id)
            if self._l2 is not None:
                self._l2.set(key, schema, _schema_to_json, ttl=self._ttl)

        self._l1[form_id] = (time.monotonic(), schema)
        return schema
