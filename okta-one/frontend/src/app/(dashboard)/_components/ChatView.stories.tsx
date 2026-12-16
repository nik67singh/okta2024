import type { Meta, StoryObj } from '@storybook/nextjs-vite';
import { Box } from '@okta/odyssey-react-mui';
import { ChatView } from './ChatView';
import { MOCK_THREAD } from '@/components/Conversation/data.mock';

const meta = {
  title: 'Pages/Chat',
  component: ChatView,
  tags: ['autodocs'],
  parameters: {
    layout: 'fullscreen',
  },
  decorators: (Story) => (
    <Box sx={{ display: 'flex', flexDirection: 'column', height: '100vh' }}>
      <Story />
    </Box>
  ),
} satisfies Meta<typeof ChatView>;

export default meta;
type Story = StoryObj<typeof meta>;

const noop = () => {};

const mockOnFeedbackSubmit = async (
  _tid: string,
  messageId: string,
  _q: string,
  _a: string,
  payload: { helpful: boolean; reasons?: string[]; text?: string }
) => {
  alert(JSON.stringify({ messageId, helpful: payload.helpful }, null, 2));
};

const onSubmitPrompt: PromptHandler = (prompt, form) => {
  alert(prompt);
  form.reset();
};

export const Loading: Story = {
  args: {
    headingText: 'Conversation',
    isLoadingThread: true,
    displayThread: null,
    hasErrorLoadingThread: false,
    isThinking: false,
    thinkingLabel: '',
    isStreaming: false,
    isInputDisabled: true,
    onHitlDecision: noop,
    onHitlFormSubmit: noop,
    onFeedbackSubmit: mockOnFeedbackSubmit,
    onSubmitPrompt,
  },
};

export const Loaded: Story = {
  args: {
    headingText: MOCK_THREAD.title,
    isLoadingThread: false,
    displayThread: MOCK_THREAD,
    hasErrorLoadingThread: false,
    isThinking: false,
    thinkingLabel: '',
    isStreaming: false,
    isInputDisabled: false,
    onHitlDecision: noop,
    onHitlFormSubmit: noop,
    onFeedbackSubmit: mockOnFeedbackSubmit,
    onSubmitPrompt,
  },
};

export const Thinking: Story = {
  args: {
    ...Loaded.args,
    isThinking: true,
    thinkingLabel: 'Thinking...',
    isStreaming: true,
    isInputDisabled: true,
  },
};

export const ErrorLoadingThread: Story = {
  args: {
    headingText: 'Conversation',
    isLoadingThread: false,
    displayThread: null,
    hasErrorLoadingThread: true,
    isThinking: false,
    thinkingLabel: '',
    isStreaming: false,
    isInputDisabled: true,
    onHitlDecision: noop,
    onHitlFormSubmit: noop,
    onFeedbackSubmit: mockOnFeedbackSubmit,
    onSubmitPrompt,
  },
};
