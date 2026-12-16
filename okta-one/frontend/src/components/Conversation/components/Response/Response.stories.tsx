import type { Meta, StoryObj } from '@storybook/nextjs-vite';
import { Response } from './Response';
import { Box } from '@okta/odyssey-react-mui';
import { Spacing4 } from '@okta/odyssey-design-tokens';

const meta = {
  title: 'Components/Conversation/Response',
  component: Response,
  tags: ['autodocs'],
  parameters: {
    layout: 'fullscreen',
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
} satisfies Meta<typeof Response>;

export default meta;
type Story = StoryObj<typeof meta>;

export const Default: Story = {
  args: {
    children:
      'You have 10 days of PTO remaining for this calendar year. Your next accrual of 1.5 days will occur on the 1st of next month.',
  },
};
