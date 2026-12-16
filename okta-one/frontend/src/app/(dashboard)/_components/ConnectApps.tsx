'use client';

import { FC, useState } from 'react';
import { ConnectAppsView, ConnectorRowData } from './ConnectAppsView';
import { useConnectors } from '../_context/ConnectorsContext';
import {
  getVisibleConnectorIds,
  ListedConnector,
} from '../_context/visibleConnectors';

const CONNECTOR_INFO: Record<
  ListedConnector,
  {
    name: string;
    description: string;
    isComingSoon: boolean;
    isNew?: boolean;
  }
> = {
  servicenow: {
    name: 'ServiceNow',
    description: 'Create support tickets and check their status.',
    isComingSoon: false,
  },
  workday: {
    name: 'Workday',
    description:
      'Get answers about your time off, benefits, and employee information.',
    isComingSoon: false,
    isNew: true,
  },
};

export const ConnectApps: FC = () => {
  const { connectors, interactionUris, connect, isRefreshing, isWindowHidden } =
    useConnectors();
  const [connecting, setConnecting] = useState<
    Partial<Record<Connector, boolean>>
  >({});
  const [errors, setErrors] = useState<Partial<Record<Connector, string>>>({});

  const handleConnect = async (connectorId: Connector) => {
    setConnecting((prev) => ({ ...prev, [connectorId]: true }));
    setErrors((prev) => ({ ...prev, [connectorId]: undefined }));
    try {
      await connect(connectorId);
    } catch {
      setErrors((prev) => ({
        ...prev,
        [connectorId]:
          'Something went wrong connecting this app. Please try again.',
      }));
    } finally {
      setConnecting((prev) => ({ ...prev, [connectorId]: false }));
    }
  };

  const visibleIds = getVisibleConnectorIds(connectors, interactionUris);

  const rows: ConnectorRowData[] = visibleIds.map((connectorId) => {
    const isComingSoon = CONNECTOR_INFO[connectorId].isComingSoon;
    const isConnected = connectors[connectorId]?.connected ?? false;
    const isConnectable = !isComingSoon && !isConnected;

    return {
      connectorId,
      name: CONNECTOR_INFO[connectorId].name,
      description: CONNECTOR_INFO[connectorId].description,
      isComingSoon,
      isNew: CONNECTOR_INFO[connectorId].isNew,
      isConnected,
      isConnecting:
        (connecting[connectorId] ?? false) ||
        (isConnectable && (isWindowHidden || isRefreshing)),
      errorMessage: isConnected ? undefined : errors[connectorId],
    };
  });

  const connectableIds = visibleIds.filter(
    (connectorId) => !CONNECTOR_INFO[connectorId].isComingSoon
  );
  const connectedCount = connectableIds.filter(
    (connectorId) => connectors[connectorId]?.connected
  ).length;

  return (
    <ConnectAppsView
      rows={rows}
      connectedCount={connectedCount}
      totalConnectableCount={connectableIds.length}
      onConnect={handleConnect}
    />
  );
};
