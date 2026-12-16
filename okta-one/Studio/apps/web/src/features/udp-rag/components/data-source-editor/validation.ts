import { validateForm } from "@/lib/form-validators";
import type {
  DynamicFormField,
  DynamicFormSchema,
} from "@/types/dynamic-forms";
import type { SourceField, SourceTypeOption, WizardData } from "./types";

// Field-level messages keyed by the wizard field they belong to. Connector
// config errors are keyed by connector field key so each input shows its own.
export type DataSourceFieldErrors = {
  name?: string;
  sourceType?: string;
  sourceConfig?: Record<string, string>;
  classification?: string;
  ownerEmails?: string;
};

// Maps a connector ui_config field to the dynamic-form shape validateForm
// understands. Used only until the live connector schema has loaded.
function fallbackSchemaFields(
  fields: readonly SourceField[],
): DynamicFormField[] {
  // Keeps the list limits (minItems/maxItems) so an oversized or undersized list
  // is rejected here too, even before the source step has loaded the schema.
  return fields.map((field) => ({
    key: field.key,
    label: field.label,
    type: (field.type ?? "text") as DynamicFormField["type"],
    required: field.required !== false,
    placeholder: field.placeholder,
    default: field.default,
    csvDelimiter: field.csvDelimiter,
    minItems: field.minItems,
    maxItems: field.maxItems,
    validations: field.validations,
    dependsOn: field.dependsOn,
  }));
}

export function validateDefineStep(
  data: WizardData,
  messages: { nameRequired: string },
): DataSourceFieldErrors {
  return data.name.trim() ? {} : { name: messages.nameRequired };
}

// A selected type must exist in the loaded connector list. Before the connectors
// query settles the list is empty, so an edit must not validate against nothing.
export function validateSourceSystemStep(
  data: WizardData,
  sourceTypes: readonly SourceTypeOption[],
  messages: { sourceTypeRequired: string; connectorUnavailable: string },
): DataSourceFieldErrors {
  if (!data.sourceType || !data.dbDataSourceType) {
    return { sourceType: messages.sourceTypeRequired };
  }
  if (!sourceTypes.some((s) => s.value === data.sourceType)) {
    return { sourceType: messages.connectorUnavailable };
  }
  return {};
}

export function validateConfigureDataAccessStep(
  data: WizardData,
  sourceTypes: readonly SourceTypeOption[],
  connectorSchema: DynamicFormSchema | undefined,
): DataSourceFieldErrors {
  const selectedSource = sourceTypes.find((s) => s.value === data.sourceType);
  const schema: DynamicFormSchema =
    connectorSchema && connectorSchema.fields.length > 0
      ? connectorSchema
      : {
          fields: fallbackSchemaFields(selectedSource?.fields ?? []),
          validation: selectedSource?.uiConfig?.validation,
        };

  const validation = validateForm(schema, data.sourceConfig);
  if (validation.valid) return {};

  return {
    sourceConfig: Object.fromEntries(
      validation.errors.map((error) => [error.field, error.message]),
    ),
  };
}

export function validateClassificationStep(
  data: WizardData,
  messages: { classificationRequired: string },
): DataSourceFieldErrors {
  return data.classification
    ? {}
    : { classification: messages.classificationRequired };
}

export function validateOwnershipStep(
  data: WizardData,
  messages: { ownersRequired: string },
): DataSourceFieldErrors {
  return data.ownerEmails.length > 0
    ? {}
    : { ownerEmails: messages.ownersRequired };
}

export function hasFieldErrors(errors: DataSourceFieldErrors): boolean {
  return Boolean(
    errors.name ||
    errors.sourceType ||
    errors.classification ||
    errors.ownerEmails ||
    Object.keys(errors.sourceConfig ?? {}).length > 0,
  );
}
