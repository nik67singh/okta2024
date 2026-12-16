import type { Meta, StoryObj } from '@storybook/nextjs-vite';
import { UserInput } from './UserInput';

const meta = {
  title: 'Components/User Input',
  component: UserInput,
  tags: ['autodocs'],
  parameters: {
    layout: 'fullscreen',
  },
} satisfies Meta<typeof UserInput>;

export default meta;
type Story = StoryObj<typeof meta>;

const onSubmitHandler: PromptHandler = (prompt, form) => {
  alert(prompt);
  form.reset();
};

export const Default: Story = {
  args: {
    onSubmit: onSubmitHandler,
    placeholder: 'Ask me anything...',
  },
};

export const Disabled: Story = {
  args: {
    onSubmit: onSubmitHandler,
    disabled: true,
    placeholder: 'Ask me anything...',
  },
};
