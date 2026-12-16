import type { Meta, StoryObj } from '@storybook/nextjs-vite';
import { OrbitLoader } from './OrbitLoader';

const meta = {
  title: 'Components/Orbit Loader',
  component: OrbitLoader,
  tags: ['autodocs'],
  parameters: {
    layout: 'centered',
  },
  argTypes: {
    size: {
      control: 'radio',
      options: ['sm', 'lg'],
    },
  },
} satisfies Meta<typeof OrbitLoader>;

export default meta;
type Story = StoryObj<typeof meta>;

export const Default: Story = {
  args: {},
};

export const Large: Story = {
  args: {
    size: 'lg',
  },
};
