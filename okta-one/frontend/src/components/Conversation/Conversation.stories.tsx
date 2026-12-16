import type { Meta, StoryObj } from '@storybook/nextjs-vite';
import { Conversation } from './Conversation';
import { MOCK_THREAD, MOCK_THREAD_WITH_ERROR } from './data.mock';
import { Box } from '@okta/odyssey-react-mui';
import { Spacing4 } from '@okta/odyssey-design-tokens';

const meta = {
  title: 'Components/Conversation',
  component: Conversation,
  tags: ['autodocs'],
  parameters: {
    layout: 'fullscreen',
  },
  argTypes: {
    thinkingLabel: {
      control: 'text',
    },
  },
  decorators: (Story) => (
    <Box
      sx={{
        padding: Spacing4,
      }}
    >
      <Story />
    </Box>
  ),
} satisfies Meta<typeof Conversation>;

export default meta;
type Story = StoryObj<typeof meta>;

const mockOnFeedbackSubmit = async (
  _tid: string,
  messageId: string,
  _q: string,
  _a: string,
  payload: { helpful: boolean; reasons?: string[]; text?: string }
) => {
  alert(JSON.stringify({ messageId, helpful: payload.helpful }, null, 2));
};

export const Default: Story = {
  args: {
    thread: MOCK_THREAD,
    isThinking: true,
    onFeedbackSubmit: mockOnFeedbackSubmit,
  },
};

export const CustomThinkingLabel: Story = {
  args: {
    thread: MOCK_THREAD,
    isThinking: true,
    thinkingLabel: 'Searching...',
    onFeedbackSubmit: mockOnFeedbackSubmit,
  },
};

export const WithError: Story = {
  args: {
    thread: MOCK_THREAD_WITH_ERROR,
    onFeedbackSubmit: mockOnFeedbackSubmit,
  },
};
