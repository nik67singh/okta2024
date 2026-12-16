import type { Meta, StoryObj } from '@storybook/nextjs-vite';
import { Sources } from './Sources';
import { Box } from '@okta/odyssey-react-mui';

const MOCK_SOURCES: Source[] = [
  {
    uri: 'https://example.okta.com/docs/pto-policy',
    title: 'PTO Policy',
  },
  {
    uri: 'https://example.okta.com/docs/expense-guidelines',
    title: 'Expense Reimbursement Guidelines',
  },
  {
    uri: 'https://example.okta.com/docs/benefits-overview',
    title: 'Benefits Overview',
  },
];

const SINGLE_SOURCE: Source[] = [
  {
    uri: 'https://example.okta.com/docs/pto-policy',
    title: 'PTO Policy',
  },
];

const meta = {
  title: 'Components/Sources',
  component: Sources,
  tags: ['autodocs'],
  parameters: {
    layout: 'fullscreen',
  },
  decorators: (Story) => (
    <Box sx={{ paddingTop: '150px' }}>
      <Story />
    </Box>
  ),
} satisfies Meta<typeof Sources>;

export default meta;
type Story = StoryObj<typeof meta>;

export const MultipleSources: Story = {
  args: {
    sources: MOCK_SOURCES,
  },
};

export const SingleSource: Story = {
  args: {
    sources: SINGLE_SOURCE,
  },
};

export const NoSources: Story = {
  args: {
    sources: [],
  },
};
