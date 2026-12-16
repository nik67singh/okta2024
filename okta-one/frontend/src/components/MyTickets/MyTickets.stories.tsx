import type { Meta, StoryObj } from '@storybook/nextjs-vite';
import { MyTickets } from './MyTickets';
import {
  MOCK_TICKETS_RESPONSE,
  MOCK_EMPTY_RESPONSE,
  MOCK_NOT_LINKED_RESPONSE,
} from './data.mock';

const mockFetch = (response: unknown, delayMs = 0) => {
  global.fetch = (() =>
    new Promise((resolve) =>
      setTimeout(
        () => resolve({ ok: true, json: async () => response }),
        delayMs
      )
    )) as unknown as typeof fetch;
};

const meta = {
  title: 'Components/My Tickets',
  component: MyTickets,
  tags: ['autodocs'],
} satisfies Meta<typeof MyTickets>;

export default meta;
type Story = StoryObj<typeof meta>;

export const Populated: Story = {
  decorators: [
    (Story) => {
      mockFetch(MOCK_TICKETS_RESPONSE);
      return <Story />;
    },
  ],
};

export const Loading: Story = {
  decorators: [
    (Story) => {
      mockFetch(MOCK_TICKETS_RESPONSE, 1_000_000);
      return <Story />;
    },
  ],
};

export const Empty: Story = {
  decorators: [
    (Story) => {
      mockFetch(MOCK_EMPTY_RESPONSE);
      return <Story />;
    },
  ],
};

export const NotLinked: Story = {
  decorators: [
    (Story) => {
      mockFetch(MOCK_NOT_LINKED_RESPONSE);
      return <Story />;
    },
  ],
};
