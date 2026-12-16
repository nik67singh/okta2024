import { expect, test } from '../support/fixtures';
import { expectThinking, openApp, sendMessage } from '../support/chat';

test.describe.serial('mock chat basics', () => {
  test('normal chat streams thinking, renders answer, copy, and feedback controls', async ({
    sharedPage: page,
  }) => {
    await page
      .context()
      .grantPermissions(['clipboard-read', 'clipboard-write']);
    await openApp(page);

    await sendMessage(page, 'hi');
    await expectThinking(page);
    await expect(page.getByText('Thanks for connecting!')).toBeVisible();

    await page.getByRole('button', { name: 'Copy response' }).first().click();
    await expect(page.getByRole('button', { name: 'Copied' })).toBeVisible();

    await page.getByRole('button', { name: 'Thumbs up' }).first().click();
    await expect(
      page.getByText('Thanks for your feedback!').first()
    ).toBeVisible();

    await page.getByRole('button', { name: 'Thumbs down' }).first().click();
    await expect(page.getByText('What felt off?')).toBeVisible();
    await page.getByText('Missing content').click();
    await page.getByRole('button', { name: 'Send feedback' }).click();
    await expect(
      page.getByText('Thanks for your feedback!').first()
    ).toBeVisible();
  });
});
