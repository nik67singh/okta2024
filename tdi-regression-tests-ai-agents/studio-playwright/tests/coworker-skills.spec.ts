import { test, expect } from '@playwright/test';
import { randomUUID } from 'node:crypto';
import { testResourceName } from '../src/test-names';

test('DASH-002 dashboard opens my coworker skills @canary @p0', async ({ page }) => {
  await page.goto('/');
  await expect(page.getByRole('navigation', { name: 'Main navigation' })).toBeVisible();
  await page.getByRole('link', { name: 'View all coworker skills' }).click();

  await expect(page).toHaveURL(/\/coworker-skills\?owner=mine$/);
  await expect(page.getByRole('heading', { name: /^Coworker Skills \(\d+\)$/ })).toBeVisible();
  await expect(page.getByRole('button', { name: /Ownership: My Coworker Skills/ })).toBeVisible();
  await expect(page.getByRole('searchbox', { name: /Search coworker skills/ })).toBeVisible();
  await expect(page.getByRole('button', { name: 'Create coworker skill' })).toBeVisible();
  await expect(page.getByRole('navigation', { name: 'Pagination' })).toContainText(/\d+-\d+ of \d+ rows/);
  await expect(page.locator('tbody tr').first()).toBeVisible();
  await expect(page.locator('tbody tr').first().locator('a[href^="/coworker-skills/"]')).toBeVisible();
});

test('SKB-006 my coworker skills pagination shows every listed row @inventory @p1', async ({ page }) => {
  await page.goto('/coworker-skills?owner=mine');
  const pagination = page.getByRole('navigation', { name: 'Pagination' });
  await expect(pagination).toContainText(/\d+-\d+ of \d+ rows/);
  const range = (await pagination.innerText()).match(/(\d+)-(\d+) of (\d+) rows/);
  expect(range).not.toBeNull();
  const pageSize = Number(range![2]) - Number(range![1]) + 1;
  const total = Number(range![3]);
  expect(total).toBeGreaterThan(0);

  const links = new Set<string>();
  for (let pageNumber = 0; pageNumber < Math.ceil(total / pageSize); pageNumber++) {
    const rows = page.locator('tbody tr');
    for (const href of await rows.locator('a[href^="/coworker-skills/"]').evaluateAll(
      anchors => anchors.map(anchor => anchor.getAttribute('href') || ''))) {
      expect(href).toMatch(/^\/coworker-skills\/[^/]+\?owner=mine$/);
      expect(links.has(href)).toBe(false);
      links.add(href);
    }
    const next = pagination.getByRole('button', { name: 'Next page' });
    if (pageNumber < Math.ceil(total / pageSize) - 1) {
      await expect(next).toBeEnabled();
      await next.click();
      await expect(pagination).toContainText(new RegExp(`${(pageNumber + 1) * pageSize + 1}-`));
    } else {
      await expect(next).toBeDisabled();
    }
  }
  expect(links.size).toBe(total);
});

test('SKB-002 search finds a skill without case sensitivity and clears cleanly @regression @p1', async ({ page }) => {
  await page.goto('/coworker-skills?owner=mine');
  const firstSkill = page.locator('tbody tr a[href^="/coworker-skills/"]').first();
  await expect(firstSkill).toBeVisible();
  const name = (await firstSkill.innerText()).trim();
  const search = page.getByRole('searchbox', { name: /Search coworker skills/ });

  await search.fill(` ${name.toUpperCase()} `);
  await expect(page.getByRole('link', { name, exact: true })).toBeVisible();
  await search.fill(testResourceName('no-match'));
  await expect(page.getByRole('heading', { name: 'No coworker skills found' })).toBeVisible();
  await expect(page.locator('tbody tr a[href^="/coworker-skills/"]')).toHaveCount(0);
  await search.fill('');
  await expect(page.getByRole('link', { name, exact: true })).toBeVisible();
});

test('SKB-003 owner filter switches between Mine and All @regression @p0', async ({ page }) => {
  await page.goto('/coworker-skills?owner=mine');
  const pagination = page.getByRole('navigation', { name: 'Pagination' });
  await expect(pagination).toContainText(/of \d+ rows/);
  const mineTotal = Number((await pagination.innerText()).match(/of (\d+) rows/)?.[1]);

  await page.getByRole('button', { name: 'Filters', exact: true }).click();
  await page.getByRole('menuitem', { name: /Ownership mine/ }).click();
  await page.getByRole('radio', { name: 'All Coworker Skills' }).check();
  await expect(page).toHaveURL(/\/coworker-skills\?owner=all$/);
  await page.keyboard.press('Escape');
  await page.keyboard.press('Escape');
  await expect(pagination).toContainText(/of \d+ rows/);
  const allTotal = Number((await pagination.innerText()).match(/of (\d+) rows/)?.[1]);
  expect(allTotal).toBeGreaterThanOrEqual(mineTotal);

  await page.getByRole('button', { name: 'Filters', exact: true }).click();
  await page.getByRole('menuitem', { name: /Ownership all/ }).click();
  await page.getByRole('radio', { name: 'My Coworker Skills' }).check();
  await expect(page).toHaveURL(/\/coworker-skills\?owner=mine$/);
  await page.keyboard.press('Escape');
  await page.keyboard.press('Escape');
  await expect(pagination).toContainText(`of ${mineTotal} rows`);
});

