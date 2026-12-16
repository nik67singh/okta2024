import type { Meta, StoryObj } from '@storybook/nextjs-vite';
import { Spider } from './Spider';

const meta = {
  title: 'Components/Spider',
  component: Spider,
  tags: ['autodocs'],
  args: { size: 44, color: '#302338' },
  argTypes: {
    size: { control: { type: 'range', min: 24, max: 160, step: 1 } },
    color: { control: 'color' },
  },
} satisfies Meta<typeof Spider>;

export default meta;
type Story = StoryObj<typeof meta>;

export const Default: Story = {};
export const Large: Story = { args: { size: 120 } };
export const Purple: Story = { args: { color: '#654477' } };
