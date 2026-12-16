import type { Meta, StoryObj } from '@storybook/nextjs-vite';
import { DexLogo } from './DexLogo';

const meta = {
  title: 'Components/Dex Logo',
  component: DexLogo,
  tags: ['autodocs'],
  parameters: {
    layout: 'centered',
  },
  argTypes: {
    size: { control: { type: 'number', min: 16, max: 200 } },
    isAnimated: { control: 'boolean' },
    variant: {
      control: 'select',
      options: ['default', 'witch', 'ghost', 'pumpkin'],
    },
  },
  args: { size: 80, isAnimated: true, variant: 'default' },
} satisfies Meta<typeof DexLogo>;

export default meta;
type Story = StoryObj<typeof meta>;

export const Animated: Story = {
  args: {
    size: 80,
    isAnimated: true,
  },
};

export const Static: Story = {
  args: {
    size: 80,
    isAnimated: false,
  },
};

export const Small: Story = {
  args: {
    size: 31,
    isAnimated: true,
  },
};

export const Large: Story = {
  args: {
    size: 160,
    isAnimated: true,
  },
};

export const HalloweenWitch: Story = { args: { variant: 'witch' } };
export const HalloweenGhost: Story = { args: { variant: 'ghost' } };
export const HalloweenPumpkin: Story = { args: { variant: 'pumpkin' } };
