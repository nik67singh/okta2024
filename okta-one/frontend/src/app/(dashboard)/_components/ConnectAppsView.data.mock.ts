import { ConnectorRowData } from './ConnectAppsView';

export const MOCK_CONNECTOR_ROWS_LOADING: ConnectorRowData[] = [
  {
    connectorId: 'servicenow',
    name: 'ServiceNow',
    description: 'Create support tickets and check their status.',
    isConnected: false,
    isComingSoon: false,
    isConnecting: false,
    isLoading: true,
  },
  {
    connectorId: 'workday',
    name: 'Workday',
    description:
      'Get answers about your time off, benefits, and employee information.',
    isConnected: false,
    isComingSoon: false,
    isConnecting: false,
    isLoading: true,
    isNew: true,
  },
];

export const MOCK_CONNECTOR_ROWS_NONE_CONNECTED: ConnectorRowData[] = [
  {
    connectorId: 'servicenow',
    name: 'ServiceNow',
    description: 'Create support tickets and check their status.',
    isConnected: false,
    isComingSoon: false,
    isConnecting: false,
  },
  {
    connectorId: 'workday',
    name: 'Workday',
    description:
      'Get answers about your time off, benefits, and employee information.',
    isConnected: false,
    isComingSoon: false,
    isConnecting: false,
    isNew: true,
  },
];

export const MOCK_CONNECTOR_ROWS_ALL_CONNECTED: ConnectorRowData[] =
  MOCK_CONNECTOR_ROWS_NONE_CONNECTED.map((row) => ({
    ...row,
    isConnected: true,
  }));

export const MOCK_CONNECTOR_ROWS_MIXED: ConnectorRowData[] =
  MOCK_CONNECTOR_ROWS_NONE_CONNECTED.map((row) =>
    row.connectorId === 'servicenow' ? { ...row, isConnected: true } : row
  );
