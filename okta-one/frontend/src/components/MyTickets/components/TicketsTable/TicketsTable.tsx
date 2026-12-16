'use client';

import { FC, useCallback, useMemo } from 'react';
import { Box, Heading4, Paragraph, Status } from '@okta/odyssey-react-mui';
import { ExternalLinkIcon } from '@okta/odyssey-react-mui/icons';
import {
  DataView,
  DataTableColumn,
  DataFilter,
} from '@okta/odyssey-react-mui/labs';
import Link from 'next/link';
import { toSafeNavigationUrl } from '@/lib/safeNavigationUrl';
import {
  styles,
  linkButtonStyle,
  ticketLinkStyle,
} from './TicketsTable.styles';

export namespace TicketsTable {
  export interface Props {
    tickets: ServiceNowTicket[];
    isLoading: boolean;
    errorMessage?: string;
  }
}

type StatusSeverity = 'default' | 'info' | 'success' | 'warning' | 'error';

function getStatusSeverity(status: string): StatusSeverity {
  const s = status.toLowerCase();
  if (s === '1' || s === 'open' || s === 'new') return 'success';
  if (
    s === '6' ||
    s === 'resolved' ||
    s === '7' ||
    s === 'closed' ||
    s === '8' ||
    s === 'cancelled'
  )
    return 'error';
  return 'info';
}

function normalizeStatus(status: string): string {
  const map: Record<string, string> = {
    '1': 'New',
    '2': 'In Progress',
    '3': 'On Hold',
    '6': 'Resolved',
    '7': 'Closed',
    '8': 'Cancelled',
  };
  return map[status] ?? status;
}

function formatDate(isoString: string): string {
  const date = new Date(isoString);
  const now = new Date();
  const diffDays = Math.floor(
    (now.getTime() - date.getTime()) / (1000 * 60 * 60 * 24)
  );

  if (diffDays === 0) return 'Today';
  if (diffDays === 1) return 'Yesterday';
  if (diffDays < 7) return `${diffDays} days ago`;

  return date.toLocaleDateString('en-US', {
    month: 'short',
    day: 'numeric',
    year: 'numeric',
  });
}

function renderTicketLink(number: string, url: string) {
  const safeUrl = toSafeNavigationUrl(url);
  if (!safeUrl) {
    return <span>{number}</span>;
  }

  return (
    <a
      href={safeUrl}
      target="_blank"
      rel="noopener noreferrer"
      style={ticketLinkStyle}
    >
      {number}
      <ExternalLinkIcon sx={styles.externalLinkIcon} />
    </a>
  );
}

export const TicketsTable: FC<TicketsTable.Props> = ({
  tickets,
  isLoading,
  errorMessage,
}) => {
  const columns = useMemo<DataTableColumn<ServiceNowTicket>[]>(
    () => [
      {
        accessorKey: 'number',
        header: 'Ticket',
        size: 150,
        Cell: ({ row }) =>
          renderTicketLink(row.original.number, row.original.url),
      },
      {
        accessorKey: 'short_description',
        header: 'Title',
      },
      {
        accessorKey: 'status',
        header: 'Status',
        size: 140,
        Cell: ({ cell }) => (
          <Status
            label={normalizeStatus(cell.getValue<string>())}
            severity={getStatusSeverity(cell.getValue<string>())}
            variant="pill"
          />
        ),
      },
      {
        accessorKey: 'domain',
        header: 'Domain',
        size: 100,
      },
      {
        accessorKey: 'created_at',
        header: 'Opened',
        size: 130,
        Cell: ({ cell }) => formatDate(cell.getValue<string>()),
      },
    ],
    []
  );

  const filterOptions = useMemo<DataFilter[]>(
    () => [
      {
        id: 'status',
        label: 'Status',
        variant: 'multi-select',
        options: [...new Set(tickets.map((t) => normalizeStatus(t.status)))]
          .sort()
          .map((s) => ({ label: s, value: s })),
      },
      {
        id: 'domain',
        label: 'Department',
        variant: 'multi-select',
        options: [...new Set(tickets.map((t) => t.domain))]
          .sort()
          .map((d) => ({ label: d, value: d })),
      },
    ],
    [tickets]
  );

  const getData = useCallback(
    ({ search, filters }: { search?: string; filters?: DataFilter[] } = {}) => {
      let result = tickets;

      if (search) {
        const q = search.toLowerCase();
        result = result.filter((t) =>
          t.short_description.toLowerCase().includes(q)
        );
      }

      if (filters) {
        for (const filter of filters) {
          if (!filter.value) continue;

          const selected = Array.isArray(filter.value)
            ? filter.value.map((v) =>
                typeof v === 'string' ? v : (v as { value: string }).value
              )
            : [filter.value as string];

          if (filter.id === 'status') {
            result = result.filter((t) =>
              selected.includes(normalizeStatus(t.status))
            );
          } else if (filter.id === 'domain') {
            result = result.filter((t) => selected.includes(t.domain));
          }
        }
      }

      return result;
    },
    [tickets]
  );

  if (!isLoading && errorMessage) {
    return (
      <Box sx={styles.errorState}>
        <Heading4>We can&apos;t find your tickets</Heading4>
        <Paragraph>
          <Link href="/connectors" style={linkButtonStyle}>
            Connect your tools
          </Link>
          {' to let Okta One track every ticket you file.'}
        </Paragraph>
      </Box>
    );
  }

  return (
    <DataView
      key={String(isLoading)}
      getData={getData}
      getRowId={(row) => row.number}
      availableLayouts={['table', 'list']}
      cardLayoutOptions={{
        itemProps: (ticket) => ({
          overline: ticket.domain,
          title: ticket.short_description,
          children: (
            <>
              <Box sx={styles.cardMetaRow}>
                <Status
                  label={normalizeStatus(ticket.status)}
                  severity={getStatusSeverity(ticket.status)}
                  variant="pill"
                />
                <Box sx={styles.cardMetaDate}>
                  {formatDate(ticket.created_at)}
                </Box>
              </Box>
              {renderTicketLink(ticket.number, ticket.url)}
            </>
          ),
        }),
      }}
      tableLayoutOptions={{ columns, hasColumnResizing: true }}
      isLoading={isLoading}
      isEmpty={!isLoading && tickets.length === 0}
      hasPagination={false}
      hasSearch={true}
      searchFieldLabel="Search by title"
      hasFilters={true}
      filters={filterOptions}
    />
  );
};
