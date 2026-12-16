import type { Meta, StoryObj } from '@storybook/nextjs-vite';
import { ConnectorRow } from './ConnectorRow';

const meta = {
  title: 'Components/Connector Row',
  component: ConnectorRow,
  tags: ['autodocs'],
} satisfies Meta<typeof ConnectorRow>;

export default meta;
type Story = StoryObj<typeof meta>;

export const Connectable: Story = {
  args: {
    connectorId: 'servicenow',
    name: 'ServiceNow',
    description: 'Create support tickets and check their status.',
    isConnected: false,
    isComingSoon: false,
    isConnecting: false,
    onConnect: () => {},
  },
};

export const Connecting: Story = {
  args: {
    ...Connectable.args,
    isConnecting: true,
  },
};

export const Connected: Story = {
  args: {
    ...Connectable.args,
    isConnected: true,
  },
};

export const ComingSoon: Story = {
  args: {
    connectorId: 'google',
    name: 'Google Workspace',
    description: 'Get answers from your email, calendar, and documents.',
    isConnected: false,
    isComingSoon: true,
    isConnecting: false,
    onConnect: () => {},
  },
};

export const Loading: Story = {
  args: {
    ...Connectable.args,
    isLoading: true,
  },
};

export const New: Story = {
  args: {
    ...Connectable.args,
    isNew: true,
  },
};
