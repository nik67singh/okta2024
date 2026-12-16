import type { Meta, StoryObj } from '@storybook/nextjs-vite';
import { Notification } from './Notification';
import { Box } from '@okta/odyssey-react-mui';
import { Spacing4 } from '@okta/odyssey-design-tokens';

const meta = {
  title: 'Components/Notification',
  component: Notification,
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
} satisfies Meta<typeof Notification>;

export default meta;
type Story = StoryObj<typeof meta>;

export const Error: Story = {
  args: {
    type: 'error',
    children: 'Something went wrong. Please try again.',
  },
};

export const Info: Story = {
  args: {
    type: 'info',
    children: 'Here is some helpful information.',
  },
};
