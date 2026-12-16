import { Fragment } from "react";
import {
  Checkbox,
  Paragraph,
  Select,
  Subordinate,
  TextField,
} from "@okta/odyssey-react-mui";
import { SearchableMultiSelect } from "@/components/common/searchable-multi-select";
import type { DynamicFormField } from "@/types/dynamic-forms";
import { isFieldVisible } from "@/lib/form-validators";
import { dataSourceEditorTranslations as t } from "../translations";
import { ChipListInput } from "@/components/common/chip-list-input/ChipListInput";
import {
  getConnectorConfigValue,
  isMultiChoiceField,
  toConnectorConfigValue,
} from "./source-system-config";

type ConnectorFieldsProps = {
  // Keys where at least one must be filled. Each field in the group is optional
  // on its own, so the group carries one note naming the choice instead.
  atLeastOneKeys?: string[];
  // Connector-supplied wording for that note (ui_config validation.message).
  atLeastOneMessage?: string;
  fields: DynamicFormField[];
  formData: Record<string, string>;
  errors?: Record<string, string>;
  onChange: (key: string, value: string) => void;
};

// Renders one connector field with Odyssey controls. The field `type` comes
// from the backend ui_config, so each connector gets the controls the design
// shows for it (lists for IDs/URLs, multi-select for object types, etc.).
// Fields whose `dependsOn` condition is unmet are not rendered. validateForm
// applies the same check, so a hidden field never blocks Next.
export function ConnectorFields({
  atLeastOneKeys = [],
  atLeastOneMessage,
  fields,
  formData,
  errors,
  onChange,
}: ConnectorFieldsProps) {
  const visibleFields = fields.filter((field) =>
    isFieldVisible(field, formData),
  );
  const groupFields = visibleFields.filter((field) =>
    atLeastOneKeys.includes(field.key),
  );
  // With several fields the group is a choice: each is optional and one note
  // names the choice. A group of one visible field is simply required.
  const isChoice = groupFields.length > 1;

  return (
    <>
      {visibleFields.map((field) => {
        const isInGroup = atLeastOneKeys.includes(field.key);
        return (
          <Fragment key={field.key}>
            {isChoice && field === groupFields[0] ? (
              <Subordinate>
                {atLeastOneMessage?.trim() ||
                  t.source.atLeastOne(
                    formatChoice(groupFields.map((item) => item.label)),
                  )}
              </Subordinate>
            ) : null}
            <ConnectorField
              errorMessage={errors?.[field.key]}
              field={field}
              formData={formData}
              isRequired={isInGroup ? !isChoice : field.required}
              onChange={onChange}
            />
          </Fragment>
        );
      })}
    </>
  );
}

// "Site ID or Page URL"; "A, B, or C" for longer groups.
function formatChoice(labels: string[]): string {
  return new Intl.ListFormat("en", { type: "disjunction" }).format(labels);
}

function ConnectorField({
  field,
  formData,
  errorMessage,
  isRequired,
  onChange,
}: {
  field: DynamicFormField;
  formData: Record<string, string>;
  errorMessage?: string;
  isRequired: boolean;
  onChange: (key: string, value: string) => void;
}) {
  const value = getConnectorConfigValue(field, formData);

  // Instance values such as a connector's base URL are set at connector level, so
  // they are shown as read-only values and never sent back as edits.
  if (field.type === "display" || field.readOnly) {
    return (
      <div>
        <Subordinate>{field.label}</Subordinate>
        <Paragraph>{String(value ?? "") || "—"}</Paragraph>
      </div>
    );
  }

  if (field.type === "add-list" || field.type === "bulk-list") {
    return (
      <ListField
        errorMessage={errorMessage}
        field={field}
        isRequired={isRequired}
        items={Array.isArray(value) ? (value as string[]) : []}
        onChange={(items) =>
          onChange(field.key, toConnectorConfigValue(field, items))
        }
      />
    );
  }

  // One control for every multi-choice field: search, a checkbox per option, and
  // free-text entry when the connector sets allowCustom. Options show by label;
  // the stored value is the option's value. When the value differs from the
  // label (e.g. a sitemap URL behind "Rewards — United States"), it is shown
  // under the label so users can see exactly what will be ingested.
  if (isMultiChoiceField(field)) {
    return (
      <SearchableMultiSelect
        errorMessage={errorMessage}
        hint={field.description}
        isCustomValueAllowed={!!field.allowCustom}
        isOptional={!isRequired}
        label={field.label}
        onChange={(values) =>
          onChange(field.key, toConnectorConfigValue(field, values))
        }
        options={(field.options ?? []).map((option) => ({
          description:
            option.description ||
            (option.value !== option.label ? option.value : undefined),
          label: option.label,
          value: option.value,
        }))}
        placeholder={field.placeholder}
        value={Array.isArray(value) ? (value as string[]) : []}
      />
    );
  }

  if (field.type === "checkbox") {
    return (
      <Checkbox
        hint={field.description}
        isChecked={formData[field.key] === "true"}
        label={field.label}
        onChange={(event) =>
          onChange(field.key, event.target.checked ? "true" : "false")
        }
        value={field.key}
      />
    );
  }

  if (field.type === "select" && field.options?.length) {
    return (
      <Select
        errorMessage={errorMessage}
        hint={field.description}
        isFullWidth
        isOptional={!isRequired}
        label={field.label}
        onChange={(event) => onChange(field.key, event.target.value as string)}
        options={field.options.map((option) => ({
          text: option.label,
          value: option.value,
        }))}
        value={String(value ?? "")}
      />
    );
  }

  return (
    <TextField
      errorMessage={errorMessage}
      hint={field.description}
      isFullWidth
      isMultiline={field.type === "textarea"}
      isOptional={!isRequired}
      label={field.label}
      onChange={(event) => onChange(field.key, event.target.value)}
      placeholder={field.placeholder}
      value={String(value ?? "")}
    />
  );
}

function ListField({
  field,
  isRequired,
  items,
  errorMessage,
  onChange,
}: {
  field: DynamicFormField;
  isRequired: boolean;
  items: string[];
  errorMessage?: string;
  onChange: (items: string[]) => void;
}) {
  return (
    <ChipListInput
      addLabel={t.source.addItem()}
      uploadLabel={t.source.uploadCsv()}
      allowCsvUpload
      errorMessage={errorMessage}
      hint={field.description}
      isOptional={!isRequired}
      items={items}
      label={field.label}
      onChange={onChange}
      placeholder={field.itemPlaceholder ?? field.placeholder}
    />
  );
}
