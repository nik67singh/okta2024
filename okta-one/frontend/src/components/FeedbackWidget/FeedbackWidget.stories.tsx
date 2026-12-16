import type { Meta, StoryObj } from '@storybook/nextjs-vite';
import { Box } from '@okta/odyssey-react-mui';
import { Spacing4 } from '@okta/odyssey-design-tokens';
import { FeedbackWidget } from './FeedbackWidget';

const meta = {
  title: 'Components/Feedback Widget',
  component: FeedbackWidget,
  tags: ['autodocs'],
  parameters: { layout: 'centered' },
  decorators: [
    (Story) => (
      <Box sx={{ padding: Spacing4, minWidth: '400px' }}>
        <Story />
      </Box>
    ),
  ],
} satisfies Meta<typeof FeedbackWidget>;

export default meta;
type Story = StoryObj<typeof meta>;

export const Default: Story = {
  args: {
    onSubmit: async (payload) => {
      alert(JSON.stringify(payload, null, 2));
    },
  },
};
