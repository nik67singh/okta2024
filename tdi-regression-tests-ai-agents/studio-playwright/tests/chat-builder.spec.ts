import { expect, test, type Page } from '@playwright/test';

// Studio SSO does not establish the separate Okta One/Dex session. These
// controlled responses exercise the deployed chat UI without creating threads.
async function connectedEmptyChat(page: Page): Promise<() => number> {
  let unexpectedRequests = 0;
  await page.route('**/api/okta-one/auth/me', route => route.fulfill({
    status: 200, contentType: 'application/json',
    body: JSON.stringify({ agent_authorized: true }),
  }));
  await page.route('**/api/okta-one/langgraph/threads**', async route => {
    if (route.request().method() !== 'GET' ||
        new URL(route.request().url()).pathname !== '/api/okta-one/langgraph/threads') {
      unexpectedRequests++;
      await route.abort('blockedbyclient');
      return;
    }
    await route.fulfill({
      status: 200, contentType: 'application/json',
      body: JSON.stringify({ threads: [], total: 0 }),
    });
  });
  return () => unexpectedRequests;
}

test('PLY-001 and PLY-002 chat entry starts without a selected skill or thread @controlled @p0', async ({ page }) => {
  const unexpectedRequests = await connectedEmptyChat(page);
  await page.goto('/play');
  await expect(page).toHaveURL(/\/play$/);
  await expect(page.getByRole('heading', { name: 'Chat with coworker skills' })).toBeVisible();
  await expect(page.getByRole('button', { name: 'Chat and evals' })).toBeVisible();
  await expect(page.getByRole('heading', { name: 'Select a coworker skill' })).toBeVisible();
  await expect(page.getByRole('button', { name: 'Select coworker skills' })).toBeVisible();
  await expect(page.getByRole('form', { name: 'Send a chat message' })).toHaveCount(0);
  await expect(page.getByRole('button', { name: 'New chat' })).toBeVisible();
  expect(unexpectedRequests()).toBe(0);
});

test('PLY-007 invalid skill URL seed is removed before chat can send @controlled @p1', async ({ page }) => {
  const unexpectedRequests = await connectedEmptyChat(page);
  await page.goto('/play?skillId=00000000-0000-4000-8000-000000000000');
  await expect(page.getByRole('heading', { name: 'Chat with coworker skills' })).toBeVisible();
  await expect(page.getByRole('heading', { name: 'Select a coworker skill' })).toBeVisible();
  await expect(page.getByRole('form', { name: 'Send a chat message' })).toHaveCount(0);
  expect(unexpectedRequests()).toBe(0);
});

test('PLY-003 skill selector search is case insensitive and clears @controlled @p1', async ({ page }) => {
  const unexpectedRequests = await connectedEmptyChat(page);
  await page.goto('/play');
  await page.getByRole('button', { name: 'Select coworker skills' }).click();
  const drawer = page.locator('[data-se="select-agents-drawer"]');
  await expect(drawer.getByRole('checkbox')).not.toHaveCount(1);
  const firstName = (await drawer.getByRole('row').nth(1).getByRole('cell').nth(1).innerText()).trim();
  expect(firstName.length).toBeGreaterThan(0);
  const search = drawer.locator('input[type="search"]');
  await search.fill(firstName.toUpperCase());
  await expect.poll(async () => {
    const names = await drawer.getByRole('row').locator('td:nth-child(2)').allTextContents();
    return names.length > 0 && names.every(name => name.toLowerCase().includes(firstName.toLowerCase()));
  }).toBe(true);
  await search.fill('');
  await expect(drawer.getByRole('row').nth(1).getByRole('cell').nth(1)).toContainText(firstName);
  expect(unexpectedRequests()).toBe(0);
});

test('PLY-009 chat history search matches all title terms and clears @controlled @p1', async ({ page }) => {
  let unexpectedRequests = 0;
  await page.route('**/api/okta-one/auth/me', route => route.fulfill({
    status: 200, contentType: 'application/json',
    body: JSON.stringify({ agent_authorized: true }),
  }));
  await page.route('**/api/okta-one/langgraph/threads**', async route => {
    if (route.request().method() !== 'GET' ||
        new URL(route.request().url()).pathname !== '/api/okta-one/langgraph/threads') {
      unexpectedRequests++;
      await route.abort('blockedbyclient');
      return;
    }
    await route.fulfill({
      status: 200, contentType: 'application/json',
      body: JSON.stringify({ threads: [
      { thread_id: '11111111-1111-4111-8111-111111111111', title: 'Quarterly access review',
        title_status: 'ready', updated_at: '2026-11-08T10:00:00Z', metadata: { pinned_skill_ids: [] } },
      { thread_id: '22222222-2222-4222-8222-222222222222', title: 'Release notes',
        title_status: 'ready', updated_at: '2026-11-07T10:00:00Z', metadata: { pinned_skill_ids: [] } },
      ], total: 2 }),
    });
  });
  await page.goto('/play');
  const history = page.getByRole('complementary', { name: 'Chat history' });
  await expect(history.getByRole('button', { name: /Quarterly access review/ })).toBeVisible();
  await expect(history.getByRole('button', { name: /Release notes/ })).toBeVisible();
  expect(unexpectedRequests).toBe(0);
  const search = page.getByRole('searchbox', { name: 'Search chat history' });
  await search.fill('REVIEW quarterly');
  await expect(history.getByRole('button', { name: /Quarterly access review/ })).toBeVisible();
  await expect(history.getByRole('button', { name: /Release notes/ })).toHaveCount(0);
  await search.fill('');
  await expect(history.getByRole('button', { name: /Release notes/ })).toBeVisible();
  expect(unexpectedRequests).toBe(0);
});

test('PLY-005, PLY-008 and PLY-014 selector cancel, blank send and New chat reset @controlled @p0', async ({ page }) => {
  const unexpectedRequests = await connectedEmptyChat(page);
  await page.goto('/play');
  await page.getByRole('button', { name: 'Select coworker skills' }).click();
  const drawer = page.locator('[data-se="select-agents-drawer"]');
  await expect(drawer.getByRole('checkbox')).not.toHaveCount(1);
  await drawer.getByRole('checkbox').nth(1).check();
  await drawer.getByRole('button', { name: 'Cancel' }).click();
  await expect(drawer).toBeHidden();
  await expect(page.getByRole('form', { name: 'Send a chat message' })).toHaveCount(0);

  await page.getByRole('button', { name: 'Select coworker skills' }).click();
  await expect(drawer.getByRole('checkbox').nth(1)).not.toBeChecked();
  await drawer.getByRole('checkbox').nth(1).check();
  await drawer.getByRole('button', { name: 'Start the Chat' }).click();
  await expect(drawer).toBeHidden();
  await expect(page.getByRole('form', { name: 'Send a chat message' })).toBeVisible();
  const composer = page.getByRole('textbox', { name: 'Message input' });
  const send = page.getByRole('button', { name: 'Send message' });
  await expect(send).toBeDisabled();
  await composer.fill('   ');
  await expect(send).toBeDisabled();
  await composer.press('Enter');
  expect(unexpectedRequests(), 'Blank Enter unexpectedly requested a thread or run').toBe(0);
  await expect(page).toHaveURL(/\/play$/);
  await page.getByRole('button', { name: 'New chat' }).click();
  await expect(page).toHaveURL(/\/play$/);
  await expect(page.getByRole('heading', { name: 'Select a coworker skill' })).toBeVisible();
  await expect(page.getByRole('form', { name: 'Send a chat message' })).toHaveCount(0);
  expect(unexpectedRequests()).toBe(0);
});
