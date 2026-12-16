"""Generalized structured-log audit helper, shared across the whole API.

Emits one `audit` event through the shared `observability` structlog
logger, so every audited event carries the same JSON envelope (static
deployment fields, request/skill context, timestamps, etc.) as every other
log line in the service, and lands in whatever pipeline `observability`
already ships logs through (stdout JSON -> CloudWatch -> Splunk). Because
the output is structured JSON rather than a logfmt message string, `action`,
`actor`, `result`, and every field in `fields` are indexed by Splunk as
top-level fields automatically — no `key=value` message parsing needed.

Any module in this service — `rag`, `skills`, `eval_routes`, `main`, or a
future one — should import and call `audit()` directly for a consistent,
searchable event shape. `rag.audit.audit` predates this helper and is a
legacy, rag-only shim slated for removal; new call sites should use this
module instead. Callers that need to preserve a legacy tag for existing
saved searches (e.g. RAG's `rag_audit=true`) should pass it as an explicit
field, e.g. `audit(..., rag_audit=True)`.
"""

from typing import Any

from observability import get_logger

logger = get_logger("main")

# Names that can reach **fields below and cause a problem if they do. `action`/`actor` are
# positional-only parameters on audit() precisely so a caller CANNOT pass them by keyword — but a
# spread dict's matching keys, having no parameter to bind to, land in **fields instead, and the
# explicit `action=action, actor=actor` in the logger.info() call below then collides with them
# there — "got multiple values for keyword argument". `service` has no parameter at all, so a
# caller whose **fields contains it — e.g. a diff dict built from a domain entity's own "action"/
# "actor"/"service" column — would otherwise crash logger.info() (action/actor) or silently
# shadow the deployment-wide static "service" field that observability's static-fields processor
# stamps on every log line (service). `result` is NOT here: it IS a real keyword parameter with a
# legitimate override use ("denied"/"error"), so a "result" key in a spread dict binds there by
# design and can never reach **fields to begin with.
_RESERVED_FIELDS = frozenset({"action", "actor", "service"})


def _quarantine_reserved_fields(fields: dict) -> dict:
    """Rename any key in `fields` that collides with a reserved audit field.

    Renames `<key>` to `field_<key>` and records the original names under
    `audit_field_conflicts`, so the conflict is visible in the log rather than causing a crash
    (action/actor) or silently shadowing a reserved field (service). Returns `fields` unchanged if
    there's no conflict, so the common case allocates nothing.
    """
    conflicts = _RESERVED_FIELDS & fields.keys()
    if not conflicts:
        return fields
    quarantined = {
        (f"field_{k}" if k in conflicts else k): v for k, v in fields.items()
    }
    quarantined["audit_field_conflicts"] = sorted(conflicts)
    return quarantined


def audit(
    action: str,
    actor: str,
    /,
    *,
    result: str = "success",
    **fields: Any,
) -> None:
    """Emit one audit event as a structured `audit` log entry.

    `action` uses the `<entity>.<verb>` shape, e.g. `data_source.create`.
    `actor` is the authenticated user identity performing the action.
    `result` defaults to `"success"`; pass `"denied"`/`"error"` for call
    sites that have a code path producing those outcomes.
    `fields` typically carries `target_type`/`target_id` and, for updates or
    transitions, `before`/`after` (or `from_status`/`to_status`) diffs. To
    preserve a legacy tag for existing saved searches (e.g. RAG's
    `rag_audit=true`), pass it here as an explicit field.

    `action` and `actor` are positional-only (the `/`) so a caller CANNOT
    pass them by keyword — a genuine caller error is rejected outright.
    But a spread `**fields` dict that happens to contain a key literally
    named `action`/`actor`/`service` — e.g. a diff dict built from a domain
    entity's own column names — has no such parameter to bind to, so those
    keys land in `**fields` here instead. `_quarantine_reserved_fields`
    renames each to `field_<name>` (recording the conflict under
    `audit_field_conflicts`) before this function's own `logger.info(...,
    action=action, actor=actor, ...)` call below, which would otherwise
    crash on `action`/`actor` (duplicate keyword) or silently shadow the
    deployment's static `service` field.

    `result` is NOT quarantined: a `result` key in `fields` binds to the
    `result` parameter the same way an intentional override does, so it can
    never reach `**fields` to begin with.

    No `service` parameter: `observability.configure_logging()` already
    stamps every log line — audit events included — with the deployment's
    static `service` field (from `SERVICE_NAME`), so a second, per-call
    value here would only shadow it.

    structlog's renderers (JSON in production, console locally) already
    escape embedded control characters — including CR/LF — in field values,
    so callers don't need to sanitize values for log injection themselves.
    Callers must still never include raw secrets/credentials in `fields`.
    """
    fields = _quarantine_reserved_fields(fields)
    logger.info("audit", action=action, actor=actor, result=result, **fields)
