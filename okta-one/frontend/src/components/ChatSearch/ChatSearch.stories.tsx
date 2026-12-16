import type { Meta, StoryObj } from '@storybook/nextjs-vite';
import { expect, fn, userEvent, waitFor, within } from 'storybook/test';
import { ChatSearch } from './ChatSearch';
import {
  MOCK_EMPTY_SEARCH_RESPONSE,
  MOCK_RECENTS,
  MOCK_SEARCH_RESPONSE,
} from './data.mock';

const mockFetch = (
  response: unknown,
  { delayMs = 0, ok = true }: { delayMs?: number; ok?: boolean } = {}
) => {
  global.fetch = (() =>
    new Promise((resolve) =>
      setTimeout(
        () =>
          resolve({ ok, status: ok ? 200 : 500, json: async () => response }),
        delayMs
      )
    )) as unknown as typeof fetch;
};

// The modal renders in a portal outside the story canvas.
const typeQuery = async (query: string) => {
  const input = await within(document.body).findByRole('textbox', {
    name: 'Search recent chats',
  });
  await userEvent.type(input, query);
};

const meta = {
  title: 'Components/Chat Search',
  component: ChatSearch,
  tags: ['autodocs'],
  parameters: { layout: 'fullscreen' },
  args: {
    isOpen: true,
    onClose: fn(),
    onSelect: fn(),
    recents: MOCK_RECENTS,
  },
} satisfies Meta<typeof ChatSearch>;

export default meta;
type Story = StoryObj<typeof meta>;

export const Recent: Story = {
  play: async () => {
    await expect(
      await within(document.body).findByText('Recent')
    ).toBeVisible();
  },
};

export const NoHistory: Story = {
  args: { recents: [] },
};

export const SearchResults: Story = {
  decorators: [
    (Story) => {
      mockFetch(MOCK_SEARCH_RESPONSE);
      return <Story />;
    },
  ],
  play: async () => {
    await typeQuery('firewall');
    const body = within(document.body);
    await waitFor(() =>
      expect(body.getByText('Search results (3)')).toBeVisible()
    );
    await expect(body.getByText('Last activity')).toBeVisible();
  },
};

export const NoResults: Story = {
  decorators: [
    (Story) => {
      mockFetch(MOCK_EMPTY_SEARCH_RESPONSE);
      return <Story />;
    },
  ],
  play: async () => {
    await typeQuery('zzzz');
    await within(document.body).findByText(
      'No relevant history found. Try something else.'
    );
  },
};

export const Loading: Story = {
  decorators: [
    (Story) => {
      mockFetch(MOCK_SEARCH_RESPONSE, { delayMs: 1_000_000 });
      return <Story />;
    },
  ],
  play: async () => {
    await typeQuery('firewall');
  },
};

export const SearchFailed: Story = {
  decorators: [
    (Story) => {
      mockFetch({}, { ok: false });
      return <Story />;
    },
  ],
  play: async () => {
    await typeQuery('firewall');
    await within(document.body).findByText(
      'Something went wrong. Please try again.'
    );
  },
};
