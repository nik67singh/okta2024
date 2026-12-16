import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { HitlFormCard } from './HitlFormCard';
import {
  askUserFormNew,
  askUserFormWithActions,
  toolApprovalFormNew,
  allFieldTypesForm,
} from './data.mock';

describe('HitlFormCard', () => {
  describe('readonly form (tool_approval)', () => {
    const baseProps = {
      actionId: 'hitl-1',
      hitlType: 'tool_approval',
      form: toolApprovalFormNew,
      onDecision: jest.fn(),
      onSubmitForm: jest.fn(),
    };

    beforeEach(() => {
      baseProps.onDecision.mockReset();
      baseProps.onSubmitForm.mockReset();
    });

    it('renders the title and read-only field rows', () => {
      render(<HitlFormCard {...baseProps} />);
      expect(
        screen.getByRole('heading', { name: 'Annual corporate bonus' })
      ).toBeInTheDocument();
      expect(screen.getByText('Submitted summary')).toBeInTheDocument();
      const markdownElements = screen.getAllByTestId('markdown');
      const formFieldMarkdown = markdownElements.find((el) =>
        el.textContent?.includes('Carol Cline')
      );
      expect(formFieldMarkdown).toHaveTextContent('Carol Cline');
      expect(formFieldMarkdown).toHaveTextContent('Bonus pay');
    });

    const isNonInteractive = (el: HTMLElement) =>
      el.hasAttribute('disabled') ||
      el.getAttribute('aria-disabled') === 'true';

    it('sends the submit decision and disables the buttons once submitted', () => {
      render(<HitlFormCard {...baseProps} />);
      fireEvent.click(screen.getByRole('button', { name: 'Submit' }));
      expect(baseProps.onDecision).toHaveBeenCalledWith('submit', 'Submit');
      expect(
        isNonInteractive(screen.getByRole('button', { name: 'Submit' }))
      ).toBe(true);
    });

    it('sends the cancel decision directly', () => {
      render(<HitlFormCard {...baseProps} />);
      fireEvent.click(screen.getByRole('button', { name: 'Cancel' }));
      expect(baseProps.onDecision).toHaveBeenCalledWith('cancel', 'Cancel');
    });

    it('renders disabled buttons when disabled (historical / streaming view)', () => {
      render(<HitlFormCard {...baseProps} disabled />);
      expect(
        isNonInteractive(screen.getByRole('button', { name: 'Submit' }))
      ).toBe(true);
      expect(
        isNonInteractive(screen.getByRole('button', { name: 'Cancel' }))
      ).toBe(true);
    });

    it('renders caption from backend form payload', () => {
      render(
        <HitlFormCard
          {...baseProps}
          form={{
            ...toolApprovalFormNew,
            caption: 'Review details from backend caption.',
          }}
        />
      );
      expect(
        screen.getByText('Review details from backend caption.')
      ).toBeInTheDocument();
    });
  });

  describe('editable form (ask_user)', () => {
    const baseProps = {
      actionId: 'hitl-2',
      hitlType: 'ask_user',
      form: askUserFormNew,
      onDecision: jest.fn(),
      onSubmitForm: jest.fn(),
    };

    beforeEach(() => {
      baseProps.onDecision.mockReset();
      baseProps.onSubmitForm.mockReset();
    });

    it('renders editable inputs directly, with no Edit button', () => {
      render(<HitlFormCard {...baseProps} />);
      expect(screen.getByLabelText('Which environment?')).toBeInTheDocument();
      expect(
        screen.queryByRole('button', { name: 'Edit' })
      ).not.toBeInTheDocument();
    });

    it('collects answers keyed by field id and submits form_values', async () => {
      render(<HitlFormCard {...baseProps} />);
      fireEvent.change(screen.getByLabelText('Which environment?'), {
        target: { value: 'prod' },
      });
      fireEvent.mouseDown(screen.getByLabelText('Which region?'));
      fireEvent.click(await screen.findByRole('option', { name: 'US East' }));
      fireEvent.click(screen.getByRole('button', { name: 'Continue' }));

      await waitFor(() =>
        expect(baseProps.onSubmitForm).toHaveBeenCalledTimes(1)
      );
      const [values, displayText] = baseProps.onSubmitForm.mock.calls[0];
      expect(values.q1).toBe('prod');
      expect(values.q2).toBe('us-east');
      expect(displayText).toContain('- **Which region?:** US East');
    });

    it('does not submit and shows an error when a required field is left empty', async () => {
      render(<HitlFormCard {...baseProps} />);
      fireEvent.click(screen.getByRole('button', { name: 'Continue' }));

      await waitFor(() =>
        expect(
          screen.getAllByText('This field is required').length
        ).toBeGreaterThan(0)
      );
      expect(baseProps.onSubmitForm).not.toHaveBeenCalled();
    });

    it('renders mixed readonly/editable fields and submits form_values', async () => {
      render(<HitlFormCard {...baseProps} form={askUserFormWithActions} />);

      expect(screen.getByText('Who is this request for?')).toBeInTheDocument();
      expect(screen.getByText('Carol Cline')).toBeInTheDocument();
      expect(
        screen.getByText('What is your question in regards to?')
      ).toBeInTheDocument();
      expect(screen.getByText('Bonus pay')).toBeInTheDocument();
      expect(
        screen.queryByLabelText('Who is this request for?')
      ).not.toBeInTheDocument();

      const shortDescription = screen.getByLabelText('How can we assist you?');
      fireEvent.change(shortDescription, {
        target: { value: 'Updated description' },
      });
      fireEvent.click(screen.getByRole('button', { name: 'Continue' }));

      await waitFor(() =>
        expect(baseProps.onSubmitForm).toHaveBeenCalledTimes(1)
      );
      const [values, displayText] = baseProps.onSubmitForm.mock.calls[0];
      expect(values.short_description).toBe('Updated description');
      expect(values.requested_for).toBe('carol_cline');
      expect(values.category).toBe('bonus_pay');
      expect(displayText).toContain('**Submitted summary**');
      expect(displayText).toContain(
        '- **Who is this request for?:** Carol Cline'
      );
      expect(displayText).toContain(
        '- **What is your question in regards to?:** Bonus pay'
      );
      expect(displayText).toContain('Updated description');
    });

    it('cancel sends a cancel decision without submitting form_values', () => {
      render(<HitlFormCard {...baseProps} form={askUserFormWithActions} />);

      fireEvent.click(screen.getByRole('button', { name: 'Cancel' }));

      expect(baseProps.onDecision).toHaveBeenCalledWith('cancel', 'Cancel');
      expect(baseProps.onSubmitForm).not.toHaveBeenCalled();
    });

    it('renders helper caption from backend form payload', () => {
      render(
        <HitlFormCard
          actionId="hitl-caption"
          hitlType="ask_user"
          form={{
            title: 'Dynamic caption form',
            caption: 'Backend caption for ask_user form.',
            readonly: false,
            fields: [
              {
                id: 'q1',
                component_type: 'input_text',
                label: 'Why?',
                required: true,
              },
            ],
            actions: [
              {
                id: 'done',
                label: 'Complete',
                action: 'done',
                variant: 'primary',
              },
              { id: 'cancel', label: 'Cancel', action: 'cancel' },
            ],
          }}
          onDecision={jest.fn()}
          onSubmitForm={jest.fn()}
        />
      );

      expect(
        screen.getByText('Backend caption for ask_user form.')
      ).toBeInTheDocument();
    });

    it('does not include display-only markdown fields in submitted form_values', async () => {
      render(
        <HitlFormCard
          actionId="hitl-6"
          hitlType="ask_user"
          form={{
            title: 'Markdown summary form',
            readonly: false,
            fields: [
              {
                id: 'submitted_summary',
                component_type: 'markdown',
                label: 'Submitted summary',
                value: '- **Category:** Hardware',
                readonly: true,
              },
              {
                id: 'short_description',
                component_type: 'input_text',
                label: 'Short description',
                required: true,
              },
            ],
            actions: [
              { id: 'cancel', label: 'Cancel', action: 'cancel' },
              {
                id: 'submit',
                label: 'Submit',
                action: 'submit',
                variant: 'primary',
              },
            ],
          }}
          onDecision={jest.fn()}
          onSubmitForm={baseProps.onSubmitForm}
        />
      );

      fireEvent.change(screen.getByLabelText('Short description'), {
        target: { value: 'Need replacement laptop' },
      });
      fireEvent.click(screen.getByRole('button', { name: 'Submit' }));

      await waitFor(() =>
        expect(baseProps.onSubmitForm).toHaveBeenCalledTimes(1)
      );

      const [values] = baseProps.onSubmitForm.mock.calls[0];
      expect(values.short_description).toBe('Need replacement laptop');
      expect(values.submitted_summary).toBeUndefined();
    });

    it('submits option values for lookup and multi_select fields', async () => {
      render(
        <HitlFormCard
          actionId="hitl-7"
          hitlType="ask_user"
          form={{
            title: 'Value mapping form',
            readonly: false,
            fields: [
              {
                id: 'requested_for',
                component_type: 'lookup',
                label: 'Requested for',
                required: true,
                options: [
                  { label: 'Mock User', value: 'mock-user' },
                  { label: 'Dana Ing', value: 'dana' },
                ],
              },
              {
                id: 'accessories',
                component_type: 'multi_select',
                label: 'Accessories needed',
                required: true,
                options: [
                  { label: 'Docking station', value: 'dock' },
                  { label: 'Mouse', value: 'mouse' },
                ],
              },
            ],
            actions: [
              { id: 'cancel', label: 'Cancel', action: 'cancel' },
              {
                id: 'submit',
                label: 'Submit',
                action: 'submit',
                variant: 'primary',
              },
            ],
          }}
          onDecision={jest.fn()}
          onSubmitForm={baseProps.onSubmitForm}
        />
      );

      fireEvent.mouseDown(screen.getByLabelText('Requested for'));
      fireEvent.click(await screen.findByRole('option', { name: 'Mock User' }));

      fireEvent.mouseDown(screen.getByLabelText('Accessories needed'));
      fireEvent.click(
        await screen.findByRole('option', { name: 'Docking station' })
      );

      fireEvent.click(screen.getByRole('button', { name: 'Submit' }));

      await waitFor(() =>
        expect(baseProps.onSubmitForm).toHaveBeenCalledTimes(1)
      );

      const [values, displayText] = baseProps.onSubmitForm.mock.calls[0];
      expect(values.requested_for).toBe('mock-user');
      expect(values.accessories).toBe('dock');
      expect(displayText).toContain('- **Requested for:** Mock User');
      expect(displayText).toContain(
        '- **Accessories needed:** Docking station'
      );
    });
  });

  it('falls back to a text input for an unrecognized component_type', () => {
    render(
      <HitlFormCard
        actionId="hitl-3"
        hitlType="ask_user"
        form={allFieldTypesForm}
        onDecision={jest.fn()}
        onSubmitForm={jest.fn()}
      />
    );
    expect(screen.getByLabelText('Unknown type')).toBeInTheDocument();
  });

  it('renders an info_banner field as static content in both modes', () => {
    render(
      <HitlFormCard
        actionId="hitl-4"
        hitlType="ask_user"
        form={allFieldTypesForm}
        onDecision={jest.fn()}
        onSubmitForm={jest.fn()}
      />
    );
    expect(
      screen.getByText('This is an informational banner, not an input.')
    ).toBeInTheDocument();
  });

  it('renders checkbox fields with the Odyssey checkbox control', () => {
    render(
      <HitlFormCard
        actionId="hitl-5"
        hitlType="ask_user"
        form={{
          title: 'Checkbox test',
          fields: [
            {
              id: 'confirm',
              component_type: 'checkbox',
              label: 'I confirm this is correct',
              value: true,
            },
          ],
          actions: [
            { id: 'cancel', label: 'Cancel', action: 'cancel' },
            {
              id: 'submit',
              label: 'Submit',
              action: 'submit',
              variant: 'primary',
            },
          ],
        }}
        onDecision={jest.fn()}
        onSubmitForm={jest.fn()}
      />
    );

    expect(
      screen.getByRole('checkbox', { name: 'I confirm this is correct' })
    ).toBeChecked();
  });

  describe('submitFormData optimization (single loop consolidation)', () => {
    it('consolidates editable and readonly field values in a single pass', async () => {
      const onSubmitForm = jest.fn();
      render(
        <HitlFormCard
          actionId="hitl-consolidation"
          hitlType="ask_user"
          form={{
            title: 'Mixed editable and readonly',
            readonly: false,
            fields: [
              {
                id: 'readonly_field',
                component_type: 'input_text',
                label: 'Readonly field',
                value: 'original_readonly_value',
                readonly: true,
              },
              {
                id: 'editable_field',
                component_type: 'input_text',
                label: 'Editable field',
                required: true,
              },
              {
                id: 'another_readonly',
                component_type: 'input_text',
                label: 'Another readonly',
                value: 'another_original',
                readonly: true,
              },
            ],
            actions: [
              { id: 'cancel', label: 'Cancel', action: 'cancel' },
              {
                id: 'submit',
                label: 'Submit',
                action: 'submit',
                variant: 'primary',
              },
            ],
          }}
          onDecision={jest.fn()}
          onSubmitForm={onSubmitForm}
        />
      );

      fireEvent.change(screen.getByLabelText('Editable field'), {
        target: { value: 'user_edited_value' },
      });
      fireEvent.click(screen.getByRole('button', { name: 'Submit' }));

      await waitFor(() => expect(onSubmitForm).toHaveBeenCalledTimes(1));

      const [values] = onSubmitForm.mock.calls[0];
      // Verify that both editable and readonly values are included
      expect(values.editable_field).toBe('user_edited_value');
      expect(values.readonly_field).toBe('original_readonly_value');
      expect(values.another_readonly).toBe('another_original');
    });

    it('excludes display-only fields (info_banner and markdown) from submission values', async () => {
      const onSubmitForm = jest.fn();
      render(
        <HitlFormCard
          actionId="hitl-display-only"
          hitlType="ask_user"
          form={{
            title: 'With display-only fields',
            readonly: false,
            fields: [
              {
                id: 'banner',
                component_type: 'info_banner',
                label: 'Info',
                value: 'This should be excluded',
              },
              {
                id: 'markdown_content',
                component_type: 'markdown',
                label: 'Markdown',
                value: '# This should also be excluded',
                readonly: true,
              },
              {
                id: 'actual_field',
                component_type: 'input_text',
                label: 'Actual field',
                required: true,
              },
            ],
            actions: [
              { id: 'cancel', label: 'Cancel', action: 'cancel' },
              {
                id: 'submit',
                label: 'Submit',
                action: 'submit',
                variant: 'primary',
              },
            ],
          }}
          onDecision={jest.fn()}
          onSubmitForm={onSubmitForm}
        />
      );

      fireEvent.change(screen.getByLabelText('Actual field'), {
        target: { value: 'test_value' },
      });
      fireEvent.click(screen.getByRole('button', { name: 'Submit' }));

      await waitFor(() => expect(onSubmitForm).toHaveBeenCalledTimes(1));

      const [values] = onSubmitForm.mock.calls[0];
      // Display-only fields should not be in submission values
      expect(values.actual_field).toBe('test_value');
      expect(values.banner).toBeUndefined();
      expect(values.markdown_content).toBeUndefined();
      // Both editable and readonly fields are included
      expect(Object.keys(values).length).toBe(1);
    });

    it('preserves original readonly values when user does not edit editable fields', async () => {
      const onSubmitForm = jest.fn();
      render(
        <HitlFormCard
          actionId="hitl-preserve"
          hitlType="ask_user"
          form={{
            title: 'Preserve readonly values',
            readonly: false,
            fields: [
              {
                id: 'preserved_field',
                component_type: 'input_text',
                label: 'Preserved readonly',
                value: 'should_stay_same',
                readonly: true,
              },
              {
                id: 'edited_field',
                component_type: 'input_text',
                label: 'Can be edited',
                required: true,
              },
            ],
            actions: [
              { id: 'cancel', label: 'Cancel', action: 'cancel' },
              {
                id: 'submit',
                label: 'Submit',
                action: 'submit',
                variant: 'primary',
              },
            ],
          }}
          onDecision={jest.fn()}
          onSubmitForm={onSubmitForm}
        />
      );

      fireEvent.change(screen.getByLabelText('Can be edited'), {
        target: { value: 'edited' },
      });
      fireEvent.click(screen.getByRole('button', { name: 'Submit' }));

      await waitFor(() => expect(onSubmitForm).toHaveBeenCalledTimes(1));

      const [values] = onSubmitForm.mock.calls[0];
      // Readonly field should keep its original value
      expect(values.preserved_field).toBe('should_stay_same');
      expect(values.edited_field).toBe('edited');
    });
  });

  describe('button generation consolidation (if/else branch elimination)', () => {
    it('does not render caption when backend caption is missing', () => {
      render(
        <HitlFormCard
          actionId="hitl-caption-editable"
          hitlType="ask_user"
          form={{
            title: 'Editable form',
            readonly: false,
            fields: [
              {
                id: 'q1',
                component_type: 'input_text',
                label: 'Question',
                required: true,
              },
            ],
            actions: [
              { id: 'cancel', label: 'Cancel', action: 'cancel' },
              {
                id: 'done',
                label: 'Continue',
                action: 'done',
                variant: 'primary',
              },
            ],
          }}
          onDecision={jest.fn()}
          onSubmitForm={jest.fn()}
        />
      );

      expect(
        screen.queryByTestId('action-bar-caption')
      ).not.toBeInTheDocument();
    });

    it('renders backend caption for approval/readonly forms', () => {
      render(
        <HitlFormCard
          actionId="hitl-caption-approval"
          hitlType="tool_approval"
          form={{
            ...toolApprovalFormNew,
            caption: 'Backend caption for review card.',
          }}
          onDecision={jest.fn()}
          onSubmitForm={jest.fn()}
        />
      );

      expect(
        screen.getByText('Backend caption for review card.')
      ).toBeInTheDocument();
    });

    it('renders all backend-provided buttons for editable forms', () => {
      render(
        <HitlFormCard
          actionId="hitl-buttons-editable"
          hitlType="ask_user"
          form={{
            title: 'Editable form buttons',
            readonly: false,
            fields: [
              {
                id: 'q1',
                component_type: 'input_text',
                label: 'Question',
                required: true,
              },
            ],
            actions: [
              { id: 'ignore', label: 'Ignore', action: 'ignore' }, // Should not appear
              { id: 'cancel', label: 'Cancel', action: 'cancel' },
              {
                id: 'done',
                label: 'Continue',
                action: 'done',
                variant: 'primary',
              },
            ],
          }}
          onDecision={jest.fn()}
          onSubmitForm={jest.fn()}
        />
      );

      // All backend-provided actions should appear.
      expect(
        screen.getByRole('button', { name: 'Continue' })
      ).toBeInTheDocument();
      expect(
        screen.getByRole('button', { name: 'Cancel' })
      ).toBeInTheDocument();
      expect(
        screen.getByRole('button', { name: 'Ignore' })
      ).toBeInTheDocument();
    });

    it('renders all backend-provided buttons for approval forms', () => {
      render(
        <HitlFormCard
          actionId="hitl-buttons-approval"
          hitlType="tool_approval"
          form={{
            title: 'Approval form buttons',
            readonly: true,
            fields: [
              {
                id: 'summary',
                component_type: 'markdown',
                label: 'Summary',
                value: '**Summary**',
              },
            ],
            actions: [
              { id: 'ignore', label: 'Ignore', action: 'ignore' }, // Should not appear
              { id: 'submit', label: 'Submit', action: 'submit' },
              { id: 'cancel', label: 'Cancel', action: 'cancel' },
            ],
          }}
          onDecision={jest.fn()}
          onSubmitForm={jest.fn()}
        />
      );

      // All backend-provided actions should appear.
      expect(
        screen.getByRole('button', { name: 'Submit' })
      ).toBeInTheDocument();
      expect(
        screen.getByRole('button', { name: 'Cancel' })
      ).toBeInTheDocument();
      expect(
        screen.getByRole('button', { name: 'Ignore' })
      ).toBeInTheDocument();
    });

    it('calls onDecision with correct kind and label on button click', () => {
      const onDecision = jest.fn();
      render(
        <HitlFormCard
          actionId="hitl-decision-kind"
          hitlType="tool_approval"
          form={{
            title: 'Test decision kind',
            readonly: true,
            fields: [
              {
                id: 'f1',
                component_type: 'markdown',
                label: 'Test',
                value: 'test',
              },
            ],
            actions: [
              { id: 'cancel_action', label: 'Cancel This', action: 'cancel' },
              { id: 'submit_action', label: 'Submit It', action: 'submit' },
            ],
          }}
          onDecision={onDecision}
          onSubmitForm={jest.fn()}
        />
      );

      fireEvent.click(screen.getByRole('button', { name: 'Cancel This' }));
      expect(onDecision).toHaveBeenCalledWith('cancel', 'Cancel This');
    });

    it('calls onDecision on submit button click with correct parameters', () => {
      const onDecision = jest.fn();
      render(
        <HitlFormCard
          actionId="hitl-submit"
          hitlType="tool_approval"
          form={{
            title: 'Submit test',
            readonly: true,
            fields: [
              {
                id: 'f1',
                component_type: 'markdown',
                label: 'Test',
                value: 'test',
              },
            ],
            actions: [
              { id: 'submit_action', label: 'Submit It', action: 'submit' },
            ],
          }}
          onDecision={onDecision}
          onSubmitForm={jest.fn()}
        />
      );

      fireEvent.click(screen.getByRole('button', { name: 'Submit It' }));
      expect(onDecision).toHaveBeenCalledWith('submit', 'Submit It');
    });
  });
});
