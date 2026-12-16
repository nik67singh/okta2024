import { apiFetch } from './apiFetch';
import type {
  ThreadSearchResponse,
  ThreadSearchResult,
} from './langgraphClient';

export type { ThreadSearchResponse, ThreadSearchResult };

export function searchThreads(
  q: string,
  limit = 20,
  offset = 0
): Promise<ThreadSearchResponse> {
  const params = new URLSearchParams({
    q,
    limit: String(limit),
    offset: String(offset),
  });
  return apiFetch<ThreadSearchResponse>(
    `/api/langgraph/threads/search?${params.toString()}`
  );
}
