import type { Meta, StoryObj } from '@storybook/nextjs-vite';
import { Box } from '@okta/odyssey-react-mui';
import { Spacing4 } from '@okta/odyssey-design-tokens';
import { HalloweenBackground } from './HalloweenBackground';

const meta = {
  title: 'Components/Backgrounds/Halloween',
  component: HalloweenBackground,
  tags: ['autodocs'],
  parameters: { layout: 'fullscreen' },
  args: { isAnimated: true },
  argTypes: { isAnimated: { control: 'boolean' } },
  decorators: [
    (Story) => (
      <Box sx={{ padding: Spacing4 }}>
        <Story />
      </Box>
    ),
  ],
} satisfies Meta<typeof HalloweenBackground>;

export default meta;
type Story = StoryObj<typeof meta>;

export const Animated: Story = {};
export const Static: Story = { args: { isAnimated: false } };
