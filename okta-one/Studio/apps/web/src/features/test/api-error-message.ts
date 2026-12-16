export function getApiErrorMessage(payload: unknown, fallback: string): string {
  if (!payload || typeof payload !== "object") return fallback;

  const response = payload as {
    error?: unknown;
    detail?: unknown;
  };
  const candidate = response.error ?? response.detail;

  if (typeof candidate === "string") return candidate;
  if (
    candidate &&
    typeof candidate === "object" &&
    "message" in candidate &&
    typeof candidate.message === "string"
  ) {
    return candidate.message;
  }

  return fallback;
}
