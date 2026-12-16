'use client';

import { FC, useCallback, useEffect, useRef } from 'react';
import { type Control, useController } from 'react-hook-form';
import {
  Autocomplete,
  Box,
  Callout,
  Checkbox,
  DatePicker,
  FileUploader,
  Paragraph,
  Select,
  Switch,
  TextField,
} from '@okta/odyssey-react-mui';
import { styles } from './HitlFormCard.styles';
import { formFieldValueToText } from '../../../../lib/hitlForm';
import { MarkdownRenderer } from '../Response/MarkdownRenderer';
import type { HitlFormField as HitlFormFieldType } from '../../../../types';

/**
 * A field's edit-time value. Everything is serialized to a plain string (or
 * array of strings) before it goes into `form_values` — see toFormValueText.
 */
export type FieldValue = string | string[] | boolean;

export type FieldFormValues = Record<string, FieldValue>;

export interface FieldRendererProps {
  field: HitlFormFieldType;
  control: Control<FieldFormValues>;
  disabled?: boolean;
}

/** Static label + value row — used for readonly fields regardless of mode. */
const ReadonlyRow: FC<{ field: HitlFormFieldType }> = ({ field }) => (
  <Box sx={styles.row}>
    {field.label && <Paragraph>{field.label}</Paragraph>}
    <Box sx={styles.value}>
      <Paragraph>{formatReadonlyValue(field)}</Paragraph>
    </Box>
  </Box>
);

function formatReadonlyValue(field: HitlFormFieldType): string {
  return formFieldValueToText(field, field.value ?? null);
}

/** Serializes any field's edit-time value to the plain-string shape the wire
 * contract's `form_values: Record<string,string>` expects. */
export function toFormValueString(
  value: FieldValue | null | undefined
): string {
  if (value == null) return '—';
  if (Array.isArray(value)) return value.join(', ');
  if (typeof value === 'boolean') return value ? 'Yes' : 'No';
  // For ISO datetime strings (e.g., "2026-07-28T18:30:00.000Z"), strip the time
  // and timezone portion to display only the date part. Actual timezone conversion
  // to user's local date happens in formatDateValue (for DatePickerField).
  // Use regex to detect ISO 8601 datetime format (YYYY-MM-DDT...) to avoid
  // truncating non-date strings that happen to contain 'T'.
  if (typeof value === 'string' && /^\d{4}-\d{2}-\d{2}T/.test(value)) {
    return value.split('T')[0];
  }
  return value;
}

/** The initial edit-time value for a field, derived from its `value` (if the
 * backend pre-filled one) or a type-appropriate empty default. */
export function initialFieldValue(field: HitlFormFieldType): FieldValue {
  if (
    field.component_type === 'toggle' ||
    field.component_type === 'checkbox'
  ) {
    return field.value === true;
  }
  if (field.component_type === 'multi_select') {
    return Array.isArray(field.value) ? field.value : [];
  }
  return typeof field.value === 'string' ? field.value : '';
}

/**
 * A single RHF validation rule covering both scalar and array field values —
 * the built-in `required: true` shorthand only catches `undefined`/`null`/
 * `''`, so an empty array (multi_select with nothing picked) would silently
 * pass. Booleans (toggle) are always "answered" either way, so never fail.
 */
function requiredRule(field: HitlFormFieldType) {
  if (!field.required) return undefined;
  return {
    validate: (value: FieldValue) => {
      if (typeof value === 'boolean') {
        return field.component_type === 'checkbox'
          ? value || 'This field is required'
          : true;
      }
      if (Array.isArray(value))
        return value.length > 0 || 'This field is required';
      return value.trim().length > 0 || 'This field is required';
    },
  };
}

const InputText: FC<FieldRendererProps> = ({ field, control, disabled }) => {
  const { field: rhf, fieldState } = useController({
    name: field.id,
    control,
    rules: requiredRule(field),
  });
  return (
    <TextField
      label={field.label}
      value={typeof rhf.value === 'string' ? rhf.value : ''}
      onChange={(e) => rhf.onChange(e.target.value)}
      onBlur={rhf.onBlur}
      isDisabled={disabled}
      isOptional={!field.required}
      isFullWidth
      errorMessage={fieldState.error?.message}
    />
  );
};

