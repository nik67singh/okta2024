import type { Meta, StoryObj } from '@storybook/nextjs-vite';
import { InitialPromptForm } from './InitialPromptForm';

const meta = {
  title: 'Components/Initial Prompt Form',
  component: InitialPromptForm,
  tags: ['autodocs'],
  parameters: {
    layout: 'fullscreen',
  },
} satisfies Meta<typeof InitialPromptForm>;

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
