import type { Meta, StoryObj } from '@storybook/nextjs-vite';
import { SlackConnected } from './SlackConnected';

const meta = {
  title: 'Pages/Slack Connected',
  component: SlackConnected,
  tags: ['autodocs'],
  parameters: {
    layout: 'fullscreen',
  },
} satisfies Meta<typeof SlackConnected>;

export default meta;
type Story = StoryObj<typeof meta>;

export const Default: Story = {
  args: { returnToSlackHandler: () => {} },
};
