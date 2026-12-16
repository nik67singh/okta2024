/**
 * A 422 from the Studio API (e.g. the utterance-per-agent cap) carries a
 * user-ready sentence in `detail`. Returns that sentence so callers can show it
 * without StudioApiError's "Studio API error 422: " message prefix, or
 * undefined for anything else.
 *
 * Duck-typed rather than `instanceof StudioApiError` so it still works where
 * tests mock "@/lib/apiClient" without re-exporting the error class.
 */
export function getUnprefixedUnprocessableDetail(
  error: unknown,
): string | undefined {
  if (!error || typeof error !== "object") return undefined;
  const { status, detail } = error as { status?: unknown; detail?: unknown };
  if (status !== 422) return undefined;
  return typeof detail === "string" && detail.trim() ? detail : undefined;
}
