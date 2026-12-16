import fs from 'node:fs/promises';
import path from 'node:path';
import { request, type APIRequestContext, type APIResponse, type FullConfig } from '@playwright/test';
import { SecretsManagerClient, GetSecretValueCommand } from '@aws-sdk/client-secrets-manager';
import { fromIni } from '@aws-sdk/credential-providers';

type Credentials = { email: string; password: string };

async function getCsrf(api: APIRequestContext): Promise<APIResponse> {
  for (let attempt = 1; attempt <= 3; attempt++) {
    try {
      return await api.get('/api/auth/csrf', { timeout: 30_000 });
    } catch (error) {
      if (attempt === 3) throw error;
      console.warn(`Studio CSRF request failed on attempt ${attempt}; retrying`);
      await new Promise(resolve => setTimeout(resolve, attempt * 500));
    }
  }
  throw new Error('Studio CSRF request retries exhausted');
}

async function credentials(): Promise<Credentials> {
  let email = process.env.TEST_USER_EMAIL;
  let password = process.env.TEST_USER_PASSWORD;
  if (!email || !password) {
    const profile = process.env.AWS_PROFILE;
    const client = new SecretsManagerClient({
      region: process.env.AWS_REGION || 'us-west-2',
      ...(profile ? { credentials: fromIni({ profile }) } : {}),
    });
    const secret = await client.send(new GetSecretValueCommand({
      SecretId: process.env.SECRET_NAME_LOCATOR || 'Okta_One_Studio_DEV_Credentials',
    }));
    if (!secret.SecretString) throw new Error('Studio credentials secret is empty');
    const values = JSON.parse(secret.SecretString) as Record<string, string>;
    email ||= values.TEST_USER_EMAIL;
    password ||= values.TEST_USER_PASSWORD;
  }
  if (!email || !password) throw new Error('Studio TEST_USER_EMAIL and TEST_USER_PASSWORD are required');
  return { email, password };
}

export default async function globalSetup(config: FullConfig): Promise<void> {
  const baseURL = String(config.projects[0].use.baseURL || 'https://studio.one.dev.atko.ai').replace(/\/$/, '');
  const hostname = new URL(baseURL).hostname.toLowerCase();
  const statePath = path.resolve(__dirname, '../../reports/studio-auth-state.json');
  const { email, password } = await credentials();
  const api = await request.newContext({ baseURL });
  try {
    const csrfResponse = await getCsrf(api);
    if (!csrfResponse.ok()) throw new Error(`Studio CSRF request failed: HTTP ${csrfResponse.status()}`);
    const { csrfToken } = await csrfResponse.json() as { csrfToken?: string };
    if (!csrfToken) throw new Error('Studio CSRF token is missing');

    const signin = await api.post('/api/auth/signin/okta', {
      form: { csrfToken, callbackUrl: baseURL, json: 'true' },
      maxRedirects: 0,
    });
    const authorizeURL = signin.headers().location || (await signin.json() as { url?: string }).url;
    if (!authorizeURL) throw new Error(`Studio sign-in gave no authorize URL: HTTP ${signin.status()}`);
    const oktaURL = new URL(authorizeURL);

    const authn = await api.post(`${oktaURL.origin}/api/v1/authn`, {
      data: { username: email, password, multiOptionalFactorEnroll: true, warnBeforePasswordExpired: true },
      headers: { Accept: 'application/json' },
    });
    if (!authn.ok()) throw new Error(`Okta authentication failed: HTTP ${authn.status()}`);
    const result = await authn.json() as { status?: string; sessionToken?: string };
    if (result.status !== 'SUCCESS' || !result.sessionToken) {
      throw new Error(`Okta sign-in did not complete: ${result.status || 'unknown status'}`);
    }

    oktaURL.searchParams.set('sessionToken', result.sessionToken);
    await api.get(oktaURL.toString());
    const state = await api.storageState();
    const sessionCookieName = hostname === 'localhost'
      ? /^authjs\.session-token(?:\.\d+)?$/
      : /^__Secure-authjs\.session-token(?:\.\d+)?$/;
    const sessionCookies = state.cookies.filter(cookie => {
      const domain = cookie.domain.replace(/^\./, '').toLowerCase();
      return (hostname === domain || hostname.endsWith(`.${domain}`)) &&
        sessionCookieName.test(cookie.name);
    });
    if (!sessionCookies.length) throw new Error('Studio login returned no Auth.js session cookies');

    const appResponse = await api.get(baseURL, { maxRedirects: 0 });
    if (!appResponse.ok()) throw new Error(`Studio session check failed: HTTP ${appResponse.status()}`);
    await fs.mkdir(path.dirname(statePath), { recursive: true });
    await api.storageState({ path: statePath });
    console.log(`Studio authenticated with ${sessionCookies.length} session cookie chunk(s)`);
  } finally {
    await api.dispose();
  }
}
