import { expect, request, test, type Page } from '@playwright/test';

type AssumedRole = 'owner' | 'skill_sme' | 'any_user';
type Access = {
  email: string;
  effectiveRole: string;
  isSuperAdmin: boolean;
  canAssumeRole: boolean;
  assumption: { role: AssumedRole } | null;
  ownership: { skill?: string[] };
  policies: Record<string, { allowed: boolean; filterByOwner: boolean }>;
};
let assumptionAttempted = false;

async function restoreSuperAdmin(): Promise<void> {
  if (!assumptionAttempted) return;
  // Use the original login state. The browser's split Auth.js session cookie can
  // be cleared after a redirect, but role assumption remains active on the server.
  const { baseURL, storageState } = test.info().project.use;
  const api = await request.newContext({ baseURL, storageState });
  try {
    const current = await api.get('/api/studio/rbac/access', { timeout: 15_000 });
    expect(current.ok(), 'Could not check the role before cleanup').toBe(true);
    if ((await current.json() as Access).assumption) {
      const reverted = await api.delete('/api/studio/rbac/role-assumption', { timeout: 15_000 });
      expect(reverted.status(), 'Could not restore the real Super Admin role').toBe(204);
    }
    const restored = await api.get('/api/studio/rbac/access', { timeout: 15_000 });
    expect(restored.ok(), 'Could not verify the restored role').toBe(true);
    expect(await restored.json() as Access).toMatchObject({
      assumption: null,
      effectiveRole: 'super_admin',
      isSuperAdmin: true,
    });
    assumptionAttempted = false;
  } finally {
    await api.dispose();
  }
}

async function accessFor(page: Page): Promise<Access> {
  const response = await page.request.get('/api/studio/rbac/access', { timeout: 15_000 });
  expect(response.ok(), `RBAC access returned HTTP ${response.status()}`).toBe(true);
  return response.json() as Promise<Access>;
}

async function assumeRoleInUI(page: Page, roleLabel: string): Promise<void> {
  await page.goto('/coworker-skills?owner=mine');
  await expect(page.getByRole('heading', { name: /^Coworker Skills \(\d+\)$/ })).toBeVisible();
  await page.getByRole('button', { name: /account menu$/ }).click();
  await page.getByRole('menuitem', { name: 'Assume role...' }).click();
  const dialog = page.getByRole('dialog', { name: 'Assume a role' });
  await dialog.getByRole('radio', { name: roleLabel, exact: true }).check();
  await dialog.getByRole('button', { name: 'Assume role', exact: true }).click();
  await expect(dialog).toBeHidden();
}

async function withAssumedRole(
  page: Page,
  role: AssumedRole,
  label: string,
  check: (baseline: Access, assumed: Access) => Promise<void>,
): Promise<void> {
  test.setTimeout(150_000);
  page.setDefaultTimeout(15_000);
  const baseline = await accessFor(page);
  expect(baseline).toMatchObject({
    effectiveRole: 'super_admin',
    isSuperAdmin: true,
    canAssumeRole: true,
    assumption: null,
  });

  try {
    // Record the attempt before clicking: if the UI request succeeds but a later
    // assertion fails, the account still needs to be returned to Super Admin.
    assumptionAttempted = true;
    await assumeRoleInUI(page, label);
    await expect.poll(async () => (await accessFor(page)).assumption?.role).toBe(role);
    const assumed = await accessFor(page);
    expect(assumed.email).toBe(baseline.email);
    expect(assumed).toMatchObject({
      effectiveRole: role,
      isSuperAdmin: false,
      assumption: { role },
    });
    await check(baseline, assumed);
  } finally {
    await restoreSuperAdmin();
  }
}

