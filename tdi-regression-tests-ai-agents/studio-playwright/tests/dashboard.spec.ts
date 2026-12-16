import { expect, test } from '@playwright/test';

type DashboardOverview = Record<string, {
  total: number;
  statuses: Record<string, number>;
  error: string | null;
}>;

type Access = {
  email: string;
  isSuperAdmin: boolean;
  assumption: { role: string } | null;
  ownership: Record<string, string[] | undefined>;
};

const skillStatuses = ['Draft', 'Staging', 'Pending', 'Active', 'Failed', 'Deactivated'];
const sourceStatuses = ['Active', 'Pending', 'Draft', 'Failed'];
const sourceBucket: Record<string, string> = {
  active: 'Active', ready: 'Active', approved: 'Pending', pending_review: 'Pending',
  pending: 'Pending', draft: 'Draft', rejected: 'Failed', failed: 'Failed',
};

function countsFor<T extends { id: string; status: string }>(
  rows: T[], ownedIds: Set<string>, labels: string[], bucket: (status: string) => string | undefined,
): Record<string, number> {
  const counts = Object.fromEntries(labels.map(label => [label, 0])) as Record<string, number>;
  for (const row of rows) {
    if (!ownedIds.has(row.id)) continue;
    const label = bucket(row.status.toLowerCase());
    if (label && label in counts) counts[label]++;
  }
  return counts;
}

function listedRows(text: string): number {
  const match = text.match(/(?:of )?(\d+) rows/);
  if (!match) throw new Error(`Could not read row total from: ${text}`);
  return Number(match[1]);
}

test('DASH-002 and DASH-003 personal skill and source counts follow live owner grants @real @p0', async ({ page }) => {
  const [accessResponse, skillResponse, sourceResponse, overviewResponse] = await Promise.all([
    page.request.get('/api/studio/rbac/access'),
    page.request.get('/api/studio/skills'),
    page.request.get('/api/studio/rag/data-sources'),
    page.request.get('/api/studio/dashboard/overview'),
  ]);
  for (const response of [accessResponse, skillResponse, sourceResponse, overviewResponse]) {
    expect(response.ok(), `HTTP ${response.status()} from ${response.url()}`).toBe(true);
  }
  const access = await accessResponse.json() as Access;
  const skills = await skillResponse.json() as Array<{ skill_id: string; status: string }>;
  const sources = await sourceResponse.json() as Array<{ id: string; status: string }>;
  const overview = await overviewResponse.json() as DashboardOverview;
  expect(access.isSuperAdmin).toBe(true);
  expect(access.assumption).toBeNull();
  const ownedSkills = new Set(access.ownership.skill ?? []);
  const ownedSources = new Set(access.ownership.udp_data_source ?? []);
  expect(skills.some(skill => !ownedSkills.has(skill.skill_id)), 'Need an unowned skill in Dev').toBe(true);
  expect(sources.some(source => !ownedSources.has(source.id)), 'Need an unowned source in Dev').toBe(true);

  const expectedSkills = countsFor(
    skills.map(skill => ({ id: skill.skill_id, status: skill.status })),
    ownedSkills, skillStatuses, status => skillStatuses.find(label => label.toLowerCase() === status),
  );
  const expectedSources = countsFor(sources, ownedSources, sourceStatuses, status => sourceBucket[status]);
  expect(overview.coworkerSkills.statuses).toEqual(expectedSkills);
  expect(overview.coworkerSkills.total).toBe(Object.values(expectedSkills).reduce((sum, count) => sum + count, 0));
  expect(overview.dataSources.statuses).toEqual(expectedSources);
  expect(overview.dataSources.total).toBe(Object.values(expectedSources).reduce((sum, count) => sum + count, 0));
});

