import { expect, test } from '@playwright/test';

const overview = {
  coworkerSkills: { total: 2, statuses: { Draft: 2, Staging: 0, Pending: 0, Active: 0, Failed: 0, Deactivated: 0 }, error: null },
  dataSources: { total: 0, statuses: { Active: 0, Pending: 0, Draft: 0, Failed: 0 }, error: null },
  experiments: { total: 0, statuses: { Passed: 0, Failed: 0 }, error: null },
  tools: { total: 16, statuses: { Active: 16, Pending: 0, Disabled: 0 }, error: null },
};

test('DASH-001 delayed overview shows four loading sections before data @controlled @p1', async ({ page }) => {
  let release!: () => void;
  const held = new Promise<void>(resolve => { release = resolve; });
  await page.route('**/api/studio/dashboard/overview*', async route => {
    await held;
    await route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify(overview) });
  });

  await page.goto('/', { waitUntil: 'domcontentloaded' });
  const myStatus = page.getByRole('region', { name: 'My status' });
  await expect(myStatus).toHaveAttribute('aria-busy', 'true');
  const loadingY = (await myStatus.boundingBox())?.y;
  for (const title of ['Coworker skill', 'Data sources', 'Latest experiments', 'Tools']) {
    await expect(myStatus.getByRole('group', { name: title })).toBeVisible();
  }
  release();
  await expect(myStatus).toHaveAttribute('aria-busy', 'false');
  await expect(myStatus.getByRole('img', { name: /total$/ })).toHaveCount(4);
  expect((await myStatus.boundingBox())?.y).toBeCloseTo(loadingY!, 0);
  for (let visit = 0; visit < 2; visit++) {
    await page.goto('/');
    await expect(myStatus.getByRole('img', { name: /total$/ })).toHaveCount(4);
    expect((await myStatus.boundingBox())?.y).toBeCloseTo(loadingY!, 0);
  }
});

test('DASH-008 every nonzero status bucket has the matching drilldown URL @controlled @p1', async ({ page }) => {
  const full = Object.fromEntries(Object.entries(overview).map(([section, summary]) => [
    section,
    { ...summary, total: Object.keys(summary.statuses).length,
      statuses: Object.fromEntries(Object.keys(summary.statuses).map(status => [status, 1])) },
  ]));
  await page.route('**/api/studio/dashboard/overview*', route => route.fulfill({
    status: 200, contentType: 'application/json', body: JSON.stringify(full),
  }));
  await page.goto('/');
  const myStatus = page.getByRole('region', { name: 'My status' });
  await expect(myStatus.getByRole('img', { name: /total$/ })).toHaveCount(4);
  const buckets = [
    ...['draft', 'staging', 'pending', 'active', 'failed', 'deactivated'].map(status => ({
      name: `View ${status} coworker skills: 1`, href: `/coworker-skills?owner=mine&dashboardStatus=${status}`,
    })),
    ...['active', 'pending', 'draft', 'failed'].map(status => ({
      name: `View ${status} data sources: 1`, href: `/udp-rag?tab=data-sources&dataSourceOwnership=mine&dataSourceStatus=${status}`,
    })),
    ...['passed', 'failed'].map(status => ({
      name: `View ${status} latest experiments: 1`, href: '/datasets?runBy=mine',
    })),
    ...['active', 'pending', 'disabled'].map(status => ({
      name: `View ${status} tools: 1`, href: `/tools?status=${status}`,
    })),
  ];
  for (const { name, href } of buckets) {
    await expect(myStatus.getByRole('link', { name, exact: true })).toHaveAttribute('href', href);
  }
});

test('DASH-010 one failed section retries without hiding successful sections @controlled @p1', async ({ page }) => {
  let sectionRequests = 0;
  await page.route('**/api/studio/dashboard/overview*', async route => {
    const section = new URL(route.request().url()).searchParams.get('section');
    if (section === 'dataSources') {
      sectionRequests++;
      await route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify({ dataSources: overview.dataSources }) });
      return;
    }
    await route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify({
      ...overview,
      dataSources: { ...overview.dataSources, error: 'Controlled section failure' },
    }) });
  });

  await page.goto('/');
  const myStatus = page.getByRole('region', { name: 'My status' });
  await expect(myStatus.getByRole('alert')).toBeVisible();
  await expect(myStatus.getByRole('img', { name: /total$/ })).toHaveCount(3);
  await myStatus.getByRole('button', { name: 'Retry' }).click();
  await expect(myStatus.getByRole('alert')).toHaveCount(0);
  await expect(myStatus.getByRole('img', { name: /total$/ })).toHaveCount(4);
  expect(sectionRequests).toBe(1);
});

test('DASH-011 whole overview failure retries and replaces the error @controlled @p1', async ({ page }) => {
  let requests = 0;
  await page.route('**/api/studio/dashboard/overview*', async route => {
    requests++;
    // React Query retries a failed overview once before showing the error.
    if (requests <= 2) {
      await route.fulfill({ status: 500, contentType: 'application/json', body: JSON.stringify({ detail: 'Controlled overview failure' }) });
      return;
    }
    await route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify(overview) });
  });

  await page.goto('/');
  const myStatus = page.getByRole('region', { name: 'My status' });
  await expect(myStatus.getByRole('alert')).toBeVisible();
  await expect(myStatus.getByRole('img', { name: /total$/ })).toHaveCount(0);
  await myStatus.getByRole('button', { name: 'Retry' }).click();
  await expect(myStatus.getByRole('alert')).toHaveCount(0);
  await expect(myStatus.getByRole('img', { name: /total$/ })).toHaveCount(4);
  expect(requests).toBe(3);
});

