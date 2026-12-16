import { expect, test } from '../support/fixtures';
import { openApp, visibleRecentLabels } from '../support/chat';

test.describe.serial('mock chat shell', () => {
  test('sidebar toggle, recents, editable seeded HITL, and Connect Apps navigation work', async ({
    sharedPage: page,
  }) => {
    await openApp(page, '/thread/mock-uat-thread-002');

    await expect(
      page.getByRole('heading', { name: 'Create Hardware Incident' }).first()
    ).toBeVisible();
    await expect(page.getByText('Mock User').first()).toBeVisible();
    await expect(page.getByText('Bengaluru office').first()).toBeVisible();
    await expect(page.getByRole('button', { name: 'Continue' })).toBeVisible();
    await expect(page.getByRole('button', { name: 'Cancel' })).toBeVisible();

    await page.getByRole('button', { name: 'Close navigation' }).click();
    await expect(
      page.getByRole('button', { name: 'Expand sidebar' })
    ).toBeVisible();
    await page.getByRole('button', { name: 'Expand sidebar' }).click();
    await expect(page.getByText('New Chat', { exact: true })).toBeVisible();

    const recents = await visibleRecentLabels(page);
    expect(recents.length).toBeGreaterThanOrEqual(3);

    for (const label of recents.slice(0, 3)) {
      await page.getByText(label, { exact: true }).first().click();
      await expect(page).toHaveURL(/\/thread\//);
      await expect(page.getByText('Could not load thread')).toHaveCount(0);
      await expect(page.getByPlaceholder(/Ask anything/i)).toBeVisible();
    }

    await page.getByText('New Chat', { exact: true }).click();
    await expect(page).toHaveURL(/\/$/);
    await expect(page.getByPlaceholder(/Ask anything/i)).toBeFocused();

    await page.getByText('Connect Tools', { exact: false }).click();
    await expect(page).toHaveURL(/\/connectors$/);
    await expect(
      page.getByRole('heading', { name: 'Connect apps' })
    ).toBeVisible();
    await expect(
      page.getByRole('heading', { name: 'ServiceNow' })
    ).toBeVisible();
    await expect(page.getByRole('heading', { name: 'Workday' })).toBeVisible();
  });
});
