import { render, screen } from '@testing-library/react';
import { MyTickets } from './MyTickets';
import { MOCK_TICKETS } from './data.mock';

const mockUseServiceNowTickets = jest.fn();

jest.mock('@/hooks/useServiceNowTickets', () => ({
  useServiceNowTickets: () => mockUseServiceNowTickets(),
}));

jest.mock('./components/TicketsTable', () => ({
  TicketsTable: ({
    tickets,
    isLoading,
    errorMessage,
  }: {
    tickets: ServiceNowTicket[];
    isLoading: boolean;
    errorMessage?: string;
  }) => (
    <div data-testid="tickets-table">
      {JSON.stringify({ count: tickets.length, isLoading, errorMessage })}
    </div>
  ),
}));

describe('MyTickets', () => {
  it('passes the loading state from the hook through to TicketsTable', () => {
    mockUseServiceNowTickets.mockReturnValue({
      tickets: [],
      isLoading: true,
      errorMessage: undefined,
    });

    render(<MyTickets />);

    expect(screen.getByTestId('tickets-table')).toHaveTextContent(
      JSON.stringify({ count: 0, isLoading: true })
    );
  });

  it('passes the error message from the hook through to TicketsTable', () => {
    const errorMessage =
      'Unable to load tickets. Make sure ServiceNow is connected.';
    mockUseServiceNowTickets.mockReturnValue({
      tickets: [],
      isLoading: false,
      errorMessage,
    });

    render(<MyTickets />);

    expect(screen.getByTestId('tickets-table')).toHaveTextContent(errorMessage);
  });

  it('passes an empty ticket list through to TicketsTable', () => {
    mockUseServiceNowTickets.mockReturnValue({
      tickets: [],
      isLoading: false,
      errorMessage: undefined,
    });

    render(<MyTickets />);

    expect(screen.getByTestId('tickets-table')).toHaveTextContent(
      JSON.stringify({ count: 0, isLoading: false })
    );
  });

  it('passes populated tickets through to TicketsTable', () => {
    mockUseServiceNowTickets.mockReturnValue({
      tickets: MOCK_TICKETS,
      isLoading: false,
      errorMessage: undefined,
    });

    render(<MyTickets />);

    expect(screen.getByTestId('tickets-table')).toHaveTextContent(
      JSON.stringify({ count: MOCK_TICKETS.length, isLoading: false })
    );
  });
});
