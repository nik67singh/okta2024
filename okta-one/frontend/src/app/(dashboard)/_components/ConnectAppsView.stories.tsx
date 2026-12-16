import type { Meta, StoryObj } from '@storybook/nextjs-vite';
import { ConnectAppsView } from './ConnectAppsView';
import {
  MOCK_CONNECTOR_ROWS_LOADING,
  MOCK_CONNECTOR_ROWS_NONE_CONNECTED,
  MOCK_CONNECTOR_ROWS_ALL_CONNECTED,
  MOCK_CONNECTOR_ROWS_MIXED,
} from './ConnectAppsView.data.mock';

const meta = {
  title: 'Pages/Connect Apps',
  component: ConnectAppsView,
  tags: ['autodocs'],
  parameters: {
    layout: 'fullscreen',
  },
} satisfies Meta<typeof ConnectAppsView>;

export default meta;
type Story = StoryObj<typeof meta>;

export const Loading: Story = {
  args: {
    rows: MOCK_CONNECTOR_ROWS_LOADING,
    connectedCount: 0,
    totalConnectableCount: 2,
    onConnect: () => {},
  },
};

export const NoneConnected: Story = {
  args: {
    rows: MOCK_CONNECTOR_ROWS_NONE_CONNECTED,
    connectedCount: 0,
    totalConnectableCount: 2,
    onConnect: () => {},
  },
};

export const AllConnected: Story = {
  args: {
    rows: MOCK_CONNECTOR_ROWS_ALL_CONNECTED,
    connectedCount: 2,
    totalConnectableCount: 2,
    onConnect: () => {},
  },
};

export const Mixed: Story = {
  args: {
    rows: MOCK_CONNECTOR_ROWS_MIXED,
    connectedCount: 1,
    totalConnectableCount: 2,
    onConnect: () => {},
  },
};
