/**
 * Form Validation Utilities
 * Handles field-level and form-level validation using rules defined in DynamicFormField
 */

import type {
  DynamicFormField,
  DynamicFormSchema,
  DynamicFormData,
  ValidationRule,
  FieldError,
  FormValidationResult,
} from "@/types/dynamic-forms";

/**
 * Email validation regex
 */
const EMAIL_REGEX = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

/**
 * URL validation regex - basic check
 */
const URL_REGEX = /^https?:\/\/.+/i;

/**
 * UUID validation regex (v4)
 */
const UUID_REGEX =
  /^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i;

/**
 * Validate a single field value against its validation rules
 * Returns error message if invalid, undefined if valid
 */
export function validateField(
  field: DynamicFormField,
  value: unknown,
  formData?: DynamicFormData,
): string | undefined {
  if (field.type === "display") {
    return undefined;
  }

  // Check required first, but allow custom message from validations
  if (field.required && isEmpty(value)) {
    // Check if there's a custom required rule message
    if (field.validations) {
      for (const rule of field.validations) {
        if (rule.type === "required") {
          return rule.message;
        }
      }
    }
    // Fallback to default message if no custom rule defined
    return `${field.label} is required`;
  }

  // If not required and empty, skip other validations
  if (isEmpty(value)) {
    return undefined;
  }

  // Run through validation rules
  if (field.validations) {
    for (const rule of field.validations) {
      const error = validateRule(value, rule, field.label);
      if (error) return error;
    }
  }

  // Type-specific validation based on field type
  switch (field.type) {
    case "text": {
      const strValue = String(value);

      // Text fields can still represent email/url semantics via key/label hints.
      const keyOrLabel = `${field.key} ${field.label}`.toLowerCase();
      if (/\bemail\b/.test(keyOrLabel) && !EMAIL_REGEX.test(strValue)) {
        return `${field.label} must be a valid email address`;
      }
      if (/\burl\b/.test(keyOrLabel) && !URL_REGEX.test(strValue)) {
        return `${field.label} must be a valid URL (https://...)`;
      }
      break;
    }
    case "add-list":
    case "bulk-list": {
      const items = Array.isArray(value) ? value : [];
      if (field.minItems !== undefined && items.length < field.minItems) {
        return `${field.label} must have at least ${field.minItems} item(s)`;
      }
      if (field.maxItems !== undefined && items.length > field.maxItems) {
        return `${field.label} can have at most ${field.maxItems} item(s)`;
      }
      break;
    }
  }

  return undefined;
}

/**
 * Validate a single rule against a value
 */
function validateRule(
  value: unknown,
  rule: ValidationRule,
  fieldLabel: string,
): string | undefined {
  const strValue = String(value);

  switch (rule.type) {
    case "required":
      return isEmpty(value) ? rule.message : undefined;

    case "email":
      return !EMAIL_REGEX.test(strValue) ? rule.message : undefined;

    case "url":
      return !URL_REGEX.test(strValue) ? rule.message : undefined;

    case "uuid":
      return !UUID_REGEX.test(strValue) ? rule.message : undefined;

    case "pattern": {
      let regex: RegExp;

      // Handle both RegExp and string pattern values
      if (rule.value instanceof RegExp) {
        regex = rule.value;
      } else if (typeof rule.value === "string") {
        // Guard against invalid regex patterns
        try {
          regex = new RegExp(rule.value);
        } catch (e) {
          // Log error but don't crash; skip validation for malformed patterns
          console.warn(
            `Invalid regex pattern in validation rule: ${rule.value}`,
            e,
          );
          return undefined;
        }
      } else {
        // Pattern value is neither RegExp nor string; skip validation
        console.warn(
          `Pattern validation rule has invalid value type: ${typeof rule.value}`,
        );
        return undefined;
      }

      return !regex.test(strValue) ? rule.message : undefined;
    }

    case "min-length": {
      const minLength = typeof rule.value === "number" ? rule.value : 0;
      return strValue.length < minLength ? rule.message : undefined;
    }

    case "max-length": {
      const maxLength = typeof rule.value === "number" ? rule.value : Infinity;
      return strValue.length > maxLength ? rule.message : undefined;
    }

    case "custom":
      // Custom validators would be looked up elsewhere
      return undefined;

    default:
      return undefined;
  }
}

/**
 * Check if a value is empty
 */
function isEmpty(value: unknown): boolean {
  if (value === null || value === undefined) return true;
  if (typeof value === "string") return value.trim().length === 0;
  if (Array.isArray(value)) return value.length === 0;
  if (typeof value === "object" && Object.keys(value).length === 0) return true;
  return false;
}

/**
 * Check if field should be visible based on dependencies
 */
export function isFieldVisible(
  field: DynamicFormField,
  formData: DynamicFormData,
): boolean {
  if (!field.dependsOn) return true;

  const { field: depField, condition, value: depValue } = field.dependsOn;
  const fieldValue = formData[depField];

  switch (condition) {
    case "equals":
      return fieldValue === depValue;
    case "contains":
      if (Array.isArray(fieldValue) && typeof depValue === "string") {
        return fieldValue.includes(depValue);
      }
      if (typeof fieldValue === "string" && typeof depValue === "string") {
        return fieldValue.includes(depValue);
      }
      return false;
    case "empty":
      return isEmpty(fieldValue);
    case "not-empty":
      return !isEmpty(fieldValue);
    default:
      return true;
  }
}

