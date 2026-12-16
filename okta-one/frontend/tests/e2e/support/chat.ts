import { expect, type Page } from './fixtures';

async function ensureSessionCookie(page: Page) {
  const baseUrl = process.env.PLAYWRIGHT_BASE_URL || 'http://127.0.0.1:3000';

  // Set cookie before first navigation
  // httpOnly: true matches production; middleware can still read it server-side
  // secure: false for localhost (http), true in production (https)
  await page.context().addCookies([
    {
      name: 'okta1_session',
      value: 'mock-e2e-session',
      url: baseUrl,
      httpOnly: true,
      secure: false,
      sameSite: 'Lax',
    },
    {
      name: 'isFirstTimeLoggingIn',
      value: 'false',
      url: baseUrl,
      httpOnly: false,
      secure: false,
      sameSite: 'Lax',
    },
    // Suppresses the Dex-on-Slack onboarding modal, which otherwise opens
    // automatically for a "returning" user (see src/lib/cookies.ts) and
    // intercepts every test that expects the composer to be interactable.
    {
      name: 'hasSeenDexOnSlackModal',
      value: 'true',
      url: baseUrl,
      httpOnly: false,
      secure: false,
      sameSite: 'Lax',
    },
  ]);
}

export async function openApp(page: Page, path = '/') {
  await ensureSessionCookie(page);

  await page.goto(path);
  await expect(page.getByPlaceholder(/Ask anything/i)).toBeVisible();
}

export async function sendMessage(page: Page, text: string) {
  const composer = page.getByPlaceholder(/Ask anything/i);
  await expect(composer).toBeVisible();
  await composer.fill(text);
  const beforeUrl = page.url();
  await composer.press('Enter');

  // On the Landing page, submit creates a thread then navigates to /thread/:id.
  if (/\/($|\?)/.test(new URL(beforeUrl).pathname)) {
    await page.waitForURL(/\/thread\//, { timeout: 15_000 }).catch(() => {});
  }
}

export async function expectThinking(page: Page) {
  await expect(
    page
      .getByText(
        /Thinking|Reading your message|Reviewing your request|Checking what details are missing|Checking available mock scenarios|Preparing action details|Preparing the form|Submitting the request|Drafting a response|Waiting for your approval/
      )
      .first()
  ).toBeVisible();
}

export async function chooseOption(page: Page, label: string, option: string) {
  const field = page.getByLabel(label);
  await field.click();
  const optionLocator = page.getByRole('option', { name: option }).first();
  if (await optionLocator.isVisible().catch(() => false)) {
    await optionLocator.click();
    return;
  }
  await page.keyboard.press('ArrowDown');
  await page.keyboard.press('Enter');
}

export async function visibleRecentLabels(page: Page): Promise<string[]> {
  return page.evaluate(() => {
    const items = Array.from(document.querySelectorAll('li'));
    const recentIndex = items.findIndex(
      (li) => (li.textContent || '').trim().toLowerCase() === 'recents'
    );
    if (recentIndex === -1) return [];
    return items
      .slice(recentIndex + 1)
      .map((li) => (li.textContent || '').trim())
      .filter(Boolean)
      .slice(0, 5);
  });
}