test('DASH-009 empty personal summaries render truthful zero charts @controlled @p1', async ({ page }) => {
  const empty = Object.fromEntries(Object.entries(overview).map(([section, summary]) => [
    section,
    { ...summary, total: 0, statuses: Object.fromEntries(Object.keys(summary.statuses).map(status => [status, 0])) },
  ]));
  await page.route('**/api/studio/dashboard/overview*', route => route.fulfill({
    status: 200,
    contentType: 'application/json',
    body: JSON.stringify(empty),
  }));

  await page.goto('/');
  const myStatus = page.getByRole('region', { name: 'My status' });
  await expect(myStatus.getByRole('img', { name: '0 total' })).toHaveCount(4);
  for (const section of ['coworker skills', 'data sources', 'latest experiments', 'tools']) {
    await expect(myStatus.getByRole('link', { name: `View all ${section}` })
      .getByRole('img', { name: '0 total' })).toBeVisible();
  }
  await expect(myStatus).not.toContainText(/NaN|Infinity|undefined/);
  await expect(myStatus.getByRole('link', { name: /^View draft coworker skills: 0$/ })).toBeVisible();
});

test('DASH-012 charts and longest status labels do not overlap at desktop and narrow widths @controlled @p2', async ({ page }, testInfo) => {
  await page.route('**/api/studio/dashboard/overview*', route => route.fulfill({
    status: 200,
    contentType: 'application/json',
    body: JSON.stringify(overview),
  }));

  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto('/');
  const myStatus = page.getByRole('region', { name: 'My status' });
  const charts = myStatus.getByRole('img', { name: /total$/ });
  await expect(charts).toHaveCount(4);
  const desktopY = await Promise.all((await charts.all()).map(async chart => (await chart.boundingBox())?.y));
  expect(desktopY.every(y => y !== undefined)).toBe(true);
  expect(Math.max(...desktopY as number[]) - Math.min(...desktopY as number[])).toBeLessThanOrEqual(2);
  const skillChart = myStatus.getByRole('link', { name: 'View all coworker skills' })
    .getByRole('img', { name: '2 total' });
  const longestLabel = myStatus.getByRole('link', { name: /^View deactivated coworker skills:/ });
  for (const width of [1440, 1024, 390]) {
    await page.setViewportSize({ width, height: 844 });
    await page.evaluate(() => document.fonts.ready);
    // The sidebar changes layout after its media-query hook updates.
    await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth))
      .toBeLessThanOrEqual(width + 1);
    const chart = await skillChart.boundingBox();
    const label = await longestLabel.boundingBox();
    expect(chart).not.toBeNull();
    expect(label).not.toBeNull();
    await testInfo.attach(`dashboard-${width}px.png`, {
      body: await page.screenshot({ animations: 'disabled', fullPage: true }), contentType: 'image/png',
    });
    const overlapsOnBothAxes = label!.x < chart!.x + chart!.width &&
      label!.x + label!.width > chart!.x &&
      label!.y < chart!.y + chart!.height &&
      label!.y + label!.height > chart!.y;
    expect(overlapsOnBothAxes, `Legend overlaps donut at ${width}px`).toBe(false);
    expect(label!.x + label!.width, `Legend clips at ${width}px`).toBeLessThanOrEqual(width + 1);
  }

  await page.setViewportSize({ width: 390, height: 844 });
  await expect(charts).toHaveCount(4);
  const noHorizontalOverflow = await page.evaluate(() =>
    document.documentElement.scrollWidth <= window.innerWidth + 1);
  expect(noHorizontalOverflow).toBe(true);
  for (const chart of await charts.all()) {
    const box = await chart.boundingBox();
    expect(box).not.toBeNull();
    expect(box!.x).toBeGreaterThanOrEqual(0);
    expect(box!.x + box!.width).toBeLessThanOrEqual(391);
  }
});

test('DASH-013 guide action follows Pendo availability @controlled @p1', async ({ page }) => {
  await page.route('https://cdn.pendo.io/**', route => route.abort());
  await page.route('**/api/pendo/identity', route => route.fulfill({ status: 503, body: '' }));
  await page.goto('/');
  const guide = page.getByRole('region', { name: 'Quick Start Guide' });
  await expect(guide).toBeVisible();
  await expect(guide.getByRole('button', { name: 'Check it out' })).toHaveCount(0);

  await page.unroute('**/api/pendo/identity');
  await page.route('**/api/pendo/identity', route => route.fulfill({
    status: 200, contentType: 'application/json',
    body: JSON.stringify({ visitorId: 'dashboard-e2e-visitor', profileAttributes: {} }),
  }));
  await page.reload();
  await expect(guide.getByRole('button', { name: 'Check it out' }))
    .toHaveAttribute('id', 'dashboard-quick-start-guide');
});
