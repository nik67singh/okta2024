export const MOCK_TICKETS: ServiceNowTicket[] = [
  {
    id: 'INC0787880',
    number: 'INC0787880',
    short_description: 'User unable to access ITSD - cannot login',
    description:
      'The user is unable to login to the ITSD portal and is receiving a 403 error when attempting to access the site.',
    status: 'Open',
    created_at: '2026-07-15T09:00:00.000Z',
    url: 'https://example.service-now.com/nav_to.do?uri=incident.do?sys_id=abc123',
    domain: 'IT',
  },
  {
    id: 'HR0023451',
    number: 'HR0023451',
    short_description: 'Update direct deposit bank account',
    description:
      'Need to change direct deposit to a new account at a different bank.',
    status: '2',
    created_at: '2026-07-20T13:00:00.000Z',
    url: 'https://example.service-now.com/nav_to.do?uri=hr_case.do?sys_id=pqr678',
    domain: 'HR',
  },
];

export const MOCK_TICKETS_RESPONSE: ServiceNowTicketsResponse = {
  tickets: MOCK_TICKETS,
};

export const MOCK_EMPTY_RESPONSE: ServiceNowTicketsResponse = {
  tickets: [],
};

export const MOCK_NOT_LINKED_RESPONSE = {
  tickets: [],
  notLinked: true,
};
