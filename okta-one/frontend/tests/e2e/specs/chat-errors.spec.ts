import { expect, test } from '../support/fixtures';
import { openApp, sendMessage } from '../support/chat';

test.describe.serial('mock chat error handling', () => {
  test('streamed SSE error is shown from the agent message', async ({
    sharedPage: page,
  }) => {
    await openApp(page);

    await sendMessage(page, 'mock sse error');

    await expect(
      page.getByText('Mock streamed error from agent')
    ).toBeVisible();
    await expect(page.getByPlaceholder(/Ask anything/i)).toBeEnabled();
  });

  test('non-OK upstream response shows the upstream error detail', async ({
    sharedPage: page,
  }) => {
    await openApp(page);

    await sendMessage(page, 'mock upstream error');

    await expect(
      page.getByText('Mock upstream failure from agent service')
    ).toBeVisible();
    await expect(page.getByPlaceholder(/Ask anything/i)).toBeEnabled();
  });

  test('thrown upstream fetch failure shows the generic stream failure message', async ({
    sharedPage: page,
  }) => {
    await openApp(page);

    await sendMessage(page, 'mock upstream throw');

    await expect(
      page.getByText('Something went wrong. Please try again.')
    ).toBeVisible();
    await expect(page.getByPlaceholder(/Ask anything/i)).toBeEnabled();
  });

  test('history load failure shows the thread error state', async ({
    sharedPage: page,
  }) => {
    await openApp(page, '/thread/mock-history-error');

    await expect(
      page.getByText("Couldn't load this conversation.")
    ).toBeVisible();
    await expect(page.getByPlaceholder(/Ask anything/i)).toBeVisible();
  });
});
