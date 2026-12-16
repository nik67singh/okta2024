import type { Meta, StoryObj } from '@storybook/nextjs-vite';
import { Thinking } from './Thinking';
import { Box } from '@okta/odyssey-react-mui';
import { Spacing4 } from '@okta/odyssey-design-tokens';

const meta = {
  title: 'Components/Conversation/Thinking',
  component: Thinking,
  tags: ['autodocs'],
  parameters: {
    layout: 'fullscreen',
  },
  argTypes: {
    label: {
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
} satisfies Meta<typeof Thinking>;

export default meta;
type Story = StoryObj<typeof meta>;

export const Default: Story = {};
