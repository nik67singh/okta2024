import { expect, test } from '../support/fixtures';
import { chooseOption, openApp } from '../support/chat';

const MESSAGE_COUNT = 12;
const fallbackResponses = (page: Parameters<typeof openApp>[0]) =>
  page.locator('p').filter({
    hasText: 'Thanks for connecting!',
  });

async function sendWhenReady(
  page: Parameters<typeof openApp>[0],
  text: string
) {
  const composer = page.getByPlaceholder(/Ask anything/i);
  await expect(composer).toBeVisible();
  await expect(composer).toBeEnabled();
  await composer.fill(text);
  await composer.press('Enter');
}

async function closeNavigation(page: Parameters<typeof openApp>[0]) {
  const closeButton = page.getByRole('button', { name: 'Close navigation' });
  if (await closeButton.isVisible().catch(() => false)) {
    await closeButton.click();
  }
  await expect(
    page.getByRole('button', { name: 'Expand sidebar' })
  ).toBeVisible();
}

test.describe.serial('mock chat resilience', () => {
  test('editable HITL form works with navigation closed', async ({
    sharedPage: page,
  }) => {
    await page.setViewportSize({ width: 1920, height: 1080 });
    await openApp(page);
    await closeNavigation(page);

    await sendWhenReady(page, 'I need to deploy to a new environment');
    await expect(
      page.getByRole('heading', { name: 'A few more details' })
    ).toBeVisible();
    await page.getByLabel('Which environment?').fill('prod');
    await chooseOption(page, 'Which region?', 'US East');
    await page.getByRole('button', { name: 'Continue' }).click();

    await expect(page.getByText('Submitted summary').first()).toBeVisible();
    await expect(
      page.getByText(/Thanks .+using|Thanks for connecting!/i)
    ).toBeVisible();
    await expect(
      page.getByRole('button', { name: 'Expand sidebar' })
    ).toBeVisible();
  });

  test('full-width chat works with navigation closed for a long conversation', async ({
    sharedPage: page,
  }) => {
    await page.setViewportSize({ width: 1920, height: 1080 });
    await openApp(page);
    await closeNavigation(page);

    for (let i = 1; i <= MESSAGE_COUNT; i += 1) {
      const message = `neutral ping ${String(i).padStart(2, '0')}`;
      await sendWhenReady(page, message);
      await expect(page.getByText(message, { exact: true })).toBeVisible();
      await expect(fallbackResponses(page).last()).toBeVisible();
      await expect(page.getByText('Could not load thread')).toHaveCount(0);
      await expect(
        page.getByText('Something went wrong. Please try again.')
      ).toHaveCount(0);
    }

    await expect(page).toHaveURL(/\/thread\//);
    await expect(page.getByPlaceholder(/Ask anything/i)).toBeEnabled();
    await expect(fallbackResponses(page).first()).toBeVisible();
  });
});
