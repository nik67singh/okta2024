import type { Meta, StoryObj } from '@storybook/nextjs-vite';
import { Box } from '@okta/odyssey-react-mui';
import { Spacing8 } from '@okta/odyssey-design-tokens';
import { Tooltip } from './Tooltip';

const meta = {
  title: 'Components/Tooltip',
  component: Tooltip,
  tags: ['autodocs'],
  parameters: { layout: 'centered' },
  decorators: [
    (Story) => (
      <Box
        sx={{ padding: Spacing8, display: 'flex', justifyContent: 'center' }}
      >
        <Story />
      </Box>
    ),
  ],
  argTypes: {
    position: {
      control: 'select',
      options: ['top', 'bottom', 'left', 'right'],
    },
    hasArrow: {
      control: 'boolean',
    },
  },
} satisfies Meta<typeof Tooltip>;

export default meta;
type Story = StoryObj<typeof meta>;

const TriggerButton = (
  <button style={{ padding: '8px 16px', cursor: 'pointer' }}>Hover me</button>
);

export const Bottom: Story = {
  args: {
    label: 'Bottom tooltip',
    position: 'bottom',
    children: TriggerButton,
  },
};

export const Top: Story = {
  args: {
    label: 'Top tooltip',
    position: 'top',
    children: TriggerButton,
  },
};

export const Left: Story = {
  args: {
    label: 'Left tooltip',
    position: 'left',
    children: TriggerButton,
  },
};

export const Right: Story = {
  args: {
    label: 'Right tooltip',
    position: 'right',
    children: TriggerButton,
  },
};

export const WithArrow: Story = {
  args: {
    label: 'Tooltip with arrow',
    position: 'right',
    hasArrow: true,
    children: TriggerButton,
  },
};

export const AllPositions: Story = {
  args: { label: '', children: <span /> },
  render: () => (
    <Box sx={{ display: 'flex', gap: '24px', alignItems: 'center' }}>
      {(['top', 'bottom', 'left', 'right'] as Tooltip.Position[]).map((pos) => (
        <Tooltip key={pos} label={`${pos} tooltip`} position={pos}>
          <button
            style={{
              padding: '8px 16px',
              cursor: 'pointer',
              textTransform: 'capitalize',
            }}
          >
            {pos}
          </button>
        </Tooltip>
      ))}
    </Box>
  ),
};
