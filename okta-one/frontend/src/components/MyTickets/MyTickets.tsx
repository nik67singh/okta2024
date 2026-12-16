'use client';

import { FC } from 'react';
import { Box } from '@okta/odyssey-react-mui';
import { PageTemplate } from '@okta/odyssey-react-mui/labs';
import { useServiceNowTickets } from '@/hooks/useServiceNowTickets';
import { TicketsTable } from './components/TicketsTable';
import { styles } from './MyTickets.styles';

export const MyTickets: FC = () => {
  const { tickets, isLoading, errorMessage } = useServiceNowTickets();

  return (
    <Box sx={styles.root}>
      <Box sx={styles.inner}>
        <PageTemplate title="My Tickets">
          <TicketsTable
            tickets={tickets}
            isLoading={isLoading}
            errorMessage={errorMessage}
          />
        </PageTemplate>
      </Box>
    </Box>
  );
};