test('SKB-004 and SKB-005 status filter persists after reload @regression @p1', async ({ page }) => {
  await page.goto('/coworker-skills?owner=mine');
  const firstRow = page.locator('tbody tr').filter({ has: page.locator('a[href^="/coworker-skills/"]') }).first();
  await expect(firstRow).toBeVisible();
  const status = (await firstRow.locator('td').nth(1).innerText()).trim().toLowerCase();
  expect(['draft', 'staging', 'pending', 'active', 'failed', 'deactivated']).toContain(status);

  await page.getByRole('button', { name: 'Filters', exact: true }).click();
  await page.getByRole('menuitem', { name: /Status Any status/ }).click();
  await page.getByRole('checkbox', { name: new RegExp(`^${status}$`, 'i') }).check();
  await expect(page).toHaveURL(new RegExp(`\\?owner=mine&status=${status}$`));
  await page.keyboard.press('Escape');
  await page.keyboard.press('Escape');

  await page.reload();
  await expect(page.getByRole('button', { name: new RegExp(`Status: ${status}`, 'i') })).toBeVisible();
  const rows = page.locator('tbody tr').filter({ has: page.locator('a[href^="/coworker-skills/"]') });
  await expect(rows.first()).toBeVisible();
  for (const row of await rows.all()) {
    await expect(row.locator('td').nth(1)).toHaveText(status.toUpperCase());
  }
});

test('SKB-009 and SKB-011 skill details survive a direct link and close to the list @regression @p1', async ({ page }) => {
  await page.goto('/coworker-skills?owner=mine');
  const skill = page.locator('tbody tr a[href^="/coworker-skills/"]').first();
  await expect(skill).toBeVisible();
  const name = (await skill.innerText()).trim();
  const href = await skill.getAttribute('href');
  expect(href).toMatch(/^\/coworker-skills\/[a-f0-9-]+\?owner=mine$/);

  await skill.click();
  const details = page.getByRole('dialog', { name });
  await expect(details).toBeVisible();
  await expect(details.getByText('Status', { exact: true })).toBeVisible();
  await expect(details.getByText('Owner', { exact: true })).toBeVisible();
  await expect(page).toHaveURL(new RegExp(`${href!.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')}$`));

  await details.getByRole('button', { name: 'Close details' }).click();
  await expect(page).toHaveURL(/\/coworker-skills\?owner=mine$/);
  await page.goto(href!);
  await expect(page.getByRole('dialog', { name })).toBeVisible();
});

test('SKB-012 missing coworker skill detail shows recovery without stale data @regression @p1', async ({ page }) => {
  const missingId = randomUUID();
  await page.goto(`/coworker-skills/${missingId}?owner=mine`);
  const unavailable = page.getByRole('alert').filter({ hasText: 'Coworker skill unavailable' });
  await expect(unavailable).toContainText('This coworker skill does not exist or you do not have access to it.');
  await expect(page.getByRole('dialog').getByText('Status', { exact: true })).toHaveCount(0);
  await page.getByRole('dialog').getByRole('button', { name: 'Close details' }).click();
  await expect(page).toHaveURL(/\/coworker-skills\?owner=mine$/);
  await expect(page.getByRole('heading', { name: /^Coworker Skills \(\d+\)$/ })).toBeVisible();
});

test('SKB-006 name sorting orders the visible skill rows @regression @p1', async ({ page }) => {
  await page.goto('/coworker-skills?owner=mine');
  const names = page.locator('tbody tr a[href^="/coworker-skills/"]');
  await expect(names.first()).toBeVisible();
  await page.getByRole('button', { name: 'Sort by coworker skill name ascending' }).click();
  const ascending = (await names.allInnerTexts()).map(name => name.trim());
  expect(ascending).toEqual([...ascending].sort((a, b) => a.localeCompare(b)));

  await page.getByRole('button', { name: 'Sorted by coworker skill name ascending' }).click();
  const descending = (await names.allInnerTexts()).map(name => name.trim());
  expect(descending).toEqual([...descending].sort((a, b) => b.localeCompare(a)));
});
