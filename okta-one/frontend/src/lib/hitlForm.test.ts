import {
  formFieldValueToText,
  legacyHitlToForm,
  normalizeHitlForm,
  formValuesToText,
} from './hitlForm';

describe('normalizeHitlForm', () => {
  it('passes a backend form through without using interrupt metadata', () => {
    const form: HitlForm = {
      title: 'A few more details',
      fields: [{ id: 'q1', component_type: 'input_text', label: 'Which env?' }],
    };
    expect(normalizeHitlForm(form)).toEqual(form);
  });

  it('normalizes form_actions to actions for backend action buttons', () => {
    const form: HitlForm = {
      title: 'A few more details',
      fields: [{ id: 'q1', component_type: 'input_text', label: 'Policy?' }],
      form_actions: [{ id: 'submit', label: 'Submit', action: 'submit' }],
    };

    expect(normalizeHitlForm(form).actions).toEqual([
      { id: 'submit', label: 'Submit', action: 'submit' },
    ]);
  });
});

describe('legacyHitlToForm', () => {
  it('converts legacy approval HITL content into a readonly approval form', () => {
    const form = legacyHitlToForm(
      {
        type: 'tool_approval',
        title: 'Raise hardware support request',
        summary:
          'Raise an IT support request for Uthaiah BB regarding a blank screen issue.',
        decisions: ['approve', 'reject'],
      },
      [
        'Please review and approve this action:',
        '',
        '- Action: Raise hardware support request',
        '- Employee: Uthaiah BB',
        '- Issue: Laptop blank screen',
        '',
        'Reply **approve** to continue or **reject** to cancel.',
      ].join('\n')
    );

    expect(form).toMatchObject({
      title: 'Raise hardware support request',
      description:
        'Raise an IT support request for Uthaiah BB regarding a blank screen issue.',
      fields: [
        {
          id: 'action',
          label: 'Action',
          value: 'Raise hardware support request',
          readonly: true,
        },
        {
          id: 'employee',
          label: 'Employee',
          value: 'Uthaiah BB',
          readonly: true,
        },
        {
          id: 'issue',
          label: 'Issue',
          value: 'Laptop blank screen',
          readonly: true,
        },
      ],
      actions: [
        {
          id: 'approve',
          label: 'Approve',
          action: 'approve',
          variant: 'primary',
        },
        { id: 'reject', label: 'Reject', action: 'reject' },
      ],
    });
  });
});

describe('formValuesToText', () => {
  it('renders a submitted summary for all non-banner fields', () => {
    const form: HitlForm = {
      title: 'A few more details',
      fields: [
        { id: 'q1', component_type: 'input_text', label: 'Which env?' },
        {
          id: 'q2',
          component_type: 'select',
          label: 'Which region?',
          options: [{ label: 'US East', value: 'us-east' }],
        },
        {
          id: 'locked',
          component_type: 'info_banner',
          label: 'Note',
          readonly: true,
        },
      ],
    };
    const text = formValuesToText(form, { q1: 'prod', q2: 'us-east' });
    expect(text).toBe(
      '**Submitted summary**\n\n- **Which env?:** prod\n- **Which region?:** US East'
    );
  });

  it('uses field defaults for values not included in the submitted map', () => {
    const form: HitlForm = {
      title: 'Annual corporate bonus',
      fields: [
        {
          id: 'request',
          component_type: 'input_text',
          label: 'Request',
          value: 'Annual corporate bonus',
        },
        {
          id: 'uploaded_file',
          component_type: 'input_text',
          label: 'Uploaded file',
          value: null,
        },
      ],
    };
    expect(formValuesToText(form, {})).toContain('- **Uploaded file:** None');
  });
});

describe('formFieldValueToText', () => {
  it('maps select values to labels', () => {
    const field: HitlFormField = {
      id: 'category',
      component_type: 'select',
      label: 'Category',
      options: [
        { label: 'HR > Time & Pay Inquiry > Bonus Pay', value: 'bonus_pay' },
      ],
    };
    expect(formFieldValueToText(field, 'bonus_pay')).toBe(
      'HR > Time & Pay Inquiry > Bonus Pay'
    );
  });
});
