import type { Meta, StoryObj } from '@storybook/nextjs-vite';
import { Box } from '@okta/odyssey-react-mui';
import { LandingView } from './LandingView';
import {
  LANDING_USER_NAME,
  LANDING_SUBMITTED_PROMPT,
} from './LandingView.data.mock';

const meta = {
  title: 'Pages/Landing',
  component: LandingView,
  tags: ['autodocs'],
  parameters: {
    layout: 'fullscreen',
  },
  decorators: (Story) => (
    <Box sx={{ display: 'flex', flexDirection: 'column', height: '100vh' }}>
      <Story />
    </Box>
  ),
} satisfies Meta<typeof LandingView>;

export default meta;
type Story = StoryObj<typeof meta>;

const onSubmitHandler: PromptHandler = (prompt, form) => {
  alert(prompt);
  form.reset();
};

export const Idle: Story = {
  args: {
    submittedPrompt: null,
    onSubmit: onSubmitHandler,
  },
};

export const IdleWithUserName: Story = {
  args: {
    submittedPrompt: null,
    userName: LANDING_USER_NAME,
    onSubmit: onSubmitHandler,
  },
};

export const Submitted: Story = {
  args: {
    submittedPrompt: LANDING_SUBMITTED_PROMPT,
    userName: LANDING_USER_NAME,
    onSubmit: onSubmitHandler,
  },
};

export const Halloween: Story = {
  args: { ...Idle.args, variant: 'halloween' },
};
