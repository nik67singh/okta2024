/**
 * Fixtures for HitlFormCard tests/stories. These mirror the v2 wire shape:
 * form fields and form actions are the source of truth for rendering.
 */

import type { HitlForm } from '../../../../types';

export const askUserFormNew: HitlForm = {
  title: 'A few more details',
  description: 'Please answer so I can continue.',
  readonly: false,
  fields: [
    {
      id: 'q1',
      component_type: 'input_text',
      label: 'Which environment?',
      required: true,
    },
    {
      id: 'q2',
      component_type: 'select',
      label: 'Which region?',
      required: true,
      options: [
        { label: 'US East', value: 'us-east' },
        { label: 'US West', value: 'us-west' },
        { label: 'EU', value: 'eu' },
      ],
    },
  ],
  actions: [
    { id: 'cancel', label: 'Cancel', action: 'cancel' },
    {
      id: 'submit',
      label: 'Continue',
      action: 'submit',
      variant: 'secondary',
    },
  ],
};

export const askUserFormWithActions: HitlForm = {
  title: 'Annual corporate bonus',
  readonly: false,
  fields: [
    {
      id: 'requested_for',
      component_type: 'select',
      label: 'Who is this request for?',
      value: 'carol_cline',
      required: true,
      readonly: true,
      options: [
        { label: 'Carol Cline', value: 'carol_cline' },
        { label: 'Uthaiah BB', value: 'uthaiah_bb' },
      ],
    },
    {
      id: 'category',
      component_type: 'select',
      label: 'What is your question in regards to?',
      value: 'bonus_pay',
      required: true,
      readonly: true,
      options: [
        { label: 'Bonus pay', value: 'bonus_pay' },
        { label: 'Salary', value: 'salary' },
      ],
    },
    {
      id: 'short_description',
      component_type: 'input_textarea',
      label: 'How can we assist you?',
      value:
        'I am new at Okta. When will my annual corporate bonus be paid out and will it be included in my regular salary deposit?',
      required: true,
    },
  ],
  actions: [
    { id: 'cancel', label: 'Cancel', action: 'cancel' },
    {
      id: 'submit',
      label: 'Continue',
      action: 'submit',
      variant: 'secondary',
    },
  ],
};

export const toolApprovalFormNew: HitlForm = {
  title: 'Annual corporate bonus',
  description: 'Does the ticket look correct?',
  readonly: true,
  fields: [
    {
      id: 'submitted_summary',
      component_type: 'markdown',
      label: 'Submitted summary',
      value:
        '- **Who is this request for?:** Carol Cline\n- **What is your question in regards to?:** Bonus pay\n- **How can we assist you?:** I am new at Okta. When will my annual corporate bonus be paid out and will it be included in my regular salary deposit?',
      readonly: true,
    },
  ],
  actions: [
    { id: 'submit', label: 'Submit', action: 'submit', variant: 'primary' },
    { id: 'cancel', label: 'Cancel', action: 'cancel', variant: 'secondary' },
  ],
};

/**
 * Deliberately excludes `date_picker`: Odyssey's `DatePicker` (installed
 * version) throws synchronously in jsdom — its i18next language detection
 * resolves `language` to `undefined` before first render, independent of any
 * provider wrapping (confirmed directly against @okta/odyssey-react-mui, not
 * something introduced here). The `date_picker` renderer itself is still
 * registered in fields.tsx for real browser use; it's just unverified by
 * jsdom-based unit tests until that upstream issue is fixed.
 */
export const allFieldTypesForm: HitlForm = {
  title: 'All field types',
  description: 'Storybook coverage for every supported component_type.',
  readonly: false,
  fields: [
    { id: 'f1', component_type: 'input_text', label: 'Single line text' },
    { id: 'f2', component_type: 'input_textarea', label: 'Multi line text' },
    {
      id: 'f3',
      component_type: 'select',
      label: 'Select box',
      options: [
        { label: 'Option A', value: 'a' },
        { label: 'Option B', value: 'b' },
      ],
    },
    { id: 'f4', component_type: 'toggle', label: 'Yes / No' },
    {
      id: 'f5',
      component_type: 'checkbox',
      label: 'I confirm this information is correct',
    },
    {
      id: 'f6',
      component_type: 'lookup',
      label: 'Requested for',
      options: [
        { label: 'Carol Cline', value: 'carol' },
        { label: 'Dana Ing', value: 'dana' },
      ],
    },
    {
      id: 'f7',
      component_type: 'multi_select',
      label: 'List collector',
      options: [
        { label: 'Item 1', value: '1' },
        { label: 'Item 2', value: '2' },
      ],
    },
    { id: 'f8', component_type: 'file_upload', label: 'Attachment' },
    {
      id: 'f9',
      component_type: 'info_banner',
      label: 'Note',
      value: 'This is an informational banner, not an input.',
    },
    {
      id: 'f10',
      component_type: 'some_future_type',
      label: 'Unknown type',
      required: true,
    },
  ],
  actions: [
    { id: 'cancel', label: 'Cancel', action: 'cancel' },
    {
      id: 'submit',
      label: 'Continue',
      action: 'submit',
      variant: 'secondary',
    },
  ],
};

export const allBrowserFieldTypesForm: HitlForm = {
  ...allFieldTypesForm,
  fields: [
    { id: 'f1', component_type: 'input_text', label: 'Single line text' },
    { id: 'f2', component_type: 'input_textarea', label: 'Multi line text' },
    {
      id: 'f3',
      component_type: 'select',
      label: 'Select box',
      value: 'a',
      options: [
        { label: 'Option A', value: 'a' },
        { label: 'Option B', value: 'b' },
      ],
    },
    {
      id: 'f4',
      component_type: 'multi_select',
      label: 'Multi select',
      value: ['1'],
      options: [
        { label: 'Item 1', value: '1' },
        { label: 'Item 2', value: '2' },
      ],
    },
    {
      id: 'f5',
      component_type: 'lookup',
      label: 'Requested for',
      value: 'Carol Cline',
      options: [
        { label: 'Carol Cline', value: 'carol' },
        { label: 'Dana Ing', value: 'dana' },
      ],
    },
    {
      id: 'f6',
      component_type: 'toggle',
      label: 'Send me updates',
      value: true,
    },
    {
      id: 'f7',
      component_type: 'checkbox',
      label: 'I confirm this information is correct',
      value: true,
    },
    {
      id: 'f8',
      component_type: 'date_picker',
      label: 'Needed by',
      value: '2026-07-15',
    },
    { id: 'f9', component_type: 'file_upload', label: 'Attachment' },
    {
      id: 'f10',
      component_type: 'info_banner',
      label: 'Note',
      value: 'This is an informational banner, not an input.',
    },
  ],
};