test('DASH-004 and DASH-006 latest own scored runs exclude other users and incomplete runs @real @p0', async ({ page }) => {
  const [accessResponse, datasetsResponse, overviewResponse] = await Promise.all([
    page.request.get('/api/studio/rbac/access'),
    page.request.get('/api/studio/eval/datasets?all=true'),
    page.request.get('/api/studio/dashboard/overview'),
  ]);
  for (const response of [accessResponse, datasetsResponse, overviewResponse]) {
    expect(response.ok(), `HTTP ${response.status()} from ${response.url()}`).toBe(true);
  }
  const access = await accessResponse.json() as Access;
  const datasets = await datasetsResponse.json() as Array<{
    experiments?: Array<{ created_by?: string | null }>;
    my_latest_experiment?: {
      eval_id: string; created_by: string | null; status: string; total: number;
      metrics?: { routing_accuracy?: number; correctness?: number; hallucination?: number };
    } | null;
  }>;
  const overview = await overviewResponse.json() as DashboardOverview;
  const foreignRuns = datasets.flatMap(dataset => dataset.experiments ?? [])
    .filter(run => run.created_by && run.created_by !== access.email);
  expect(foreignRuns.length, 'Need another actor\'s Dev experiment for the ownership check').toBeGreaterThan(0);

  const expected = { Passed: 0, Failed: 0 };
  for (const dataset of datasets) {
    const run = dataset.my_latest_experiment;
    if (!run) continue;
    expect(run.created_by).toBe(access.email);
    if (run.status !== 'completed' || run.total <= 0) continue;
    const metrics = run.metrics;
    const values = [metrics?.routing_accuracy, metrics?.correctness, metrics?.hallucination];
    if (!values.every(value => typeof value === 'number' && Number.isFinite(value) && value >= 0 && value <= 1)) continue;
    // Preview scores are rounded. Fetch the raw run only at the pass boundary.
    const nearBoundary = values.some(value => Math.abs(value! - 0.8) < 0.001);
    let routing = metrics!.routing_accuracy!;
    let correctness = metrics!.correctness!;
    let faithfulness = metrics!.hallucination!;
    if (nearBoundary) {
      const rawResponse = await page.request.get(`/api/studio/eval/status/${run.eval_id}`);
      expect(rawResponse.ok()).toBe(true);
      const raw = await rawResponse.json() as {
        correct: number; total: number; avg_correctness: number; avg_hallucination: number;
      };
      routing = raw.correct / raw.total;
      correctness = raw.avg_correctness;
      faithfulness = raw.avg_hallucination;
    }
    expected[routing >= 0.8 && correctness >= 0.8 && faithfulness > 0.8 ? 'Passed' : 'Failed']++;
  }
  expect(overview.experiments.statuses).toEqual(expected);
  expect(overview.experiments.total).toBe(expected.Passed + expected.Failed);
});

test('DASH-006 overview totals and status counts stay finite and nonnegative @regression @p1', async ({ page }) => {
  const response = await page.request.get('/api/studio/dashboard/overview');
  expect(response.ok()).toBe(true);
  const overview = await response.json() as DashboardOverview;
  expect(Object.keys(overview).sort()).toEqual(['coworkerSkills', 'dataSources', 'experiments', 'tools']);
  for (const [section, summary] of Object.entries(overview)) {
    expect(Number.isSafeInteger(summary.total), `${section} total`).toBe(true);
    expect(summary.total, `${section} total`).toBeGreaterThanOrEqual(0);
    expect(summary.error, `${section} error`).toBeNull();
    let bucketTotal = 0;
    for (const [status, count] of Object.entries(summary.statuses)) {
      expect(Number.isSafeInteger(count), `${section}/${status} count`).toBe(true);
      expect(count, `${section}/${status} count`).toBeGreaterThanOrEqual(0);
      bucketTotal += count;
    }
    expect(bucketTotal, `${section} bucket sum`).toBe(summary.total);
  }
});

test('DASH-008 data, experiment, and tool drilldowns keep their intended filters @regression @p1', async ({ page }) => {
  const drilldowns = [
    { label: 'View all data sources', path: '/udp-rag', params: { tab: 'data-sources', dataSourceOwnership: 'mine' } },
    { label: 'View all latest experiments', path: '/datasets', params: { runBy: 'mine' } },
    { label: 'View all tools', path: '/tools', params: {} },
    { label: /^View active data sources:/, path: '/udp-rag', params: { tab: 'data-sources', dataSourceOwnership: 'mine', dataSourceStatus: 'active' } },
    { label: /^View passed latest experiments:/, path: '/datasets', params: { runBy: 'mine' } },
    { label: /^View active tools:/, path: '/tools', params: { status: 'active' } },
  ];

  for (const { label, path, params } of drilldowns) {
    await page.goto('/');
    await page.getByRole('region', { name: 'My status' }).getByRole('link', { name: label }).click();
    await expect(page).toHaveURL(url => url.pathname === path);
    const current = new URL(page.url());
    expect(current.pathname).toBe(path);
    for (const [key, value] of Object.entries(params)) {
      expect(current.searchParams.get(key), `${String(label)} ${key}`).toBe(value);
    }
  }
});

