import { render } from '@testing-library/react';
import { ReactNode } from 'react';
import { TicketsTable } from './TicketsTable';
import { MOCK_TICKETS } from './data.mock';

let renderSecurityFixture = false;

interface MockCardItemProps {
  children?: ReactNode;
}

interface MockCardLayoutOptions {
  itemProps?: (ticket: ServiceNowTicket) => MockCardItemProps;
}

interface MockTableColumn {
  Cell?: (args: { row: { original: ServiceNowTicket } }) => ReactNode;
}

interface MockTableLayoutOptions {
  columns?: MockTableColumn[];
}

interface MockDataViewProps {
  getData?: () => ServiceNowTicket[];
  cardLayoutOptions?: MockCardLayoutOptions;
  tableLayoutOptions?: MockTableLayoutOptions;
  isLoading?: boolean;
  isEmpty?: boolean;
}

jest.mock('@okta/odyssey-react-mui/labs', () => ({
  DataView: ({
    getData,
    cardLayoutOptions,
    tableLayoutOptions,
    isLoading,
    isEmpty,
  }: MockDataViewProps) => {
    if (isLoading) return <div data-testid="tickets-loading">Loading…</div>;
    if (isEmpty)
      return (
        <div data-testid="tickets-empty">No tickets in the last 3 months.</div>
      );

    if (!renderSecurityFixture) {
      return <div data-testid="tickets-list" />;
    }

    const ticket = getData?.()[0] ?? {
      id: 'unsafe',
      number: 'INC-UNSAFE',
      short_description: 'Unsafe ticket',
      description: '',
      status: 'Open',
      created_at: '2026-07-15T09:00:00.000Z',
      url: 'javascript:alert(1)',
      domain: 'IT',
    };

    const cardProps = cardLayoutOptions?.itemProps?.(ticket);

    return (
      <div data-testid="tickets-list">
        <div data-testid="ticket-table-cell">
          {tableLayoutOptions?.columns?.[0]?.Cell?.({
            row: { original: ticket },
          })}
        </div>
        <div data-testid="ticket-card-link">{cardProps?.children}</div>
      </div>
    );
  },
}));

describe('TicketsTable', () => {
  afterEach(() => {
    renderSecurityFixture = false;
  });

  it('renders loading state', () => {
    const { asFragment } = render(
      <TicketsTable tickets={[]} isLoading={true} />
    );
    expect(asFragment()).toMatchSnapshot();
  });

  it('renders empty state', () => {
    const { asFragment } = render(
      <TicketsTable tickets={[]} isLoading={false} />
    );
    expect(asFragment()).toMatchSnapshot();
  });

  it('renders error state', () => {
    const { asFragment } = render(
      <TicketsTable
        tickets={[]}
        isLoading={false}
        errorMessage="Unable to load tickets. Make sure ServiceNow is connected."
      />
    );
    expect(asFragment()).toMatchSnapshot();
  });

  it('renders tickets', () => {
    const { asFragment } = render(
      <TicketsTable tickets={MOCK_TICKETS} isLoading={false} />
    );
    expect(asFragment()).toMatchSnapshot();
  });

  it('does not render clickable links for unsafe ticket urls', () => {
    renderSecurityFixture = true;

    const { container, getAllByText } = render(
      <TicketsTable
        tickets={[
          {
            id: 'INC-UNSAFE',
            number: 'INC-UNSAFE',
            short_description: 'Unsafe ticket',
            description: '',
            status: 'Open',
            created_at: '2026-07-15T09:00:00.000Z',
            url: 'javascript:alert(1)',
            domain: 'IT',
          },
        ]}
        isLoading={false}
      />
    );

    expect(getAllByText('INC-UNSAFE').length).toBeGreaterThanOrEqual(2);
    expect(container.querySelector('a[href^="javascript:"]')).toBeNull();
  });
});