const InputTextarea: FC<FieldRendererProps> = ({
  field,
  control,
  disabled,
}) => {
  const { field: rhf, fieldState } = useController({
    name: field.id,
    control,
    rules: requiredRule(field),
  });
  return (
    <TextField
      label={field.label}
      value={typeof rhf.value === 'string' ? rhf.value : ''}
      onChange={(e) => rhf.onChange(e.target.value)}
      onBlur={rhf.onBlur}
      isDisabled={disabled}
      isOptional={!field.required}
      isMultiline
      isFullWidth
      errorMessage={fieldState.error?.message}
    />
  );
};

const SelectField: FC<FieldRendererProps> = ({ field, control, disabled }) => {
  const { field: rhf, fieldState } = useController({
    name: field.id,
    control,
    rules: requiredRule(field),
  });
  return (
    <Select
      label={field.label}
      value={typeof rhf.value === 'string' ? rhf.value : ''}
      options={(field.options ?? []).map((o) => ({
        text: o.label,
        value: o.value,
      }))}
      onChange={(e) => rhf.onChange(e.target.value as string)}
      isDisabled={disabled}
      isOptional={!field.required}
      isFullWidth
      errorMessage={fieldState.error?.message}
    />
  );
};

const MultiSelectField: FC<FieldRendererProps> = ({
  field,
  control,
  disabled,
}) => {
  const { field: rhf, fieldState } = useController({
    name: field.id,
    control,
    rules: requiredRule(field),
  });
  const options = field.options ?? [];
  const labelToValue = new Map(
    options.map((option) => [option.label, option.value])
  );
  const valueToLabel = new Map(
    options.map((option) => [option.value, option.label])
  );
  const selectedValues = Array.isArray(rhf.value)
    ? rhf.value.map((value) => String(value))
    : [];
  const selectedLabels = selectedValues.map(
    (value) => valueToLabel.get(value) ?? value
  );
  return (
    <Autocomplete
      label={field.label}
      hasMultipleChoices
      options={options.map((option) => option.label)}
      value={selectedLabels}
      onChange={(_event, selected) => {
        const selectedLabels = Array.isArray(selected)
          ? (selected as string[])
          : [];
        rhf.onChange(
          selectedLabels.map((label) => labelToValue.get(label) ?? label)
        );
      }}
      isDisabled={disabled}
      isFullWidth
      errorMessage={fieldState.error?.message}
    />
  );
};

const LookupField: FC<FieldRendererProps> = ({ field, control, disabled }) => {
  const { field: rhf, fieldState } = useController({
    name: field.id,
    control,
    rules: requiredRule(field),
  });
  const options = field.options ?? [];
  const labelToValue = new Map(
    options.map((option) => [option.label, option.value])
  );
  const valueToLabel = new Map(
    options.map((option) => [option.value, option.label])
  );
  const selectedValue = typeof rhf.value === 'string' ? rhf.value : '';
  const selectedLabel = selectedValue
    ? (valueToLabel.get(selectedValue) ?? selectedValue)
    : null;
  return (
    // TODO: static `options` only — wiring a real searchable lookup (e.g.
    // remote-typeahead against a reference table) is out of scope for this
    // pass; the RFD doesn't specify that contract yet.
    <Autocomplete
      label={field.label}
      options={options.map((option) => option.label)}
      value={selectedLabel}
      onChange={(_event, selected) => {
        const selectedLabel = (selected as string) ?? '';
        rhf.onChange(labelToValue.get(selectedLabel) ?? selectedLabel);
      }}
      isDisabled={disabled}
      isCustomValueAllowed
      isFullWidth
      errorMessage={fieldState.error?.message}
    />
  );
};

