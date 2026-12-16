import type { Meta, StoryObj } from '@storybook/nextjs-vite';
import { Box } from '@okta/odyssey-react-mui';
import { Spacing4 } from '@okta/odyssey-design-tokens';
import { HitlFormCard } from './HitlFormCard';
import {
  askUserFormNew,
  toolApprovalFormNew,
  allFieldTypesForm,
  allBrowserFieldTypesForm,
} from './data.mock';

const meta = {
  title: 'Components/Conversation/HitlFormCard',
  component: HitlFormCard,
  tags: ['autodocs'],
  parameters: {
    layout: 'fullscreen',
  },
  decorators: [
    (Story) => (
      <Box sx={{ padding: Spacing4, maxWidth: '640px' }}>
        <Story />
      </Box>
    ),
  ],
} satisfies Meta<typeof HitlFormCard>;

export default meta;
type Story = StoryObj<typeof meta>;

/** New wire contract — ask_user, editable, multiple questions in one pause. */
export const AskUserEditable: Story = {
  args: {
    actionId: 'story-ask-user',
    hitlType: 'ask_user',
    form: askUserFormNew,
    onDecision: (decision) => console.info('onDecision', decision),
    onSubmitForm: (values, text) => console.info('onSubmitForm', values, text),
  },
};

/** New wire contract — tool_approval, read-only, with the "Edit" affordance on
 * the one field the backend didn't lock. */
export const ToolApprovalReadonly: Story = {
  args: {
    actionId: 'story-tool-approval',
    hitlType: 'tool_approval',
    form: toolApprovalFormNew,
    onDecision: (decision) => console.info('onDecision', decision),
    onSubmitForm: (values, text) => console.info('onSubmitForm', values, text),
  },
};

/** A historical (non-live) card — no actions, static view only. */
export const Historical: Story = {
  args: {
    actionId: 'story-historical',
    hitlType: 'tool_approval',
    form: toolApprovalFormNew,
    disabled: true,
    onDecision: () => {},
    onSubmitForm: () => {},
  },
};

/** Every supported browser-rendered component_type. */
export const AllFieldTypes: Story = {
  args: {
    actionId: 'story-all-field-types',
    hitlType: 'ask_user',
    form: allBrowserFieldTypesForm,
    onDecision: (decision) => console.info('onDecision', decision),
    onSubmitForm: (values, text) => console.info('onSubmitForm', values, text),
  },
};

/** Unsupported backend component_type falls back to a single-line text input. */
export const UnknownFieldFallback: Story = {
  args: {
    actionId: 'story-unknown-field-fallback',
    hitlType: 'ask_user',
    form: {
      ...allFieldTypesForm,
      title: 'Unknown field fallback',
      description: 'Unsupported component_type renders as a text input.',
      fields: allFieldTypesForm.fields.filter(
        (field) => field.component_type === 'some_future_type'
      ),
    },
    onDecision: (decision) => console.info('onDecision', decision),
    onSubmitForm: (values, text) => console.info('onSubmitForm', values, text),
  },
};
