import type { Meta, StoryObj } from '@storybook/nextjs-vite';
import { expect, userEvent, within } from 'storybook/test';
import { Box } from '@okta/odyssey-react-mui';
import { Spacing4 } from '@okta/odyssey-design-tokens';
import { ThinkingSteps } from './ThinkingSteps';
import {
  fallbackText,
  longTextSteps,
  manySteps,
  singleStep,
} from './data.mock';

const meta = {
  title: 'Components/Conversation/ThinkingSteps',
  component: ThinkingSteps,
  tags: ['autodocs'],
  parameters: { layout: 'fullscreen' },
  args: { steps: manySteps },
  argTypes: {
    steps: { control: 'object' },
    fallbackText: { control: 'text' },
  },
  decorators: (Story) => (
    <Box sx={{ padding: Spacing4, maxWidth: 640 }}>
      <Story />
    </Box>
  ),
} satisfies Meta<typeof ThinkingSteps>;

export default meta;
type Story = StoryObj<typeof meta>;

const expand: Story['play'] = async ({ canvasElement }) => {
  const canvas = within(canvasElement);
  const toggle = canvas.getByRole('button', { name: 'Thinking' });
  await userEvent.click(toggle);
  await expect(toggle).toHaveAttribute('aria-expanded', 'true');
};

export const Collapsed: Story = {};

export const Expanded: Story = { play: expand };

export const ManySteps: Story = { play: expand };

export const SingleStep: Story = {
  args: { steps: singleStep },
  play: expand,
};

export const FallbackOnly: Story = {
  args: { steps: [], fallbackText },
  play: expand,
};

export const Empty: Story = {
  args: { steps: [] },
  parameters: {
    docs: {
      description: {
        story: 'Renders nothing when both steps and fallback text are empty.',
      },
    },
  },
};

export const LongText: Story = {
  args: { steps: longTextSteps },
  play: expand,
};
