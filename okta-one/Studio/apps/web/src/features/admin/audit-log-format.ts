import { adminTranslations as t } from "./translations";

// The actions the API records (apps/api/skills/routes.py and rbac_routes.py). An action the
// UI does not know yet is shown as its raw value rather than dropped.
const ACTION_LABELS: Record<string, () => string> = {
  "entity_owner.grant": t.auditLog.actions.ownerGrant,
  "entity_owner.revoke": t.auditLog.actions.ownerRevoke,
  "skill.activate": t.auditLog.actions.activate,
  "skill.clone": t.auditLog.actions.clone,
  "skill.create": t.auditLog.actions.create,
  "skill.deactivate": t.auditLog.actions.deactivate,
  "skill.delete": t.auditLog.actions.delete,
  "skill.make_draft": t.auditLog.actions.makeDraft,
  "skill.mark_failed": t.auditLog.actions.markFailed,
  "skill.reactivate": t.auditLog.actions.reactivate,
  "skill.update": t.auditLog.actions.update,
  "skill_tool.add": t.auditLog.actions.toolAdd,
  "skill_tool.remove": t.auditLog.actions.toolRemove,
  "skill_utterance.bulk_delete": t.auditLog.actions.utteranceBulkDelete,
  "skill_utterance.delete": t.auditLog.actions.utteranceDelete,
  "skill_utterance.edit": t.auditLog.actions.utteranceEdit,
};

export const AUDIT_LOG_ACTIONS = Object.keys(ACTION_LABELS);

// SME grants share the entity_owner.* actions; their changes are keyed "smes" instead of "owners".
const SME_ACTION_LABELS: Record<string, () => string> = {
  "entity_owner.grant": t.auditLog.actions.smeGrant,
  "entity_owner.revoke": t.auditLog.actions.smeRevoke,
};

export function getAuditActionLabel(action: string, changes?: unknown) {
  if (isRecord(changes) && "smes" in changes && SME_ACTION_LABELS[action]) {
    return SME_ACTION_LABELS[action]();
  }
  return ACTION_LABELS[action]?.() ?? action;
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function formatValue(value: unknown): string {
  if (value === null || value === undefined || value === "") {
    return t.auditLog.changes.none();
  }
  if (Array.isArray(value)) {
    return value.length
      ? value.map(formatValue).join(", ")
      : t.auditLog.changes.none();
  }
  if (typeof value === "object") return JSON.stringify(value);
  return String(value);
}

/**
 * One readable line per changed field. The stored shapes are `{from, to}`, `{added, removed}`
 * and `{changed: true}` (prompt and utterance edits, whose content is never stored); anything
 * else is shown as its value so a new shape still renders.
 */
export function describeAuditChanges(changes: unknown): string[] {
  if (!isRecord(changes)) return [];

  return Object.entries(changes).map(([field, entry]) => {
    if (isRecord(entry) && entry.changed === true) {
      return t.auditLog.changes.changed(field);
    }
    if (isRecord(entry) && ("from" in entry || "to" in entry)) {
      return t.auditLog.changes.fromTo(
        field,
        formatValue(entry.from),
        formatValue(entry.to),
      );
    }
    if (isRecord(entry) && ("added" in entry || "removed" in entry)) {
      return t.auditLog.changes.addedRemoved(
        field,
        formatValue(entry.added),
        formatValue(entry.removed),
      );
    }
    return t.auditLog.changes.value(field, formatValue(entry));
  });
}
