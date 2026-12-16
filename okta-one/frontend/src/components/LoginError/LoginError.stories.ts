import type { Meta, StoryObj } from '@storybook/nextjs-vite';
import { LoginError } from './LoginError';

const meta = {
  title: 'Components/Login Error',
  component: LoginError,
  tags: ['autodocs'],
  parameters: {
    layout: 'fullscreen',
  },
} satisfies Meta<typeof LoginError>;

export default meta;
type Story = StoryObj<typeof meta>;

export const MissingParams: Story = {
  args: { error: 'missing_params' },
};

export const ServerError: Story = {
  args: { error: 'server_error' },
};

export const UnknownError: Story = {
  args: { error: 'unknown_error' as 'server_error' },
};
