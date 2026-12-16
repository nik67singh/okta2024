import { FC } from 'react';
import { Box, Heading6, Subordinate } from '@okta/odyssey-react-mui';
import { PageTemplate } from '@okta/odyssey-react-mui/labs';
import { ConnectorRow } from '@/components/ConnectorRow';
import { styles } from './ConnectAppsView.styles';

export interface ConnectorRowData {
  connectorId: Connector;
  name: string;
  description: string;
  isConnected: boolean;
  isComingSoon: boolean;
  isNew?: boolean;
  isConnecting: boolean;
  isLoading?: boolean;
  errorMessage?: string;
}

export namespace ConnectAppsView {
  export interface Props {
    rows: ConnectorRowData[];
    connectedCount: number;
    totalConnectableCount: number;
    onConnect: (connectorId: Connector) => void;
  }
}

export const ConnectAppsView: FC<ConnectAppsView.Props> = ({
  rows,
  connectedCount,
  totalConnectableCount,
  onConnect,
}) => {
  return (
    <Box sx={styles.root}>
      <Box sx={styles.inner}>
        <PageTemplate
          title="Connect apps"
          description="Connect your work apps to get answers based on your information and take action in Okta One."
        >
          <Box sx={styles.header}>
            <Heading6>Your apps ({rows.length})</Heading6>
            <Subordinate variant="subordinate">
              {connectedCount} of {totalConnectableCount} connected
            </Subordinate>
          </Box>
          <Box sx={styles.rowList}>
            {rows.map((row) => (
              <ConnectorRow
                key={row.connectorId}
                connectorId={row.connectorId}
                name={row.name}
                description={row.description}
                isConnected={row.isConnected}
                isComingSoon={row.isComingSoon}
                isNew={row.isNew}
                isConnecting={row.isConnecting}
                isLoading={row.isLoading}
                errorMessage={row.errorMessage}
                onConnect={() => onConnect(row.connectorId)}
              />
            ))}
          </Box>
        </PageTemplate>
      </Box>
    </Box>
  );
};
