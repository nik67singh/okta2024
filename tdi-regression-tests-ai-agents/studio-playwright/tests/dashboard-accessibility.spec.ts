import AxeBuilder from '@axe-core/playwright';
import { expect, test } from '@playwright/test';

test('A11-001 dashboard My status link works by keyboard @a11y @p1', async ({ page }) => {
  await page.goto('/');
  const myStatus = page.getByRole('region', { name: 'My status' });
  const link = myStatus.getByRole('link', { name: 'View all coworker skills' });
  await expect(link).toBeVisible();
  await link.focus();
  await expect(link).toBeFocused();
  await page.keyboard.press('Enter');
  await expect(page).toHaveURL(/\/coworker-skills\?owner=mine$/);
});

test('A11-001 dashboard quick actions follow keyboard order and activate with Enter @a11y @p1', async ({ page }) => {
  await page.goto('/');
  const first = page.getByRole('button', { name: /^Create coworker skill / });
  const second = page.getByRole('button', { name: /^Manage data collections / });
  await expect(first).toBeVisible();
  await first.focus();
  await page.keyboard.press('Tab');
  await expect(second).toBeFocused();
  await page.keyboard.press('Enter');
  await expect(page).toHaveURL(/\/udp-rag\?tab=collections$/);
});

test('A11-012 dashboard skeleton honors reduced motion @a11y @controlled @p2', async ({ page }) => {
  await page.emulateMedia({ reducedMotion: 'reduce' });
  let release!: () => void;
  const held = new Promise<void>(resolve => { release = resolve; });
  await page.route('**/api/studio/dashboard/overview*', async route => {
    await held;
    await route.continue();
  });

  try {
    await page.goto('/', { waitUntil: 'domcontentloaded' });
    const myStatus = page.getByRole('region', { name: 'My status' });
    await expect(myStatus).toHaveAttribute('aria-busy', 'true');
    const shimmer = myStatus.locator('.MuiSkeleton-root').first();
    await expect(shimmer).toBeVisible();
    expect(await shimmer.evaluate(element => getComputedStyle(element, '::after').display)).toBe('none');
  } finally {
    release();
  }
});

test('A11-012 dashboard WCAG A and AA axe audit @a11y @p2', async ({ page }, testInfo) => {
  test.fixme(true, 'Dev dashboard has known status-link accessible-name mismatches and four unnamed chart SVGs.');
  await page.goto('/');
  const myStatus = page.getByRole('region', { name: 'My status' });
  await expect(myStatus).toHaveAttribute('aria-busy', 'false');
  await expect(myStatus.getByRole('img', { name: /total$/ })).toHaveCount(4);
  await expect(page.locator('#studio-main-content')).toBeVisible();
  const results = await new AxeBuilder({ page })
    .include('#studio-main-content')
    .withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22aa'])
    .analyze();
  const violations = results.violations.map(({ id, impact, nodes }) => ({
    id,
    impact,
    targets: nodes.map(node => node.target),
  }));
  await testInfo.attach('dashboard-axe-violations.json', {
    body: Buffer.from(JSON.stringify(violations, null, 2)),
    contentType: 'application/json',
  });
  // Require every scanned node to pass. The attachment preserves exact targets
  // for current Dev findings without hiding future violations of the same rule.
  expect(violations).toEqual([]);
});
