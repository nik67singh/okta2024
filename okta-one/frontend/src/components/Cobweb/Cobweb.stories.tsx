import type { Meta, StoryObj } from '@storybook/nextjs-vite';
import { Box } from '@okta/odyssey-react-mui';
import { Cobweb } from './Cobweb';

const meta = {
  title: 'Components/Cobweb',
  component: Cobweb,
  tags: ['autodocs'],
  args: { flipX: false, flipY: false, size: 112, color: '#C3B6D1' },
  argTypes: {
    flipX: { control: 'boolean' },
    flipY: { control: 'boolean' },
    size: { control: { type: 'range', min: 40, max: 300, step: 1 } },
    color: { control: 'color' },
  },
  decorators: [
    (Story) => (
      <Box
        sx={{ backgroundColor: '#302338', padding: 2, display: 'inline-block' }}
      >
        <Story />
      </Box>
    ),
  ],
} satisfies Meta<typeof Cobweb>;

export default meta;
type Story = StoryObj<typeof meta>;

export const TopLeft: Story = {};
export const TopRight: Story = { args: { flipX: true } };
export const BottomLeft: Story = { args: { flipY: true } };
export const BottomRight: Story = { args: { flipX: true, flipY: true } };
