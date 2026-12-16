import type { Meta, StoryObj } from '@storybook/nextjs-vite';
import { expect, userEvent, within } from 'storybook/test';
import { LoginForm } from './LoginForm';

const meta = {
  title: 'Components/Login Form',
  component: LoginForm,
  tags: ['autodocs'],
  parameters: {
    layout: 'fullscreen',
  },
} satisfies Meta<typeof LoginForm>;

export default meta;
type Story = StoryObj<typeof meta>;

export const Default: Story = {
  args: { loginHandler: () => alert('Login Button Clicked') },
};

export const LoginError: Story = {
  args: {
    loginHandler: () => alert('Login Button Clicked'),
    error: 'server_error',
  },
};

export const LoggingIn: Story = {
  args: { loginHandler: () => {} },
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await userEvent.click(
      canvas.getByRole('button', { name: 'Continue with Okta' })
    );
    await expect(canvas.queryByRole('button')).not.toBeInTheDocument();
  },
};

export const ErrorSuppressedWhileLoggingIn: Story = {
  args: {
    loginHandler: () => {},
    error: 'server_error',
  },
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    const errorText = "We're having a little trouble on our end";
    await expect(
      canvas.getByText(errorText, { exact: false })
    ).toBeInTheDocument();
    await userEvent.click(
      canvas.getByRole('button', { name: 'Continue with Okta' })
    );
    await expect(
      canvas.queryByText(errorText, { exact: false })
    ).not.toBeInTheDocument();
  },
};