test('DASH-002 owned skill summary matches the My Coworker Skills list @regression @p0', async ({ page }) => {
  await page.goto('/');
  const skillLink = page.getByRole('region', { name: 'My status' })
    .getByRole('link', { name: 'View all coworker skills' });
  const totalLabel = await skillLink.getByRole('img', { name: /\d+ total/ }).getAttribute('aria-label');
  const total = Number(totalLabel?.match(/^(\d+) total$/)?.[1]);
  expect(Number.isInteger(total), `Unexpected skill total: ${totalLabel}`).toBe(true);

  await skillLink.click();
  await expect(page).toHaveURL(/\/coworker-skills\?owner=mine$/);
  const pagination = page.getByRole('navigation', { name: 'Pagination' });
  await expect(pagination).toContainText(total === 0 ? '0 rows' : `of ${total} rows`);
  const listTotal = listedRows(await pagination.innerText());
  expect(listTotal).toBe(total);
});

test('DASH-008 skill status buckets open matching owned rows @regression @p1', async ({ page }) => {
  const statuses = ['draft', 'staging', 'pending', 'active', 'failed', 'deactivated'];

  for (const status of statuses) {
    await page.goto('/');
    const statusLink = page.getByRole('region', { name: 'My status' })
      .getByRole('link', { name: new RegExp(`^View ${status} coworker skills: (\\d+)$`) });
    const label = await statusLink.getAttribute('aria-label');
    const expectedTotal = Number(label?.match(/: (\d+)$/)?.[1]);
    expect(Number.isInteger(expectedTotal), `Unexpected status label: ${label}`).toBe(true);

    await statusLink.click();
    await expect(page).toHaveURL(new RegExp(`\/coworker-skills\\?owner=mine&dashboardStatus=${status}$`));
    await expect(page.getByRole('heading', { name: /^Coworker Skills \(\d+\)$/ })).toBeVisible();
    const rows = page.locator('tbody tr').filter({ has: page.locator('a[href^="/coworker-skills/"]') });
    if (expectedTotal === 0) {
      await expect(page.getByRole('heading', { name: 'No coworker skills found' })).toBeVisible();
      await expect(rows).toHaveCount(0);
    } else {
      const pagination = page.getByRole('navigation', { name: 'Pagination' });
      await expect(pagination).toContainText(`of ${expectedTotal} rows`);
      expect(listedRows(await pagination.innerText())).toBe(expectedTotal);
      for (const row of await rows.all()) {
        await expect(row).toContainText(status.toUpperCase());
      }
    }
  }
});

test('DASH-013 quick actions navigate to their intended pages @regression @p1', async ({ page, context }) => {
  const actions = [
    { name: /^Create coworker skill /, path: '/coworker-skills/create' },
    { name: /^Manage data collections /, path: '/udp-rag?tab=collections' },
    { name: /^Create data source /, path: '/udp-rag/sources/new' },
  ];

  for (const action of actions) {
    const actionPage = await context.newPage();
    try {
      await actionPage.goto('/');
      await actionPage.getByRole('button', { name: action.name }).click();
      await expect(actionPage).toHaveURL(new RegExp(`${action.path.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')}$`));
    } finally {
      await actionPage.close();
    }
  }
  await page.goto('/');
  const guide = page.getByRole('region', { name: 'Quick Start Guide' });
  await expect(guide).toBeVisible();
  const guideAction = guide.getByRole('button', { name: 'Check it out' });
  if (await guideAction.count()) {
    await expect(guideAction).toHaveAttribute('id', 'dashboard-quick-start-guide');
  }
});

test('DASH-013 chat quick action reaches play with an agent session @regression @p1', async ({ page }) => {
  test.fixme(true, 'Studio SSO does not establish the separate Okta One agent session needed for /play.');
  await page.goto('/');
  await page.getByRole('button', { name: /^Test your coworker skill / }).click();
  await expect(page).toHaveURL(/\/play$/);
});
