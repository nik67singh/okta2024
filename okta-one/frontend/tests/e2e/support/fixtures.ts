import { test as base, type Page } from 'playwright/test';

export type { Page };

export const test = base.extend<object, { sharedPage: Page }>({
  sharedPage: [
    async ({ browser }, use) => {
      const baseUrl =
        process.env.PLAYWRIGHT_BASE_URL ?? 'http://127.0.0.1:3000';
      const parsed = new URL(baseUrl);
      const context = await browser.newContext({ baseURL: baseUrl });
      await context.addCookies([
        {
          name: 'okta1_session',
          value: 'mock-e2e-session',
          domain: parsed.hostname,
          path: '/',
          expires: -1,
          httpOnly: true,
          secure: false,
          sameSite: 'Lax',
        },
        {
          name: 'isFirstTimeLoggingIn',
          value: 'false',
          domain: parsed.hostname,
          path: '/',
          expires: -1,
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
          domain: parsed.hostname,
          path: '/',
          expires: -1,
          httpOnly: false,
          secure: false,
          sameSite: 'Lax',
        },
      ]);
      const page = await context.newPage();
      await use(page);
      await context.close();
    },
    { scope: 'worker' },
  ],
});

export { expect } from 'playwright/test';
