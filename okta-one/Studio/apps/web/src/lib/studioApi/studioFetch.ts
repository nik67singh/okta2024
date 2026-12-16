export type BodyType<BodyData> = BodyData;
export type ErrorType<ErrorData = unknown> = StudioApiError & {
  body?: ErrorData;
};

export type StudioRequestOptions = Omit<RequestInit, "body"> & {
  params?: Record<string, unknown>;
  body?: unknown;
};

export class StudioApiError extends Error {
  constructor(
    public readonly status: number,
    public readonly detail: string,
    public readonly response: Response,
    public readonly body?: unknown,
  ) {
    super(`Studio API error ${status}: ${detail}`);
    this.name = "StudioApiError";
  }
}

const FORBIDDEN_REQUEST_HEADERS = new Set([
  "authorization",
  "cookie",
  "proxy-authorization",
  "x-api-key",
  "x-api-token",
  "x-okta-token",
]);

function appendParam(params: URLSearchParams, key: string, value: unknown) {
  if (value === undefined || value === null) return;
  if (Array.isArray(value)) {
    value.forEach((item) => appendParam(params, key, item));
    return;
  }
  if (value instanceof Date) {
    params.append(key, value.toISOString());
    return;
  }
  if (typeof value === "object") {
    params.append(key, JSON.stringify(value));
    return;
  }
  params.append(key, String(value));
}

export function buildStudioProxyUrl(
  rawUrl: string,
  params?: Record<string, unknown>,
): string {
  const parsed = new URL(rawUrl, "http://studio.local");
  const pathname = parsed.pathname.startsWith("/api/studio/")
    ? parsed.pathname
    : parsed.pathname.startsWith("/api/")
      ? `/api/studio/${parsed.pathname.slice("/api/".length)}`
      : `/api/studio${parsed.pathname.startsWith("/") ? "" : "/"}${parsed.pathname}`;
  const searchParams = new URLSearchParams(parsed.search);

  Object.entries(params ?? {}).forEach(([key, value]) => {
    appendParam(searchParams, key, value);
  });

  const query = searchParams.toString();
  return query ? `${pathname}?${query}` : pathname;
}

function isBodyInit(body: unknown): body is BodyInit {
  return (
    typeof body === "string" ||
    body instanceof FormData ||
    body instanceof Blob ||
    body instanceof ArrayBuffer ||
    ArrayBuffer.isView(body) ||
    body instanceof URLSearchParams
  );
}

function shouldSerializeJson(body: unknown): boolean {
  return body !== undefined && body !== null && !isBodyInit(body);
}

function safeHeaders(input?: HeadersInit, body?: unknown): Headers {
  const headers = new Headers(input);
  FORBIDDEN_REQUEST_HEADERS.forEach((header) => headers.delete(header));
  if (shouldSerializeJson(body) && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }
  return headers;
}

function requestBody(body: unknown): BodyInit | null | undefined {
  if (body === undefined || body === null) return body as null | undefined;
  if (typeof body === "string") return body;
  if (body instanceof FormData) return body;
  if (body instanceof Blob) return body;
  if (body instanceof ArrayBuffer) return body;
  if (ArrayBuffer.isView(body)) return body;
  if (body instanceof URLSearchParams) return body;
  return JSON.stringify(body);
}

async function parseBody(res: Response): Promise<unknown> {
  if (res.status === 204) return undefined;
  const contentType = res.headers.get("content-type") ?? "";
  if (contentType.includes("application/json")) return res.json();
  const text = await res.text();
  return text.length > 0 ? text : undefined;
}

// FastAPI 422 responses shape `detail` as an array of {type, loc, msg, input};
// some routes nest it as `{ detail: { message } }`. Flatten both to a string.
export function detailFromBody(body: unknown, fallback: string): string {
  if (typeof body === "string" && body) return body;
  if (body && typeof body === "object") {
    const record = body as Record<string, unknown>;
    const detail = record.detail ?? record.message ?? record.error;
    if (typeof detail === "string" && detail) return detail;
    if (Array.isArray(detail)) {
      const msgs = detail
        .map((d) =>
          typeof d === "string"
            ? d
            : d && typeof d === "object" && "msg" in d
              ? String((d as { msg: unknown }).msg)
              : null,
        )
        .filter(Boolean) as string[];
      if (msgs.length) return msgs.join("; ");
    }
    if (detail && typeof detail === "object" && "message" in detail) {
      const nested = (detail as { message: unknown }).message;
      if (typeof nested === "string" && nested) return nested;
    }
  }
  return fallback;
}

export async function studioFetch<TData>(
  url: string,
  options?: StudioRequestOptions,
): Promise<TData> {
  const { params, body, ...requestInit } = options ?? {};
  const headers = safeHeaders(requestInit.headers, body);
  const res = await fetch(buildStudioProxyUrl(url, params), {
    ...requestInit,
    method: requestInit.method ?? "GET",
    headers,
    body: requestBody(body),
  });

  const parsed =
    requestInit.method?.toUpperCase() === "HEAD"
      ? undefined
      : await parseBody(res);
  if (!res.ok) {
    throw new StudioApiError(
      res.status,
      detailFromBody(parsed, res.statusText),
      res,
      parsed,
    );
  }

  return {
    data: parsed,
    status: res.status,
    headers: res.headers,
  } as TData;
}

/**
 * Uses the same generated-client proxy and header rules while leaving a
 * successful streaming body untouched for an SSE consumer.
 */
export async function studioFetchRaw(
  url: string,
  options?: StudioRequestOptions,
): Promise<Response> {
  const { params, body, ...requestInit } = options ?? {};
  const headers = safeHeaders(requestInit.headers, body);
  const response = await fetch(buildStudioProxyUrl(url, params), {
    ...requestInit,
    method: requestInit.method ?? "GET",
    headers,
    body: requestBody(body),
  });

  if (!response.ok) {
    const parsed = await parseBody(response);
    throw new StudioApiError(
      response.status,
      detailFromBody(parsed, response.statusText),
      response,
      parsed,
    );
  }
  return response;
}
