import {
  HitlForm,
  HitlFormField,
  HitlFormAction,
  HitlApproval,
} from '../frontend-mock-lib/types';

function normalizeFormActions(form: HitlForm): HitlFormAction[] | undefined {
  return form.actions ?? form.form_actions;
}

export function normalizeHitlForm(form: HitlForm): HitlForm {
  const actions = normalizeFormActions(form);
  return {
    ...form,
    ...(actions ? { actions } : {}),
  };
}

function fieldIdFromLabel(label: string, index: number): string {
  const id = label
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, '_')
    .replace(/^_+|_+$/g, '');
  return id || `field_${index + 1}`;
}

function parseLegacyApprovalFields(content: string): HitlFormField[] {
  return content
    .split('\n')
    .map((line) => line.trim().match(/^-\s+\**([^:*]+)\**:\s*(.+)$/))
    .filter((match): match is RegExpMatchArray => Boolean(match))
    .map((match, index) => {
      const label = match[1].trim();
      const value = match[2].replace(/\*\*/g, '').trim();
      return {
        id: fieldIdFromLabel(label, index),
        component_type: 'input_text',
        label,
        value,
        readonly: true,
      };
    });
}

export function legacyHitlToForm(
  hitl: HitlApproval,
  content: string
): HitlForm | null {
  if (hitl.form) return normalizeHitlForm(hitl.form);
  if (!hitl.decisions?.length) return null;

  const fields = parseLegacyApprovalFields(content);
  const fallbackFields: HitlFormField[] = hitl.summary
    ? [
        {
          id: 'summary',
          component_type: 'input_textarea',
          label: 'Summary',
          value: hitl.summary,
          readonly: true,
        },
      ]
    : [];

  const actions = hitl.decisions.map((decision) => {
    const normalized = decision.toLowerCase();
    return {
      id: normalized,
      label:
        normalized === 'approve'
          ? 'Approve'
          : normalized === 'reject'
            ? 'Reject'
            : decision,
      action: normalized,
      ...(normalized === 'approve' ? { variant: 'primary' as const } : {}),
    };
  });

  return {
    title: hitl.title || 'Review action',
    description: hitl.summary || null,
    fields: fields.length ? fields : fallbackFields,
    actions,
  };
}

export function formFieldValueToText(
  field: HitlFormField,
  value: unknown
): string {
  if (value == null || value === '') return 'None';
  if (Array.isArray(value)) {
    const labels = value.map((entry) => formFieldValueToText(field, entry));
    return labels.length ? labels.join(', ') : 'None';
  }
  if (typeof value === 'boolean') return value ? 'Yes' : 'No';

  const text = String(value);
  const option = field.options?.find(
    (candidate) => candidate.value === text || candidate.label === text
  );
  return option?.label ?? text;
}

/**
 * Renders submitted `form_values` into human-readable text for the optimistic
 * chat bubble.
 */
export function formValuesToText(
  form: HitlForm,
  values: Record<string, string>
): string {
  const lines = form.fields
    .filter((field) => field.component_type !== 'info_banner')
    .map((field) => {
      const rawValue =
        field.id in values
          ? values[field.id]
          : formFieldValueToText(field, field.value);
      const value = formFieldValueToText(field, rawValue);
      return `- **${field.label}:** ${value}`;
    });
  return ['**Submitted summary**', '', ...lines].join('\n');
}
