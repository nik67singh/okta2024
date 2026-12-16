/**
 * Typed server-side wrapper for the /api/v1/langgraph/* endpoints (v2 for
 * `openRunStream`, which needs the v2 `form_values` resume contract).
 *
 * The shared HTTP machinery (cookie forwarding, error handling, no-store) lives
 * in `serverFetch.ts`; this module is just typed wrappers on top of it.
 */

import { serverFetch, serverFetchRaw, type FetchOptions } from './serverFetch';

export class LangGraphApiError extends Error {
  constructor(
    public status: number,
    public detail: string
  ) {
    super(`LangGraph API error ${status}: ${detail}`);
    this.name = 'LangGraphApiError';
  }
}

/**
 * `serverFetch` specialised to throw `LangGraphApiError`, so the existing
 * `instanceof LangGraphApiError` checks in the BFF routes keep working.
 */
function lgFetch<T>(path: string, opts: FetchOptions): Promise<T> {
  return serverFetch<T>(
    path,
    opts,
    (status, detail) => new LangGraphApiError(status, detail)
  );
}

// ── Types mirror backend schemas.py ─────────────────────────────────────

export interface ThreadMetadata {
  user_sub: string;
  channel: string;
}

export interface Thread {
  thread_id: string;
  created_at: string;
  updated_at: string;
  title: string;
  title_status: 'ready' | 'pending' | 'failed';
  metadata: ThreadMetadata;
}

export interface ThreadList {
  threads: Thread[];
}

export interface ThinkingStep {
  node: string;
  text: string;
}

export interface Source {
  uri: string;
  title: string;
}

export interface MessageFeedback {
  helpful: boolean;
  reasons?: string[] | null;
  comment?: string | null;
}

export interface Message {
  id: string;
  role: 'human' | 'ai';
  content: string;
  timestamp: string;
  thinking_steps?: ThinkingStep[] | null;
  source_list?: Source[] | null;
  hitl?: HitlApproval | null;
  feedback?: MessageFeedback | null;
  /**
   * Set when this AI message is a resolved HITL control prompt rather than an
   * assistant answer — see the agent's `_hitl_exchange`. Clients suppress
   * answer-only affordances (feedback, copy) on these.
   */
  hitl_kind?: string | null;
}

export interface MessageHistory {
  messages: Message[];
}

// ── REST wrappers ───────────────────────────────────────────────────────

export async function createThread(
  cookie: string,
  title?: string
): Promise<Thread> {
  return lgFetch<Thread>('/api/v1/langgraph/threads', {
    cookie,
    method: 'POST',
    body: { title },
  });
}

export async function listThreads(
  cookie: string,
  limit = 20,
  offset = 0
): Promise<ThreadList> {
  return lgFetch<ThreadList>(
    `/api/v1/langgraph/threads?limit=${limit}&offset=${offset}`,
    { cookie }
  );
}

export interface ThreadSearchResult {
  thread_id: string;
  title: string;
  snippet: string;
  updated_at: string;
}

export interface ThreadSearchResponse {
  results: ThreadSearchResult[];
  total: number;
}

/** GET /api/v1/langgraph/threads/search */
export async function searchThreadsApi(
  cookie: string,
  q: string,
  limit = 20,
  offset = 0
): Promise<ThreadSearchResponse> {
  const params = new URLSearchParams({
    q,
    limit: String(limit),
    offset: String(offset),
  });
  return lgFetch<ThreadSearchResponse>(
    `/api/v1/langgraph/threads/search?${params.toString()}`,
    { cookie }
  );
}

export async function getThread(
  cookie: string,
  threadId: string
): Promise<Thread> {
  return lgFetch<Thread>(
    `/api/v1/langgraph/threads/${encodeURIComponent(threadId)}`,
    { cookie }
  );
}

export async function getThreadHistory(
  cookie: string,
  threadId: string
): Promise<MessageHistory> {
  return lgFetch<MessageHistory>(
    `/api/v1/langgraph/threads/${encodeURIComponent(threadId)}/history`,
    { cookie }
  );
}

export async function deleteThread(
  cookie: string,
  threadId: string
): Promise<{ ok: boolean }> {
  return lgFetch<{ ok: boolean }>(
    `/api/v1/langgraph/threads/${encodeURIComponent(threadId)}`,
    { cookie, method: 'DELETE' }
  );
}

/**
 * Opens the streaming endpoint and returns the raw Response so the caller
 * can pipe response.body through without buffering. The caller is
 * responsible for closing the stream.
 *
 * Uses the v2 endpoint — identical to v1 except its request model accepts
 * `form_values`, which v1 silently ignores (Pydantic drops unknown fields),
 * so a v1 resume would never actually reach the agent as structured answers.
 *
 * Only use this inside a BFF route — never expose to the browser.
 */
export async function openRunStream(
  cookie: string,
  threadId: string,
  message: string,
  formValues?: Record<string, string>
): Promise<Response> {
  return serverFetchRaw(
    `/api/v2/langgraph/threads/${encodeURIComponent(threadId)}/runs/stream`,
    {
      cookie,
      method: 'POST',
      body: formValues ? { message, form_values: formValues } : { message },
    }
  );
}

export interface FeedbackPayload {
  message_id: string;
  helpful: boolean;
  question: string;
  answer: string;
  reasons?: string[];
  text?: string;
}

/** POST /api/v1/langgraph/threads/{id}/feedback */
export async function submitFeedback(
  cookie: string,
  threadId: string,
  payload: FeedbackPayload
): Promise<{ ok: boolean }> {
  return lgFetch<{ ok: boolean }>(
    `/api/v1/langgraph/threads/${encodeURIComponent(threadId)}/feedback`,
    { cookie, method: 'POST', body: payload }
  );
}