const ToggleField: FC<FieldRendererProps> = ({ field, control, disabled }) => {
  const { field: rhf } = useController({ name: field.id, control });
  return (
    <Box sx={styles.switchControl}>
      <Switch
        label={field.label}
        value={field.id}
        isChecked={rhf.value === true}
        onChange={({ checked }) => rhf.onChange(checked)}
        isDisabled={disabled}
      />
    </Box>
  );
};

const CheckboxField: FC<FieldRendererProps> = ({
  field,
  control,
  disabled,
}) => {
  const { field: rhf } = useController({
    name: field.id,
    control,
    rules: requiredRule(field),
  });
  return (
    <Checkbox
      label={field.label}
      value={field.id}
      isChecked={rhf.value === true}
      onChange={(_event, checked) => rhf.onChange(checked)}
      isDisabled={disabled}
      isRequired={field.required}
    />
  );
};

const DatePickerField: FC<FieldRendererProps> = ({
  field,
  control,
  disabled,
}) => {
  const { field: rhf, fieldState } = useController({
    name: field.id,
    control,
    rules: requiredRule(field),
  });

  // Get the user's local timezone for proper date conversion
  const userTimeZone = Intl.DateTimeFormat().resolvedOptions().timeZone;

  // Convert values to YYYY-MM-DD format in user's local timezone.
  // Odyssey DatePicker has a known behavior: when a user selects a date (e.g., July 16),
  // it returns an ISO datetime string in UTC time (e.g., "2026-07-15T18:30:00.000Z").
  // We parse this UTC timestamp and extract the date as it appears in the user's local
  // timezone, which correctly represents the date they selected in their timezone.
  const formatDateValue = (value: unknown): string => {
    if (!value) return '';
    const locale = navigator.language || 'en-US';

    if (typeof value === 'string') {
      // Detect ISO 8601 datetime format (YYYY-MM-DDT...) to avoid treating
      // arbitrary strings containing 'T' as dates.
      if (/^\d{4}-\d{2}-\d{2}T/.test(value)) {
        try {
          // ISO datetime string: parse as UTC and convert to user's local date
          const d = new Date(value);

          // Validate the date is actually valid (not NaN)
          if (isNaN(d.getTime())) {
            return value; // Return as-is if invalid
          }

          const parts = new Intl.DateTimeFormat(locale, {
            year: 'numeric',
            month: '2-digit',
            day: '2-digit',
            timeZone: userTimeZone,
          }).formatToParts(d);

          const year = parts.find((p) => p.type === 'year')?.value;
          const month = parts.find((p) => p.type === 'month')?.value;
          const day = parts.find((p) => p.type === 'day')?.value;

          return `${year}-${month}-${day}`;
        } catch {
          // If parsing or formatting fails, return the original value
          return value;
        }
      }
      return value;
    }

    if (value instanceof Date) {
      // Validate date is actually valid (not Invalid Date)
      if (isNaN(value.getTime())) {
        return '';
      }
      // Use Intl.DateTimeFormat to ensure YYYY-MM-DD format consistently,
      // including ASCII digits (latn) regardless of locale.
      const parts = new Intl.DateTimeFormat(locale, {
        year: 'numeric',
        month: '2-digit',
        day: '2-digit',
        timeZone: userTimeZone,
        numberingSystem: 'latn',
      }).formatToParts(value);

      const year = parts.find((p) => p.type === 'year')?.value;
      const month = parts.find((p) => p.type === 'month')?.value;
      const day = parts.find((p) => p.type === 'day')?.value;

      return `${year}-${month}-${day}`;
    }

    return String(value);
  };

  return (
    <DatePicker
      label={field.label}
      value={typeof rhf.value === 'string' && rhf.value ? rhf.value : undefined}
      onInputChange={(next) => rhf.onChange(formatDateValue(next))}
      onCalendarDateChange={({ value }) => rhf.onChange(formatDateValue(value))}
      timeZone={userTimeZone}
      isDisabled={disabled}
      isOptional={!field.required}
      errorMessage={fieldState.error?.message}
    />
  );
};

