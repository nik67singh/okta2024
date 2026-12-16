import { parseBulkList } from "@/lib/form-validators";
import { splitListValue } from "@/lib/split-list-value";

export type ConnectorConfigField = {
  key: string;
  type?: string;
  multiple?: boolean;
  default?: unknown;
  csvDelimiter?: string;
};

// A connector can declare a multi-choice field as `multiselect`, or as a
// `select` with `multiple: true`. Both must share one control and one value shape.
export function isMultiChoiceField(field: ConnectorConfigField): boolean {
  return (
    field.type === "multiselect" ||
    (field.type === "select" && !!field.multiple)
  );
}

export function toConnectorConfigValue(
  field: ConnectorConfigField,
  value: unknown,
): string {
  if (Array.isArray(value)) {
    const delimiter =
      field.type === "bulk-list" ? (field.csvDelimiter ?? "\n") : ",";
    return value.join(delimiter);
  }

  if (typeof value === "boolean") {
    return value ? "true" : "false";
  }

  return String(value ?? "");
}

// Re-exported so existing editor imports keep one source for list splitting.
export { splitListValue };

export function getConnectorConfigValue(
  field: ConnectorConfigField,
  config: Record<string, string>,
): unknown {
  const value = config[field.key];

  // `add-list` shares this split with multi-choice fields.
  if (isMultiChoiceField(field) || field.type === "add-list") {
    return value ? splitListValue(value) : [];
  }

  switch (field.type) {
    case "checkbox":
      return value === "true";
    case "bulk-list":
      return value ? parseBulkList(value, field.csvDelimiter ?? "\n") : [];
    default:
      return value ?? field.default ?? "";
  }
}

export function buildConnectorDefaultConfig(
  fields: readonly ConnectorConfigField[],
): Record<string, string> {
  const defaults: Record<string, string> = {};

  for (const field of fields) {
    defaults[field.key] =
      field.default !== undefined && field.default !== null
        ? toConnectorConfigValue(field, field.default)
        : "";
  }

  return defaults;
}

export function mergeMissingConnectorDefaults(
  fields: readonly ConnectorConfigField[],
  config: Record<string, string>,
): Record<string, string> | null {
  const nextConfig = { ...config };
  let changed = false;

  for (const field of fields) {
    const currentValue = nextConfig[field.key];
    const isMissing = currentValue === undefined || currentValue === null;
    if (!isMissing) continue;
    if (field.default === undefined || field.default === null) continue;

    nextConfig[field.key] = toConnectorConfigValue(field, field.default);
    changed = true;
  }

  return changed ? nextConfig : null;
}
