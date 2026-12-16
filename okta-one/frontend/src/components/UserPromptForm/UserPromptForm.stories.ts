import type { Meta, StoryObj } from '@storybook/nextjs-vite';
import { UserPromptForm } from './UserPromptForm';

const meta = {
  title: 'Components/User Prompt Form',
  component: UserPromptForm,
  tags: ['autodocs'],
  parameters: {
    layout: 'fullscreen',
  },
} satisfies Meta<typeof UserPromptForm>;

export default meta;
type Story = StoryObj<typeof meta>;

const onSubmitHandler: PromptHandler = (prompt, form) => {
  alert(prompt);
  form.reset();
};

export const Default: Story = {
  args: {
    onSubmit: onSubmitHandler,
  },
};

export const Disabled: Story = {
  args: {
    onSubmit: onSubmitHandler,
    disabled: true,
  },
};