// Module-level constant — FileUploader's internal effect depends on
// `acceptedFileTypes` by reference; a fresh `[]` on every render (its own
// default when the prop is omitted) re-fires that effect every render,
// which calls its `onChange` and loops forever through our own setState.
const ACCEPTED_FILE_TYPES: string[] = [];

const FileUploadField: FC<FieldRendererProps> = ({
  field,
  control,
  disabled,
}) => {
  const { field: rhf } = useController({
    name: field.id,
    control,
    rules: requiredRule(field),
  });
  // FileUploader's internal effect is keyed on `[filesToUpload, onChange]` —
  // a fresh inline callback every render makes that effect refire, which
  // calls onChange again, which re-renders us, forever. `onChangeRef` lets
  // us hand FileUploader one callback whose identity never changes, while
  // still always calling the latest handler. RHF's own `field.onChange` is
  // expected to be stable already, but this stays as a defensive guard.
  const onChangeRef = useRef(rhf.onChange);
  useEffect(() => {
    onChangeRef.current = rhf.onChange;
  }, [rhf.onChange]);
  const stableOnChange = useCallback(
    (files: File[]) => onChangeRef.current(files.map((f) => f.name)),
    []
  );

  return (
    // form_values only carries strings — an uploaded file is represented by
    // its filename(s) until a real upload endpoint exists (not specified by
    // the RFD).
    <FileUploader
      label={field.label}
      variant="button"
      type="single"
      acceptedFileTypes={ACCEPTED_FILE_TYPES}
      isDisabled={disabled}
      isFullWidth
      onChange={stableOnChange}
    />
  );
};

const InfoBanner: FC<{ field: HitlFormFieldType }> = ({ field }) => (
  <Callout
    severity="info"
    text={formatReadonlyValue(field)}
    title={field.label || undefined}
  />
);

const MarkdownField: FC<{ field: HitlFormFieldType }> = ({ field }) => (
  <Box sx={styles.row}>
    {field.label && <Paragraph>{field.label}</Paragraph>}
    <Box sx={styles.value}>
      <MarkdownRenderer>{String(field.value ?? '')}</MarkdownRenderer>
    </Box>
  </Box>
);

export const HitlFormField: FC<{
  field: HitlFormFieldType;
  mode: 'view' | 'edit';
  control: Control<FieldFormValues>;
  disabled?: boolean;
}> = ({ field, mode, control, disabled }) => {
  if (field.component_type === 'info_banner') {
    return <InfoBanner field={field} />;
  }
  if (field.component_type === 'markdown') {
    return <MarkdownField field={field} />;
  }
  if (mode === 'view' || field.readonly) {
    return <ReadonlyRow field={field} />;
  }
  // An explicit switch (rather than a component-type → component lookup used
  // as a dynamic JSX tag) so each case is a literal, statically-analyzable
  // element — required for the project's React Compiler tooling. Unknown
  // types fall through to InputText per the wire contract's rendering rule
  // ("render unknown component_type as input_text"), keeping this
  // forward-compatible with component types added server-side without a
  // client release.
  const props = { field, control, disabled };
  let controlElement;
  switch (field.component_type) {
    case 'input_textarea':
      controlElement = <InputTextarea {...props} />;
      break;
    case 'select':
      controlElement = <SelectField {...props} />;
      break;
    case 'toggle':
      controlElement = <ToggleField {...props} />;
      break;
    case 'checkbox':
      controlElement = <CheckboxField {...props} />;
      break;
    case 'date_picker':
      controlElement = <DatePickerField {...props} />;
      break;
    case 'lookup':
      controlElement = <LookupField {...props} />;
      break;
    case 'multi_select':
      controlElement = <MultiSelectField {...props} />;
      break;
    case 'file_upload':
      controlElement = <FileUploadField {...props} />;
      break;
    case 'input_text':
    default:
      controlElement = <InputText {...props} />;
  }
  return <Box sx={styles.formControl}>{controlElement}</Box>;
};