/**
 * Validate a single field and return error if any
 */
export function getFieldError(
  field: DynamicFormField,
  value: unknown,
  formData?: DynamicFormData,
): FieldError | undefined {
  const message = validateField(field, value, formData);
  if (!message) return undefined;

  return {
    field: field.key,
    message,
    type: field.required && isEmpty(value) ? "required" : "custom",
  };
}

/**
 * Validate entire form
 */
export function validateForm(
  schema: DynamicFormSchema,
  data: DynamicFormData,
): FormValidationResult {
  const errors: FieldError[] = [];

  const splitListValue = (value: unknown): string[] => {
    if (Array.isArray(value)) {
      return value
        .map((item) => String(item).trim())
        .filter((item) => item.length > 0);
    }

    if (typeof value === "string") {
      return value
        .split(/[\n,]/)
        .map((item) => item.trim())
        .filter((item) => item.length > 0);
    }

    return [];
  };

  const normalizeFieldValue = (
    field: DynamicFormField,
    value: unknown,
  ): unknown => {
    if (
      field.type === "add-list" ||
      field.type === "bulk-list" ||
      field.type === "multiselect"
    ) {
      return splitListValue(value);
    }
    return value;
  };

  for (const field of schema.fields) {
    // Skip validation for hidden fields (conditional visibility)
    if (!isFieldVisible(field, data)) {
      continue;
    }

    const rawValue = data[field.key];
    const normalizedValue = normalizeFieldValue(field, rawValue);
    const error = getFieldError(field, normalizedValue, data);
    if (error) {
      errors.push(error);
    }
  }

  // Schema-level cross-field rule: at least one value among a set of fields.
  // Only consider visible fields (respect conditional visibility).
  const atLeastOneFields = schema.validation?.at_least_one ?? [];
  if (atLeastOneFields.length > 0) {
    const hasAnyValue = atLeastOneFields.some((fieldKey) => {
      const field = schema.fields.find((f) => f.key === fieldKey);
      const value = data[fieldKey];

      // Skip hidden fields
      if (field && !isFieldVisible(field, data)) {
        return false;
      }

      if (!field) return !isEmpty(value);

      const normalizedValue = normalizeFieldValue(field, value);
      return !isEmpty(normalizedValue);
    });

    if (!hasAnyValue) {
      errors.push({
        field: atLeastOneFields[0],
        message:
          schema.validation?.message ||
          `At least one of ${atLeastOneFields.join(", ")} is required`,
        type: "custom",
      });
    }
  }

  return {
    valid: errors.length === 0,
    errors,
  };
}

/**
 * List field specific validators
 */

/**
 * Parse bulk-list CSV/newline separated values into array
 */
export function parseBulkList(
  input: string,
  delimiter: string = "\n",
): string[] {
  if (!input || !input.trim()) return [];

  const primaryDelimiterRegex = delimiter === "\n" ? /\r?\n/ : delimiter;

  let items = input
    .split(primaryDelimiterRegex)
    .map((item) => item.trim())
    .filter((item) => item.length > 0);

  // If primary delimiter yielded a single item, try common fallback delimiters.
  if (items.length === 1) {
    const raw = items[0];

    // If comma is primary, try newline; if newline is primary, try comma.
    // For any custom delimiter, try both.
    const fallbackRegexes =
      delimiter === ","
        ? [/\r?\n/]
        : delimiter === "\n"
          ? [/,/]
          : [/,/, /\r?\n/];

    for (const regex of fallbackRegexes) {
      if (!regex.test(raw)) continue;
      items = raw
        .split(regex)
        .map((item) => item.trim())
        .filter((item) => item.length > 0);
      if (items.length > 1) break;
    }
  }

  return items;
}

/**
 * Validate UUID list (for Spot IDs, etc.)
 */
export function validateUUIDList(items: string[]): {
  valid: boolean;
  errors: Record<number, string>;
} {
  const errors: Record<number, string> = {};

  for (let i = 0; i < items.length; i++) {
    if (!UUID_REGEX.test(items[i])) {
      errors[i] = `Invalid UUID format: ${items[i]}`;
    }
  }

  return {
    valid: Object.keys(errors).length === 0,
    errors,
  };
}

/**
 * Validate URL list (for sitemap URLs, page URLs)
 */
export function validateURLList(items: string[]): {
  valid: boolean;
  errors: Record<number, string>;
} {
  const errors: Record<number, string> = {};

  for (let i = 0; i < items.length; i++) {
    if (!URL_REGEX.test(items[i])) {
      errors[i] = `Invalid URL: ${items[i]}`;
    }
  }

  return {
    valid: Object.keys(errors).length === 0,
    errors,
  };
}

/**
 * Create a validator for a specific field type
 */
export function getFieldTypeValidator(fieldKey: string, fieldType: string) {
  const validators: Record<
    string,
    (value: string[]) => { valid: boolean; errors: Record<number, string> }
  > = {
    "highspot-spot-ids": validateUUIDList,
    urls: validateURLList,
  };

  return validators[`${fieldKey}`] || validators[fieldType];
}
