import { expect, test, type Page } from '@playwright/test';
import { testResourceName } from '../src/test-names';

async function dismissGuide(page: Page): Promise<void> {
  await page.addLocatorHandler(page.getByRole('dialog').filter({
    has: page.getByRole('heading', { name: 'Create Your Skill' }),
  }), async overlay => {
    await overlay.getByRole('button', { name: 'Close' }).click();
  });
}

test('SKB-007 empty skill source differs from a filtered no-results state @controlled @p1', async ({ page }) => {
  await dismissGuide(page);
  let emptySource = true;
  await page.route('**/api/studio/skills**', async route => {
    if (new URL(route.request().url()).pathname !== '/api/studio/skills') {
      await route.continue();
    } else if (emptySource) {
      await route.fulfill({ status: 200, json: [] });
    } else {
      await route.continue();
    }
  });

  await page.goto('/coworker-skills?owner=mine');
  await expect(page.getByRole('heading', { name: 'No coworker skills', exact: true })).toBeVisible();
  await expect(page.locator('tbody tr a[href^="/coworker-skills/"]')).toHaveCount(0);

  emptySource = false;
  await page.reload();
  const rows = page.locator('tbody tr a[href^="/coworker-skills/"]');
  await expect(rows.first()).toBeVisible();
  const search = page.getByRole('searchbox', { name: /Search coworker skills/ });
  await search.fill(testResourceName('no-such-skill'));
  await expect(page.getByRole('heading', { name: 'No coworker skills found' })).toBeVisible();
  await search.fill('');
  await expect(rows.first()).toBeVisible();
});

test('SKB-008 skill list recovers from a server error @controlled @p1', async ({ page }) => {
  test.setTimeout(90_000);
  await dismissGuide(page);
  let recover = false;
  await page.route('**/api/studio/skills**', async route => {
    if (new URL(route.request().url()).pathname !== '/api/studio/skills') {
      await route.continue();
    } else if (recover) {
      await route.continue();
    } else {
      await route.fulfill({ status: 500, json: { detail: 'temporary failure' } });
    }
  });

  await page.goto('/coworker-skills?owner=mine');
  await expect(page.getByRole('heading', { name: 'Unable to load coworker skills' })).toBeVisible({ timeout: 45_000 });
  recover = true;
  await page.getByRole('button', { name: 'Retry' }).click();
  await expect(page.locator('tbody tr a[href^="/coworker-skills/"]').first()).toBeVisible();
  await expect(page.getByRole('heading', { name: 'Unable to load coworker skills' })).toHaveCount(0);
});

test('TOL-004 empty Tools response shows its empty state @controlled @p1', async ({ page }) => {
  await dismissGuide(page);
  await page.route('**/api/studio/tools**', async route => {
    if (new URL(route.request().url()).pathname === '/api/studio/tools') {
      await route.fulfill({ status: 200, json: [] });
    } else {
      await route.continue();
    }
  });
  await page.goto('/tools');
  await expect(page.getByRole('heading', { name: 'No MCP servers' })).toBeVisible();
  await expect(page.locator('tbody tr a[href^="#"]')).toHaveCount(0);
  await expect(page.getByRole('button', { name: 'Register tool' }).first()).toBeVisible();
});

test('TOL-004 Tools list error retries and restores server rows @controlled @p1', async ({ page }) => {
  test.setTimeout(90_000);
  await dismissGuide(page);
  let recover = false;
  await page.route('**/api/studio/tools**', async route => {
    if (new URL(route.request().url()).pathname !== '/api/studio/tools') {
      await route.continue();
    } else if (recover) {
      await route.continue();
    } else {
      await route.fulfill({ status: 500, json: { detail: 'temporary failure' } });
    }
  });

  await page.goto('/tools');
  await expect(page.getByRole('heading', { name: 'Unable to load MCP servers' })).toBeVisible({ timeout: 45_000 });
  recover = true;
  await page.getByRole('button', { name: 'Retry' }).click();
  await expect(page.getByRole('heading', { name: 'MCP Servers', exact: true })).toBeVisible();
  await expect(page.locator('tbody tr a[href^="#"]').first()).toBeVisible();
});
