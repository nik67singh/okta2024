/**
 * Form Data Serialization
 * Transforms form values into shapes expected by backend APIs
 */

import type {
  DynamicFormData,
  DynamicFormSchema,
  UIConfigRaw,
} from "@/types/dynamic-forms";

/**
 * Convert form data to the format expected by data source creation API
 * Maps form values to the scope_format expected by backend
 */
export function serializeFormToDataSource(
  formData: DynamicFormData,
  schema: DynamicFormSchema,
  sourceType: string,
): Record<string, unknown> {
  const serialized: Record<string, unknown> = {
    source_type: sourceType,
    scope: formatScope(formData, schema, sourceType),
  };

  return serialized;
}

/**
 * Format scope object based on source type and identity_fields
 * Each source system has a different scope_format structure
 */
function formatScope(
  formData: DynamicFormData,
  schema: DynamicFormSchema,
  sourceType: string,
): Record<string, unknown> {
  const identityFields = schema.identity_fields || [];

  // Extract values for identity fields
  const values = identityFields
    .map((fieldKey) => {
      const value = formData[fieldKey];
      if (Array.isArray(value)) return value;
      return value;
    })
    .flat();

  return {
    values,
    scope_type: schema.scope_type ?? sourceType,
  };
}

/**
 * Transform form data with type conversions
 * Ensures values are in the correct type for backend
 */
export function transformFormData(formData: DynamicFormData): DynamicFormData {
  const transformed: DynamicFormData = {};

  for (const [key, value] of Object.entries(formData)) {
    // Handle arrays
    if (Array.isArray(value)) {
      transformed[key] = value.map((item) => normalizeValue(item));
      continue;
    }

    // Handle objects
    if (typeof value === "object" && value !== null) {
      transformed[key] = value;
      continue;
    }

    // Normalize primitives
    transformed[key] = normalizeValue(value);
  }

  return transformed;
}

/**
 * Normalize a single value
 */
function normalizeValue(value: unknown): unknown {
  if (value === null || value === undefined) return null;
  if (typeof value === "boolean") return value;
  if (typeof value === "number") return value;
  return String(value).trim();
}

/**
 * Extract identity values from form for uniqueness check
 */
export function extractIdentityValues(
  formData: DynamicFormData,
  identityFields: string[],
): Record<string, unknown> {
  const identity: Record<string, unknown> = {};

  for (const field of identityFields) {
    identity[field] = formData[field];
  }

  return identity;
}

/**
 * Format list field data for serialization
 * Handles add-list and bulk-list conversions
 */
export function serializeListField(
  value: unknown,
  fieldType: "add-list" | "bulk-list",
): string[] {
  if (!value) return [];

  if (typeof value === "string") {
    // Parse CSV or newline-delimited
    return value
      .split(/[,\n]/)
      .map((item) => item.trim())
      .filter((item) => item.length > 0);
  }

  if (Array.isArray(value)) {
    return value
      .map((item) => String(item).trim())
      .filter((item) => item.length > 0);
  }

  return [];
}

/**
 * Create backend payload for data source creation
 * Complete shape ready for POST to /api/rag/data-sources
 */
export function createDataSourcePayload(
  sourceType: string,
  connectorId: string,
  formData: DynamicFormData,
  schema: DynamicFormSchema,
  additionalData?: {
    name?: string;
    classification?: string;
    ownerEmails?: string[];
  },
): Record<string, unknown> {
  const scope = formatScope(formData, schema, sourceType);

  return {
    connector_id: connectorId,
    source_type: sourceType,
    scope,
    config: formData, // Full config stored for reference
    ...additionalData, // name, classification, ownerEmails if provided
  };
}

/**
 * Parse backend ui_config JSON and normalize it to DynamicFormField[]
 */
export function normalizeUIConfig(rawConfig: UIConfigRaw): DynamicFormSchema {
  // Handle any backend-specific transformations here
  // For now, mostly pass-through but ensure required fields have defaults

  const fields = Array.isArray(rawConfig.fields)
    ? rawConfig.fields.map((field: any) => ({
        ...field,
        required: field.required !== false, // Default to true if not specified
        type: field.type || "text", // Default to text if not specified
      }))
    : [];

  const metadata = Array.isArray(rawConfig.metadata)
    ? rawConfig.metadata.map((item: any) => ({
        ...item,
        value: item.value == null ? "" : String(item.value),
      }))
    : [];

  return {
    ...rawConfig,
    metadata,
    fields,
  };
}
