'use client';

import { Box } from '@okta/odyssey-react-mui';
import { styles } from './DashboardLayout.styles';
import { FC, ReactNode } from 'react';
import { Sidebar } from './Sidebar';
import { ThreadProvider } from '../_context/ThreadContext';
import { ConnectorsProvider } from '../_context/ConnectorsContext';
import { PendingTitleProvider } from '../_context/PendingTitleContext';
import { UserProvider } from '../_context/UserContext';

namespace DashboardLayout {
  export interface Props {
    logoutHandler: () => void;
    user: MeResponse['user'];
    connectors: MeResponse['connectors'];
    interactionUris: MeResponse['interaction_uris'];
    children: ReactNode;
  }
}

export const DashboardLayout: FC<DashboardLayout.Props> = ({
  logoutHandler,
  user,
  connectors,
  interactionUris,
  children,
}) => (
  <UserProvider user={user}>
    <PendingTitleProvider>
      <ThreadProvider>
        <ConnectorsProvider
          initialConnectors={connectors}
          initialInteractionUris={interactionUris}
        >
          <Box sx={styles.root}>
            <Sidebar logoutHandler={logoutHandler} user={user} />
            <Box component="main" sx={styles.chat}>
              {children}
            </Box>
          </Box>
        </ConnectorsProvider>
      </ThreadProvider>
    </PendingTitleProvider>
  </UserProvider>
);
