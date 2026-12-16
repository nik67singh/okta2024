import { expect, test } from '@playwright/test';
import { randomUUID } from 'node:crypto';
import { testResourceName } from '../src/test-names';

test('DCW-007 and DCW-013 unsaved coworker preview cancels without a write @real @p1', async ({ page }) => {
  let writes = 0;
  page.on('request', request => {
    if (request.method() === 'POST' && new URL(request.url()).pathname === '/api/studio/digital-coworkers') {
      writes++;
    }
  });
  await page.addLocatorHandler(page.getByRole('dialog').filter({
    has: page.getByRole('heading', { name: 'Create Your Skill' }),
  }), async overlay => {
    await overlay.getByRole('button', { name: 'Close' }).click();
  });

  await page.goto('/digital-coworkers');
  await page.getByRole('button', { name: 'Add digital coworker' }).click();
  const drawer = page.getByTestId('digital-coworker-drawer');
  await expect(page.getByRole('button', { name: 'Save' })).toBeDisabled();
  const name = testResourceName('coworker-preview');
  await page.getByRole('textbox', { name: 'Display name' }).fill(name);
  await page.getByRole('textbox', { name: 'Internal category name' }).fill(testResourceName('category-preview'));
  await page.getByRole('textbox', { name: 'Slug' }).fill(`e2e-test-preview-${randomUUID().slice(0, 8)}`);
  await expect(page.getByRole('heading', { name, exact: true })).toBeVisible();
  await expect(page.getByRole('button', { name: 'Save' })).toBeEnabled();
  await page.getByRole('button', { name: 'Cancel' }).click();
  await expect(drawer).toBeHidden();

  await page.getByRole('button', { name: 'Add digital coworker' }).click();
  await expect(page.getByRole('textbox', { name: 'Display name' })).toBeEmpty();
  await expect(page.getByRole('button', { name: 'Save' })).toBeDisabled();
  expect(writes).toBe(0);
});

test('DCW-002 coworker card links to its active skills @real @p0', async ({ page }) => {
  const response = await page.request.get('/api/studio/digital-coworkers');
  expect(response.ok(), `Coworker API returned HTTP ${response.status()}`).toBe(true);
  const data = await response.json() as {
    items: Array<{ display_name: string; skill_count: number }>;
  };
  const coworker = data.items.find(item => item.skill_count > 0);
  expect(coworker, 'Need a Dev coworker with an active skill').toBeDefined();

  await page.addLocatorHandler(page.getByRole('dialog').filter({
    has: page.getByRole('heading', { name: 'Create Your Skill' }),
  }), async overlay => {
    await overlay.getByRole('button', { name: 'Close' }).click();
  });
  await page.goto('/digital-coworkers');
  await expect(page.getByRole('heading', { name: coworker!.display_name, exact: true })).toBeVisible();
  const href = `/coworker-skills?category=${encodeURIComponent(coworker!.display_name)}&owner=all&status=active`;
  const link = page.locator(`a[href="${href}"]`);
  await expect(link).toHaveText(`${coworker!.skill_count} ${coworker!.skill_count === 1 ? 'skill' : 'skills'}`);
  await link.click();
  await expect(page).toHaveURL(new RegExp('\\/coworker-skills\\?category='));
  await expect(page.getByRole('heading', { name: /^Coworker Skills \(\d+\)$/ })).toBeVisible();
  await expect(page.getByRole('navigation', { name: 'Pagination' })).toContainText(
    new RegExp(`of ${coworker!.skill_count} rows`),
  );
});

test('DCW-004 coworker list shows loading and empty states @controlled @p1', async ({ page }) => {
  let releaseFirstResponse: (() => void) | undefined;
  const firstResponse = new Promise<void>(resolve => { releaseFirstResponse = resolve; });
  await page.route('**/api/studio/digital-coworkers**', async route => {
    await firstResponse;
    await route.fulfill({ status: 200, json: { items: [], total: 0 } });
  });

  try {
    await page.goto('/digital-coworkers');
    await expect(page.getByLabel('Loading coworkers')).toBeVisible();
    releaseFirstResponse?.();
    await expect(page.getByRole('heading', { name: 'No coworkers yet' })).toBeVisible();
  } finally {
    releaseFirstResponse?.();
  }
});

test('DCW-004 coworker list reports an API error and recovers on retry @controlled @p1', async ({ page }) => {
  test.setTimeout(90_000);
  const guide = page.getByRole('dialog').filter({
    has: page.getByRole('heading', { name: 'Create Your Skill' }),
  });
  await page.addLocatorHandler(guide, async overlay => {
    await overlay.getByRole('button', { name: 'Close' }).click();
  });
  let recover = false;
  await page.route('**/api/studio/digital-coworkers**', async route => {
    if (recover) {
      await route.fulfill({ status: 200, json: { items: [], total: 0 } });
    } else {
      await route.fulfill({ status: 500, json: { detail: 'temporary failure' } });
    }
  });

  await page.goto('/digital-coworkers');
  const error = page.getByRole('alert').filter({ hasText: 'Unable to load coworkers' });
  await expect(error).toBeVisible({ timeout: 45_000 });
  recover = true;
  await error.getByText('Try again', { exact: true }).click();
  await expect(page.getByRole('heading', { name: 'No coworkers yet' })).toBeVisible();
});
