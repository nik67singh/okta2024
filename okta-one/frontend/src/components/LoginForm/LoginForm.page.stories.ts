import type { Meta, StoryObj } from '@storybook/nextjs-vite';
import { LoginForm } from './LoginForm';

const meta = {
  title: 'Pages/Login',
  component: LoginForm,
  tags: ['autodocs'],
  parameters: {
    layout: 'fullscreen',
  },
} satisfies Meta<typeof LoginForm>;

export default meta;
type Story = StoryObj<typeof meta>;

export const Default: Story = {
  args: { loginHandler: () => {} },
};

export const LoginError: Story = {
  args: {
    loginHandler: () => {},
    error: 'server_error',
  },
};