// Role assumption is account-wide in Dev. Keep these tests sequential and restore
// the role before another test can use the same authenticated identity.
test.describe('coworker skill role assumption @persona', () => {
  test.describe.configure({ mode: 'serial' });

  test.afterEach(async () => {
    // Playwright gives teardown its own timeout even if the body timed out.
    await restoreSuperAdmin();
  });

  test('AUTH-011 assumed Owner retains own skill scope and create access @real @p0', async ({ page }) => {
    await withAssumedRole(page, 'owner', 'Owner', async (baseline, assumed) => {
      expect(assumed.ownership.skill).toEqual(baseline.ownership.skill);
      expect(assumed.policies['skill:create']?.allowed).toBe(true);
      const skillsResponse = await page.request.get('/api/studio/skills');
      expect(skillsResponse.ok()).toBe(true);
      const skills = await skillsResponse.json() as Array<{
        skill_id: string;
        skill_name: string;
        status: string;
      }>;
      const ownedIds = new Set(baseline.ownership.skill ?? []);
      const ownedDraft = skills.find(skill => skill.status === 'draft' && ownedIds.has(skill.skill_id));
      const unownedDraft = skills.find(skill => skill.status === 'draft' && !ownedIds.has(skill.skill_id));
      expect(ownedDraft, 'An owned Dev draft is required for the Owner edit check').toBeDefined();
      expect(unownedDraft, 'An unowned Dev draft is required for the scope check').toBeDefined();

      await page.goto('/coworker-skills?owner=mine');
      await expect(page.getByRole('heading', { name: /^Coworker Skills \(\d+\)$/ })).toBeVisible();
      await expect(page.getByRole('button', { name: /Ownership: My Coworker Skills/ })).toBeVisible();
      await page.goto('/coworker-skills/create');
      await expect(page.getByRole('heading', { name: 'Create coworker skill' })).toBeVisible();
      await page.goto(`/coworker-skills/${ownedDraft!.skill_id}?owner=mine`);
      const ownedDetails = page.getByRole('dialog', { name: ownedDraft!.skill_name });
      await expect(ownedDetails).toBeVisible();
      await ownedDetails.getByRole('button', { name: 'More' }).click();
      await expect(page.getByRole('menuitem', { name: 'Edit', exact: true })).toBeEnabled();
      await expect(page.getByRole('menuitem', { name: 'Add co-owners' })).toBeEnabled();
      await page.goto(`/coworker-skills/${unownedDraft!.skill_id}?owner=all`);
      const unownedDetails = page.getByRole('dialog', { name: unownedDraft!.skill_name });
      await expect(unownedDetails).toBeVisible();
      await unownedDetails.getByRole('button', { name: 'More' }).click();
      await expect(page.getByRole('menuitem', { name: 'Edit', exact: true })).toBeDisabled();
      await expect(page.getByRole('menuitem', { name: 'Add co-owners' })).toBeDisabled();
      await page.goto(`/coworker-skills/${ownedDraft!.skill_id}/edit`);
      await expect(page.getByRole('textbox', { name: 'Coworker skill name' })).toHaveValue(ownedDraft!.skill_name);
      await page.goto(`/coworker-skills/${unownedDraft!.skill_id}/edit`);
      await expect(page.getByRole('alert').filter({ hasText: 'Permission required' }))
        .toContainText('You do not have permission to edit this coworker skill.');
    });
  });

  test('AUTH-012 assumed Skill SME gets restricted coworker skill shell @real @p0', async ({ page }) => {
    await withAssumedRole(page, 'skill_sme', 'Skill SME', async (baseline, assumed) => {
      expect(assumed.ownership.skill ?? []).toHaveLength(0);
      expect(assumed.policies['skill:create']).toBeDefined();
      const skillId = baseline.ownership.skill?.[0];
      expect(skillId, 'A Super Admin owned Dev skill is required').toBeDefined();
      for (const path of [
        '/coworker-skills?owner=all',
        `/coworker-skills/${skillId}?owner=all`,
        '/coworker-skills/create',
        `/coworker-skills/${skillId}/edit`,
      ]) {
        await page.goto(path);
        await expect(page).toHaveURL(/\/$/);
        await expect(page.getByTestId('studio-app-shell')).toHaveCount(0);
      }
      await expect(page.getByRole('heading', { name: 'Create coworker skill' })).toHaveCount(0);
    });
  });

  test('AUTH-012 assumed Any authenticated user follows Dev create policy @real @p0', async ({ page }) => {
    await withAssumedRole(page, 'any_user', 'Any authenticated user', async (baseline, assumed) => {
      expect(assumed.ownership.skill ?? []).toHaveLength(0);
      expect(assumed.policies['skill:create']?.allowed).toBe(true);
      expect(assumed.policies['skill:read']).toMatchObject({ allowed: true, filterByOwner: false });
      const skillId = baseline.ownership.skill?.[0];
      expect(skillId, 'A Super Admin owned Dev skill is required').toBeDefined();
      const skillResponse = await page.request.get(`/api/studio/skills/${skillId}`);
      expect(skillResponse.ok()).toBe(true);
      const skill = await skillResponse.json() as { skill_name: string; status: string };

      await page.goto('/coworker-skills?owner=mine');
      await expect(page.getByRole('heading', { name: 'No coworker skills found' })).toBeVisible();
      await page.goto(`/coworker-skills/${skillId}?owner=all`);
      await expect(page.getByRole('dialog', { name: skill.skill_name })).toBeVisible();
      await page.goto('/coworker-skills/create');
      await expect(page.getByRole('heading', { name: 'Create coworker skill' })).toBeVisible();
      await page.goto(`/coworker-skills/${skillId}/edit`);
      await expect(page.getByRole('alert').filter({ hasText: 'Permission required' }))
        .toContainText('You do not have permission to edit this coworker skill.');
    });
  });

  test('DASH-003 and DASH-007 assumed Owner keeps personal counts and global tools @real @p0', async ({ page }) => {
    const beforeResponse = await page.request.get('/api/studio/dashboard/overview');
    expect(beforeResponse.ok()).toBe(true);
    const before = await beforeResponse.json() as Record<string, { total: number; statuses: Record<string, number> }>;

    await withAssumedRole(page, 'owner', 'Owner', async () => {
      const afterResponse = await page.request.get('/api/studio/dashboard/overview');
      expect(afterResponse.ok()).toBe(true);
      const after = await afterResponse.json() as typeof before;
      for (const section of ['coworkerSkills', 'dataSources', 'experiments', 'tools']) {
        expect(after[section].total, `${section} changed under the same identity`).toBe(before[section].total);
        expect(after[section].statuses).toEqual(before[section].statuses);
      }
      await page.goto('/');
      const myStatus = page.getByRole('region', { name: 'My status' });
      const skillChart = myStatus.getByRole('link', { name: 'View all coworker skills' });
      await expect(skillChart.getByRole('img', { name: `${before.coworkerSkills.total} total` })).toBeVisible();
      const toolsLink = myStatus.getByRole('link', { name: 'View all tools' });
      await expect(toolsLink).toHaveAttribute('href', '/tools');
      await expect(toolsLink.getByRole('img', { name: `${before.tools.total} total` })).toBeVisible();
    });
  });

  test('DASH-003 and DASH-007 assumed Any authenticated user keeps actor counts and global tools @real @p0', async ({ page }) => {
    const beforeResponse = await page.request.get('/api/studio/dashboard/overview');
    expect(beforeResponse.ok()).toBe(true);
    const before = await beforeResponse.json() as Record<string, { total: number; statuses: Record<string, number> }>;

    await withAssumedRole(page, 'any_user', 'Any authenticated user', async (_baseline, assumed) => {
      expect(assumed.ownership.skill ?? []).toHaveLength(0);
      const response = await page.request.get('/api/studio/dashboard/overview');
      expect(response.ok()).toBe(true);
      const overview = await response.json() as typeof before;
      for (const section of ['coworkerSkills', 'dataSources', 'experiments', 'tools']) {
        expect(overview[section].total, `${section} changed for the same actor`).toBe(before[section].total);
        expect(overview[section].statuses).toEqual(before[section].statuses);
      }
      await page.goto('/');
      const myStatus = page.getByRole('region', { name: 'My status' });
      for (const [section, label] of [
        ['coworkerSkills', 'coworker skills'],
        ['dataSources', 'data sources'],
        ['experiments', 'latest experiments'],
        ['tools', 'tools'],
      ] as const) {
        await expect(myStatus.getByRole('link', { name: `View all ${label}` })
          .getByRole('img', { name: `${before[section].total} total` })).toBeVisible();
      }
      await expect(myStatus.getByRole('link', { name: 'View all tools' })).toHaveAttribute('href', '/tools');
    });
  });

  test('DCW-001 assumed Owner sees active coworkers without admin controls @real @p0', async ({ page }) => {
    const adminResponse = await page.request.get('/api/studio/digital-coworkers');
    expect(adminResponse.ok()).toBe(true);
    const admin = await adminResponse.json() as {
      items: Array<{ id: string; display_name: string; status: string }>;
    };
    expect(admin.items.some(item => item.status !== 'active'), 'Need a non-active Dev coworker').toBe(true);

    await withAssumedRole(page, 'owner', 'Owner', async () => {
      const ownerResponse = await page.request.get('/api/studio/digital-coworkers');
      expect(ownerResponse.ok()).toBe(true);
      const owner = await ownerResponse.json() as typeof admin;
      expect(owner.items.map(item => item.id).sort()).toEqual(
        admin.items.filter(item => item.status === 'active').map(item => item.id).sort(),
      );

      await page.addLocatorHandler(page.getByRole('dialog').filter({
        has: page.getByRole('heading', { name: 'Create Your Skill' }),
      }), async overlay => {
        await overlay.getByRole('button', { name: 'Close' }).click();
      });
      await page.goto('/digital-coworkers');
      await expect(page.getByRole('heading', { name: /^Coworkers \(\d+\)$/ })).toBeVisible();
      await expect(page.getByRole('button', { name: 'Add digital coworker' })).toHaveCount(0);
      for (const item of owner.items) {
        await expect(page.getByRole('heading', { name: item.display_name, exact: true })).toBeVisible();
      }
      for (const item of admin.items.filter(item => item.status !== 'active')) {
        await expect(page.getByRole('heading', { name: item.display_name, exact: true })).toHaveCount(0);
      }
    });
  });

  test('TOL-002 assumed Owner sees the same global tools as Super Admin @real @p0', async ({ page }) => {
    const adminResponse = await page.request.get('/api/studio/tools');
    expect(adminResponse.ok()).toBe(true);
    const admin = await adminResponse.json() as Array<{ id: string }>;
    expect(admin.length).toBeGreaterThan(0);

    await withAssumedRole(page, 'owner', 'Owner', async () => {
      const ownerResponse = await page.request.get('/api/studio/tools');
      expect(ownerResponse.ok()).toBe(true);
      const owner = await ownerResponse.json() as typeof admin;
      expect(owner.map(tool => tool.id).sort()).toEqual(admin.map(tool => tool.id).sort());
      await page.goto('/tools');
      await expect(page.getByRole('heading', { name: 'MCP Servers', exact: true })).toBeVisible();
    });
  });

  test('SME-001, SME-002 and SME-003 assumed Skill SME gets restricted chat and builder routes @controlled @p0', async ({ page }) => {
    await withAssumedRole(page, 'skill_sme', 'Skill SME', async (_baseline, assumed) => {
      expect(assumed.policies['chat:use']?.allowed).toBe(true);
      await page.route('**/api/okta-one/auth/me', route => route.fulfill({
        status: 200, contentType: 'application/json',
        body: JSON.stringify({ agent_authorized: true }),
      }));
      await page.route('**/api/okta-one/langgraph/threads**', route => route.fulfill({
        status: 200, contentType: 'application/json',
        body: JSON.stringify({ threads: [], total: 0 }),
      }));
      await page.goto('/', { waitUntil: 'commit' });
      await expect(page.locator('#studio-reviewer-chat')).toBeVisible();
      await expect(page.getByRole('button', { name: 'New chat' })).toBeVisible();
      await expect(page.getByTestId('select-agents-drawer')).toHaveCount(0);
      await expect(page.getByRole('button', { name: 'Select coworker skills' })).toHaveCount(0);
      for (const path of ['/play', '/tools', '/digital-coworkers', '/coworker-skills?owner=all']) {
        await page.goto(path);
        await expect(page).toHaveURL(/\/$/);
        await expect(page.locator('#studio-reviewer-chat')).toBeVisible();
      }
    });
  });

  test('SME-006, SME-007 and SME-008 Reviewer API gates role and rejects malformed requests @real @p0', async ({ page }) => {
    const endpoint = '/api/studio/reviewer-chat/threads';
    const denied = await page.request.post(endpoint, {
      data: { prompt: '[e2e-test] - role-gate-probe' },
    });
    expect(denied.status()).toBe(403);

    await withAssumedRole(page, 'skill_sme', 'Skill SME', async () => {
      for (const data of [
        { prompt: ' ' },
        { prompt: 'x'.repeat(20_001) },
        { prompt: 'valid', pinned_skill_ids: ['00000000-0000-4000-8000-000000000000'] },
      ]) {
        const response = await page.request.post(endpoint, { data });
        expect(response.status(), `Reviewer accepted ${Object.keys(data).join(', ')}`).toBe(422);
      }
      const invalidThread = await page.request.post(
        '/api/studio/reviewer-chat/threads/not-a-uuid/runs/stream',
        { data: { message: 'validation probe' } },
      );
      expect(invalidThread.status()).toBe(422);
    });
  });
});
