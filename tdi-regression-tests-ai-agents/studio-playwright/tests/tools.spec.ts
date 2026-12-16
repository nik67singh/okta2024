import { expect, test } from '@playwright/test';

test('TOL-001 grouped server list matches distinct MCP servers @real @p1', async ({ page }) => {
  const response = await page.request.get('/api/studio/tools');
  expect(response.ok(), `Tools API returned HTTP ${response.status()}`).toBe(true);
  const tools = await response.json() as Array<{
    mcpServerName?: string | null; name?: string | null; mcpUrl?: string | null;
  }>;
  expect(tools.length, 'Need real Dev MCP tools').toBeGreaterThan(0);
  const names = new Set(tools.map(tool =>
    `${(tool.mcpServerName || tool.name || 'N/A').trim().toLowerCase()}|${tool.mcpUrl?.trim() ?? ''}`));

  await page.goto('/tools');
  await expect(page.getByRole('heading', { name: 'MCP Servers' })).toBeVisible();
  await expect(page.getByRole('navigation', { name: 'Pagination' }))
    .toContainText(new RegExp(`of ${names.size} rows`));
});

test('TOL-005 registration explains the request process without opening a write form @real @p1', async ({ page }) => {
  await page.goto('/tools');
  await expect(page.getByRole('heading', { name: 'MCP Servers' })).toBeVisible();
  await page.getByRole('button', { name: 'Register tool' }).click();
  const dialog = page.getByRole('dialog', { name: 'Tool registration disabled' });
  await expect(dialog).toContainText('Self-registration for tools is currently disabled');
  const requestLink = dialog.getByRole('link', { name: '#oktaonestudio-uat-tool-requests' });
  await expect(requestLink).toHaveAttribute('target', '_blank');
  await expect(requestLink).toHaveAttribute('rel', /noreferrer/);
  await expect(dialog.getByRole('textbox')).toHaveCount(0);
  await dialog.getByRole('button', { name: 'Close' }).last().click();
  await expect(dialog).toBeHidden();
});

test('TOL-008 tool list does not return credential fields @real @p0', async ({ request }) => {
  const response = await request.get('/api/studio/tools');
  expect(response.ok(), `Tools API returned HTTP ${response.status()}`).toBe(true);
  const tools = await response.json() as Array<Record<string, unknown>>;
  expect(Array.isArray(tools)).toBe(true);
  expect(tools.length, 'Need a real Dev tool to check credential redaction').toBeGreaterThan(0);
  for (const tool of tools) {
    const keys = Object.keys(tool);
    expect(keys, 'Tool response exposed a secret locator or credential').not.toContain('awsSecretName');
    expect(keys).not.toContain('apiKey');
    expect(keys).not.toContain('clientSecret');
    expect(keys).not.toContain('bearerToken');
  }
});

test('TOL-014 discovery rejects unsafe MCP destinations before connecting @real @p0', async ({ request }) => {
  for (const mcpUrl of [
    'http://127.0.0.1:8000/mcp',
    'http://10.0.0.1/mcp',
    'http://169.254.169.254/latest/meta-data',
    'file:///etc/passwd',
  ]) {
    const response = await request.post('/api/studio/tools/discover', {
      data: { mcpUrl, authMethod: 'none' },
      timeout: 15_000,
    });
    expect([400, 422], `${mcpUrl} was not rejected by discovery`).toContain(response.status());
  }
});

test('TOL-015 M2M discovery rejects an insecure token endpoint @real @p0', async ({ request }) => {
  const response = await request.post('/api/studio/tools/discover', {
    data: {
      mcpUrl: 'https://1.1.1.1/mcp',
      authMethod: 'm2m_auth0',
      auth0ClientId: 'e2e-validation-only',
      auth0ClientSecret: 'e2e-validation-only',
      auth0TokenUrl: 'http://example.com/token',
    },
    timeout: 15_000,
  });
  expect(response.status(), 'An HTTP M2M token URL reached discovery').toBe(400);
});
