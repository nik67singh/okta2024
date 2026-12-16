/**
 * Typed server-side wrapper for FastAPI auth/connector/thread endpoints.
 *
 * The shared HTTP machinery (cookie forwarding, error handling, no-store) lives
 * in `serverFetch.ts`; this module is just typed wrappers on top of it.
 */

import { ApiError, serverFetch, serverFetchRaw } from './serverFetch';

// Re-exported so existing `import { ApiError } from '@/lib/apiClient'` and
// `instanceof ApiError` checks in BFF routes keep working.
export { ApiError };

const apiFetch = serverFetch;

// ── Typed wrappers for each FastAPI auth endpoint ────────────────────────

export interface LoginUrlResponse {
  redirect_url: string;
  browser_binding?: string | null;
}

export interface CallbackApiResponse {
  redirect_url: string;
  external_redirect_url?: string | null;
  browser_binding?: string | null;
  user: Record<string, unknown>;
}

export interface ResolveTokenResponse {
  ref_id: string;
  refreshed: boolean;
  tokens: Record<string, string>;
}

/**
 * Client that started a login. This server always calls the BFF as
 * `okta-one-web`, so a login another client (e.g. Studio) started must pass its
 * own tags for the BFF to log it correctly. Advisory log labels only.
 */
export interface LoginClientTags {
  client?: string;
  trafficType?: string;
}

/** GET /api/v1/auth/login — returns the Okta authorization URL */
export async function getLoginUrl(
  slackLink?: string,
  tags: LoginClientTags = {}
): Promise<LoginUrlResponse> {
  const params = new URLSearchParams();
  // slackLink carries the one-time Slack account-link token so the callback can
  // bind the Slack user to this Okta identity.
  if (slackLink) params.set('slack_link', slackLink);
  if (tags.client) params.set('client', tags.client);
  if (tags.trafficType) params.set('traffic_type', tags.trafficType);
  const query = params.size > 0 ? `?${params.toString()}` : '';
  return apiFetch<LoginUrlResponse>(`/api/v1/auth/login${query}`);
}

/**
 * GET /api/v1/auth/callback?code=&state= — called server-side by Next.js
 * after Okta redirects the browser to Next.js /api/auth/callback.
 * Returns the raw Response so the caller can forward Set-Cookie.
 * `binding` is the browser's login-binding cookie, sent as `X-Login-Binding`.
 */
export async function callCallbackRaw(
  code: string,
  state: string,
  binding?: string
): Promise<Response> {
  return serverFetchRaw(
    `/api/v1/auth/callback?code=${encodeURIComponent(code)}&state=${encodeURIComponent(state)}`,
    binding ? { headers: { 'X-Login-Binding': binding } } : {}
  );
}

/** GET /api/v1/auth/me — requires session cookie */
export async function getMe(cookie: string): Promise<MeResponse> {
  return apiFetch<MeResponse>('/api/v1/auth/me', { cookie });
}

/** POST /api/v1/auth/logout — requires session cookie */
export async function postLogout(cookie: string): Promise<{ ok: boolean }> {
  return apiFetch<{ ok: boolean }>('/api/v1/auth/logout', {
    method: 'POST',
    cookie,
  });
}

/** POST /api/v1/auth/resolve-token — requires session cookie */
export async function postResolveToken(
  cookie: string,
  refId: string
): Promise<ResolveTokenResponse> {
  return apiFetch<ResolveTokenResponse>('/api/v1/auth/resolve-token', {
    method: 'POST',
    cookie,
    body: { ref_id: refId },
  });
}

export interface ConnectorLinkResponse {
  already_connected: boolean;
  interaction_uri: string | null;
  data_handle: string | null;
}

export interface ConnectorLinkCompleteResponse {
  ok: boolean;
  status: {
    connected: boolean;
    error?: string | null;
    user_info?: Record<string, unknown> | null;
  };
}

/** POST /api/v1/connectors/{id}/link — start connector account linking */
export async function postConnectorLink(
  cookie: string,
  connectorId: string
): Promise<ConnectorLinkResponse> {
  return apiFetch<ConnectorLinkResponse>(
    `/api/v1/connectors/${connectorId}/link`,
    {
      method: 'POST',
      cookie,
    }
  );
}

/** POST /api/v1/connectors/{id}/link/complete — complete linking after user consent */
export async function postConnectorLinkComplete(
  cookie: string,
  connectorId: string
): Promise<ConnectorLinkCompleteResponse> {
  return apiFetch<ConnectorLinkCompleteResponse>(
    `/api/v1/connectors/${connectorId}/link/complete`,
    { method: 'POST', cookie }
  );
}

export async function postNewThread(
  cookie: string,
  prompt: string
): Promise<{ thread_id: string }> {
  return apiFetch<{ thread_id: string }>('/api/v1/langgraph/threads', {
    method: 'POST',
    cookie,
    body: { prompt },
  });
}

export async function getThreadMetadata(
  cookie: string,
  id: string
): Promise<{ title: string }> {
  return apiFetch<{ title: string }>(`/api/v1/langgraph/threads/${id}`, {
    method: 'GET',
    cookie,
  });
}

export async function getThreadMessageHistory(
  cookie: string,
  id: string
): Promise<{ messages: Message[] }> {
  return apiFetch<{ messages: Message[] }>(
    `/api/v1/langgraph/threads/${id}/history`,
    {
      method: 'GET',
      cookie,
    }
  );
}

export async function deleteThread(
  cookie: string,
  id: string
): Promise<{ ok: boolean }> {
  return apiFetch<{ ok: boolean }>(`/api/v1/langgraph/threads/${id}`, {
    method: 'DELETE',
    cookie,
  });
}

/** GET /api/v1/connectors/servicenow/tickets — returns the user's SNOW tickets */
export async function getServiceNowTickets(
  cookie: string
): Promise<ServiceNowTicketsResponse> {
  return apiFetch<ServiceNowTicketsResponse>(
    '/api/v1/connectors/servicenow/tickets',
    { cookie }
  );
}

export async function getAIResponse(
  cookie: string,
  id: string,
  message: string
): Promise<Response> {
  return serverFetchRaw(`/api/v1/langgraph/threads/${id}/runs/stream`, {
    method: 'POST',
    cookie,
    body: { message },
    headers: { Accept: 'text/event-stream' },
  });
}

export interface HitlInterrupt {
  type: string;
  prompt: string;
  decisions: string[];
  tool_name?: string | null;
  title?: string | null;
  summary?: string | null;
  /** Structured form contract — v2-only; absent for interrupt types the
   * agent doesn't attach a form to. */
  form?: HitlForm | null;
}

/**
 * GET /api/v2/langgraph/threads/{id}/interrupt — fetch the pending HITL prompt.
 *
 * v2 adds the structured `form` field on top of the v1 shape (see
 * `api/src/app/api/v2/schemas.py`); everything else is identical to v1.
 *
 * Returns null when the thread isn't paused (the backend returns 200 with a
 * null body). A 404 also maps to null, because older backends return 404 in
 * that case. Any other error propagates so callers can decide how to handle it.
 */
export async function getThreadInterrupt(
  cookie: string,
  id: string
): Promise<HitlInterrupt | null> {
  try {
    return await apiFetch<HitlInterrupt>(
      `/api/v2/langgraph/threads/${id}/interrupt`,
      { method: 'GET', cookie }
    );
  } catch (e) {
    if (e instanceof ApiError && e.status === 404) return null;
    throw e;
  }
}
