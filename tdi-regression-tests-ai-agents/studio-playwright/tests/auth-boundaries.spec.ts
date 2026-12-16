import { expect, request, test } from '@playwright/test';

test('AUTH-002 anonymous direct entry redirects protected Studio pages to sign-in @real @p0', async ({ browser }) => {
  const baseURL = test.info().project.use.baseURL;
  const anonymousState = { cookies: [], origins: [] };
  const api = await request.newContext({ baseURL, storageState: anonymousState });
  try {
    for (const path of [
      '/', '/digital-coworkers', '/coworker-skills?owner=mine',
      '/coworker-skills/create', '/coworker-skills/reviewers',
      '/tools', '/udp-rag?dataSourceOwnership=mine&collectionOwnership=mine',
      '/datasets', '/observability', '/chat',
    ]) {
      const response = await api.get(path, { maxRedirects: 0 });
      expect(response.status(), `${path} did not redirect an anonymous visitor`).toBe(307);
      const location = new URL(response.headers().location, baseURL);
      expect(location.pathname, `${path} redirected outside sign-in`).toBe('/signin');
      expect(location.searchParams.get('returnTo')).toBe(path);
    }
  } finally {
    await api.dispose();
  }

  const context = await browser.newContext({ baseURL, storageState: anonymousState });
  try {
    const page = await context.newPage();
    await page.goto('/coworker-skills?owner=mine');
    await expect(page).toHaveURL(/\/signin\?returnTo=/);
    await expect(page.getByRole('button', { name: 'Continue with Okta' })).toBeVisible();
    await expect(page.getByTestId('studio-app-shell')).toHaveCount(0);
  } finally {
    await context.close();
  }
});

test('AUTH-014 unsupported assumed roles are rejected without changing access @real @p1', async ({ request }) => {
  const before = await request.get('/api/studio/rbac/access');
  expect(before.ok()).toBe(true);
  const baseline = await before.json() as { effectiveRole: string; assumption: unknown };
  expect(baseline.assumption).toBeNull();

  try {
    for (const body of [{ role: 'super_admin' }, { role: 'unknown' }, {}]) {
      const response = await request.post('/api/studio/rbac/role-assumption', { data: body });
      expect(response.status(), `Invalid role ${JSON.stringify(body)} was accepted`).toBe(422);
      const access = await request.get('/api/studio/rbac/access');
      expect(access.ok()).toBe(true);
      expect(await access.json()).toMatchObject({
        effectiveRole: baseline.effectiveRole,
        assumption: null,
      });
    }
  } finally {
    const current = await request.get('/api/studio/rbac/access');
    expect(current.ok(), 'Could not check role after invalid assumption probe').toBe(true);
    if ((await current.json() as { assumption: unknown }).assumption) {
      const reverted = await request.delete('/api/studio/rbac/role-assumption');
      expect(reverted.status(), 'Could not restore role after invalid assumption probe').toBe(204);
    }
    const restored = await request.get('/api/studio/rbac/access');
    expect(restored.ok()).toBe(true);
    expect(await restored.json()).toMatchObject({
      effectiveRole: baseline.effectiveRole,
      assumption: null,
    });
  }
});

test('AUTH-015 reverting without an active assumption is idempotent @real @p0', async ({ request }) => {
  const before = await request.get('/api/studio/rbac/access');
  expect(before.ok()).toBe(true);
  const baseline = await before.json() as { effectiveRole: string; isSuperAdmin: boolean; assumption: unknown };
  expect(baseline).toMatchObject({ effectiveRole: 'super_admin', isSuperAdmin: true, assumption: null });

  for (let attempt = 0; attempt < 2; attempt++) {
    const response = await request.delete('/api/studio/rbac/role-assumption');
    expect(response.status()).toBe(204);
    const access = await request.get('/api/studio/rbac/access');
    expect(access.ok()).toBe(true);
    expect(await access.json()).toMatchObject({
      effectiveRole: baseline.effectiveRole,
      isSuperAdmin: true,
      assumption: null,
    });
  }
});
