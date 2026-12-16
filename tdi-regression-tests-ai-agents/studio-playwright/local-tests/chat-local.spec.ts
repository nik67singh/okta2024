import { expect, test, type Page } from '@playwright/test';

type LocalAccess = {
  effectiveRole: string;
  isSuperAdmin: boolean;
  policies: Record<string, { allowed: boolean }>;
};

async function mockChatAccess(page: Page, role: 'owner' | 'skill_sme'): Promise<void> {
  await page.route('**/api/rbac/access', async route => {
    const response = await route.fetch();
    const access = await response.json() as LocalAccess;
    access.effectiveRole = role;
    access.isSuperAdmin = false;
    access.policies['chat:use'].allowed = true;
    if (role === 'skill_sme') {
      access.policies['skill:read'].allowed = false;
    }
    await route.fulfill({ response, body: JSON.stringify(access) });
  });
  await page.route('**/api/okta-one/auth/me', route => route.fulfill({
    status: 200, contentType: 'application/json',
    body: JSON.stringify({ agent_authorized: true }),
  }));
  await page.route('**/api/okta-one/langgraph/threads**', route => route.fulfill({
    status: 200, contentType: 'application/json',
    body: JSON.stringify({ threads: [], total: 0 }),
  }));
}

test('LOCAL-CHAT-001 real local policy shows the access gate for this account @real @p0', async ({ page, request }) => {
  const response = await request.get('/api/studio/rbac/access');
  expect(response.ok()).toBe(true);
  const access = await response.json() as { policies: Record<string, { allowed: boolean }> };
  expect(access.policies['chat:use'].allowed).toBe(false);
  await page.goto('/play');
  await expect(page.getByRole('heading', { name: 'Chat is available to owners.' })).toBeVisible();
  await expect(page.getByRole('form', { name: 'Send a chat message' })).toHaveCount(0);
});

test('LOCAL-CHAT-002 controlled Builder selects a skill and blocks blank sends @controlled @p0', async ({ page }) => {
  await mockChatAccess(page, 'owner');
  let threadWrites = 0;
  await page.route('**/api/okta-one/langgraph/threads', async route => {
    if (route.request().method() === 'POST') threadWrites += 1;
    await route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify({ threads: [], total: 0 }) });
  });
  await page.goto('/play');
  await expect(page.getByRole('heading', { name: 'Select a coworker skill' })).toBeVisible();
  await page.getByRole('button', { name: 'Select coworker skills' }).click();
  const drawer = page.locator('[data-se="select-agents-drawer"]');
  await expect(drawer.getByRole('checkbox')).not.toHaveCount(1);
  await drawer.getByRole('checkbox').nth(1).check();
  await drawer.getByRole('button', { name: 'Start the Chat' }).click();
  await expect(page.getByRole('form', { name: 'Send a chat message' })).toBeVisible();
  const composer = page.getByRole('textbox', { name: 'Message input' });
  const send = page.getByRole('button', { name: 'Send message' });
  await expect(send).toBeDisabled();
  await composer.fill('   ');
  await expect(send).toBeDisabled();
  await composer.press('Enter');
  expect(threadWrites).toBe(0);
  await page.getByRole('button', { name: 'New chat' }).click();
  await expect(page.getByRole('heading', { name: 'Select a coworker skill' })).toBeVisible();
});

test('LOCAL-CHAT-003 browser-only SME role spoof cannot bypass the local server gate @controlled @p0', async ({ page }) => {
  await mockChatAccess(page, 'skill_sme');
  await page.goto('/');
  await expect(page.getByRole('heading', { name: 'Welcome to Okta One Studio.' })).toBeVisible();
  await expect(page.locator('#studio-reviewer-chat')).toHaveCount(0);
  await expect(page.getByRole('button', { name: 'Select coworker skills' })).toHaveCount(0);
});
