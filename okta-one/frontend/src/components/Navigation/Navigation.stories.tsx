import type { Meta, StoryObj } from '@storybook/nextjs-vite';
import { Navigation } from './Navigation';
import { SHARED_PROPS } from './data.mock';
import { Box } from '@okta/odyssey-react-mui';

const meta = {
  title: 'Components/Navigation',
  component: Navigation,
  tags: ['autodocs'],
  parameters: {
    layout: 'fullscreen',
  },
  decorators: (Story) => (
    <Box
      sx={{
        display: 'flex',
      }}
    >
      <Story />
    </Box>
  ),
} satisfies Meta<typeof Navigation>;

export default meta;
type Story = StoryObj<typeof meta>;

export const Default: Story = {
  args: {
    ...SHARED_PROPS,
    isLoading: false,
  },
};

export const Loading: Story = {
  args: {
    ...SHARED_PROPS,
    isLoading: true,
  },
};

export const LongNameAndEmail: Story = {
  args: {
    ...SHARED_PROPS,
    user: {
      ...SHARED_PROPS.user,
      sub: '',
      name: 'Harshavardhana Mukhopadhyay',
      email: 'harshavardhana.mukhopadhyay@okta.com',
    },
    isLoading: false,
  },
};
