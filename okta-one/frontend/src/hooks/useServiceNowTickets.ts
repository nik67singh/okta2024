import { useEffect, useState } from 'react';
import { apiFetch } from '@/lib/apiFetch';

const UNABLE_TO_LOAD_MESSAGE =
  'Unable to load tickets. Make sure ServiceNow is connected.';

interface TicketsApiResponse {
  tickets: ServiceNowTicket[];
  notLinked?: boolean;
  error?: boolean;
}

export const useServiceNowTickets = () => {
  const [tickets, setTickets] = useState<ServiceNowTicket[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [errorMessage, setErrorMessage] = useState<string | undefined>();

  useEffect(() => {
    apiFetch<TicketsApiResponse>('/api/servicenow/tickets')
      .then(({ tickets: incoming, notLinked, error }) => {
        if (notLinked || error) {
          setErrorMessage(UNABLE_TO_LOAD_MESSAGE);
        } else {
          setTickets(incoming);
        }
      })
      .catch(() => setErrorMessage(UNABLE_TO_LOAD_MESSAGE))
      .finally(() => setIsLoading(false));
  }, []);

  return { tickets, isLoading, errorMessage };
};
