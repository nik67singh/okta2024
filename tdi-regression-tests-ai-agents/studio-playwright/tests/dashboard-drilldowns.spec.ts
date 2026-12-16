import { expect, test } from '@playwright/test';

test('DASH-004 My runs includes an older own run when another user ran later @controlled @p0', async ({ page }) => {
  const ownDataset = '[e2e-test] - older-own-run';
  const otherDataset = '[e2e-test] - other-only-run';
  // The dataset page checks a separate Okta One connection and may auto-redirect
  // during a long suite. This case only tests the Studio list's own-run filter.
  await page.route('**/api/okta-one/auth/me', route => route.fulfill({
    status: 200, contentType: 'application/json', body: JSON.stringify({ agent_authorized: true }),
  }));
  await page.route('**/api/studio/eval/datasets?*', route => route.fulfill({
    status: 200,
    contentType: 'application/json',
    body: JSON.stringify([
      {
        id: 'dashboard-owned-older', name: ownDataset, example_count: 1, experiment_count: 2,
        last_run_by: 'another-builder@okta.com',
        experiments: [
          { eval_id: 'newer-other', created_by: 'another-builder@okta.com', status: 'completed' },
        ],
        my_latest_experiment: { eval_id: 'older-own', status: 'completed', total: 1,
          metrics: { routing_accuracy: 1, correctness: 1, hallucination: 1 } },
      },
      {
        id: 'dashboard-other-only', name: otherDataset, example_count: 1, experiment_count: 1,
        last_run_by: 'another-builder@okta.com',
        experiments: [
          { eval_id: 'only-other', created_by: 'another-builder@okta.com', status: 'completed' },
        ],
        my_latest_experiment: null,
      },
    ]),
  }));

  await page.goto('/datasets?runBy=mine');
  await expect(page.getByRole('link', { name: ownDataset, exact: true })).toBeVisible();
  await expect(page.getByRole('link', { name: otherDataset, exact: true })).toHaveCount(0);
  await expect(page.getByRole('navigation', { name: 'Pagination' })).toContainText('of 1 rows');
});

test('DASH-008 owned source drilldown applies status and ownership filters @real @p1', async ({ page }) => {
  const response = await page.request.get('/api/studio/dashboard/overview');
  expect(response.ok()).toBe(true);
  const overview = await response.json() as { dataSources: { statuses: { Active: number } } };
  const expected = overview.dataSources.statuses.Active;

  await page.goto('/');
  await page.getByRole('region', { name: 'My status' })
    .getByRole('link', { name: `View active data sources: ${expected}` }).click();
  await expect(page).toHaveURL(/\/udp-rag\?tab=data-sources&dataSourceOwnership=mine&dataSourceStatus=active$/);
  await expect(page.getByRole('button', { name: /Status: Active/ })).toBeVisible();
  await expect(page.getByRole('button', { name: /Ownership: My Data Sources/ })).toBeVisible();
  const pagination = page.getByRole('navigation', { name: 'Pagination' });
  await expect(pagination).toContainText(expected === 0 ? '0 rows' : `of ${expected} rows`);
  if (expected === 0) {
    await expect(page.getByRole('heading', { name: 'No matching data found' })).toBeVisible();
  }
});

test('DASH-007 and DASH-008 active tool count matches tools in grouped server rows @real @p1', async ({ page }) => {
  const response = await page.request.get('/api/studio/dashboard/overview');
  expect(response.ok()).toBe(true);
  const overview = await response.json() as { tools: { statuses: { Active: number } } };
  const expected = overview.tools.statuses.Active;

  await page.goto('/');
  await page.getByRole('region', { name: 'My status' })
    .getByRole('link', { name: `View active tools: ${expected}` }).click();
  await expect(page).toHaveURL(/\/tools\?status=active$/);
  await expect(page.getByRole('button', { name: /Status: Active/ })).toBeVisible();
  const pagination = page.getByRole('navigation', { name: 'Pagination' });
  await expect(pagination).toContainText(expected === 0 ? '0 rows' : /of \d+ rows/);

  let listedTools = 0;
  for (let pageNumber = 0; pageNumber < 100; pageNumber++) {
    for (const row of await page.locator('tbody tr').all()) {
      const cells = row.locator('td');
      if (await cells.count() < 3) continue;
      const value = (await cells.nth(2).innerText()).replaceAll(',', '').trim();
      expect(value).toMatch(/^\d+$/);
      listedTools += Number(value);
    }
    const next = pagination.getByRole('button', { name: 'Next page' });
    if (!await next.isEnabled()) break;
    await next.click();
  }
  expect(listedTools).toBe(expected);
});
