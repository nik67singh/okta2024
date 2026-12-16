import type { Meta, StoryObj } from '@storybook/nextjs-vite';
import { Prompt } from './Prompt';
import { Box } from '@okta/odyssey-react-mui';
import { Spacing4 } from '@okta/odyssey-design-tokens';

const meta = {
  title: 'Components/Conversation/Prompt',
  component: Prompt,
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
} satisfies Meta<typeof Prompt>;

export default meta;
type Story = StoryObj<typeof meta>;

export const Default: Story = {
  args: {
    children: 'What is my remaining PTO balance?',
  },
};
