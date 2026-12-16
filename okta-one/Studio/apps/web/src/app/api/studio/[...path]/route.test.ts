import { DELETE, GET, HEAD, POST } from "./route";
import { auth } from "@/lib/auth";

jest.mock("@/lib/auth", () => ({
  auth: jest.fn(),
}));

const mockFetch = jest.fn();
const mockAuth = auth as jest.Mock;

global.fetch = mockFetch;

function request(url: string, init?: RequestInit) {
  const headers = new Headers(init?.headers);
  return {
    body: init?.body ?? null,
    cookies: {
      get: (name: string) => {
        const value = headers
          .get("cookie")
          ?.split(";")
          .map((cookie) => cookie.trim())
          .find((cookie) => cookie.startsWith(`${name}=`))
          ?.slice(name.length + 1);
        return value ? { value } : undefined;
      },
    },
    headers,
    method: init?.method ?? "GET",
    nextUrl: new URL(url),
  } as never;
}

describe("/api/studio proxy", () => {
  it.each([200, 404, 401, 422])(
    "forwards bodyless HEAD requests and preserves status %i",
    async (status) => {
      mockFetch.mockResolvedValue(new Response(null, { status }));
      const query = "skill_name=Support&exclude_skill_id=skill-1";
      const response = await HEAD(
        request(`http://studio.test/api/studio/skills/name-exists?${query}`, {
          method: "HEAD",
        }),
        { params: Promise.resolve({ path: ["skills", "name-exists"] }) },
      );
      expect(mockFetch).toHaveBeenCalledWith(
        `https://fastapi.example.test/api/skills/name-exists?${query}`,
        expect.objectContaining({ method: "HEAD", cache: "no-store" }),
      );
      expect(mockFetch.mock.calls[0][1].body).toBeUndefined();
      expect(response.status).toBe(status);
      expect(await response.text()).toBe("");
    },
  );

  beforeEach(() => {
    process.env.FASTAPI_BASE_URL = "https://fastapi.example.test";
    mockFetch.mockReset();
    mockAuth.mockResolvedValue({ idToken: "session-id-token" });
  });

  it("forwards method, path, query, content type, and body", async () => {
    mockFetch.mockResolvedValue(
      new Response(JSON.stringify({ ok: true }), {
        status: 202,
        headers: { "content-type": "application/json" },
      }),
    );

    const response = await POST(
      request("http://studio.test/api/studio/tools?include=all", {
        method: "POST",
        headers: {
          "content-type": "application/json",
          accept: "application/json",
        },
        body: JSON.stringify({ name: "Tool" }),
      }),
      { params: Promise.resolve({ path: ["tools"] }) },
    );

    expect(mockFetch).toHaveBeenCalledWith(
      "https://fastapi.example.test/api/tools?include=all",
      expect.objectContaining({ method: "POST", cache: "no-store" }),
    );

    const init = mockFetch.mock.calls[0][1];
    expect((init.headers as Headers).get("content-type")).toBe(
      "application/json",
    );
    expect((init.headers as Headers).get("accept")).toBe("application/json");
    expect((init.headers as Headers).get("X-Okta-One-Client")).toBe(
      "studio-web",
    );
    expect(init.body).toBe(JSON.stringify({ name: "Tool" }));
    await expect(response.json()).resolves.toEqual({ ok: true });
    expect(response.status).toBe(202);
  });

  it.each([200, 404, 409, 500])(
    "forwards an ID-based DELETE without a body and preserves status %i",
    async (status) => {
      const result =
        status === 200
          ? {
              success: true,
              utterance_id: "utterance-1",
              utterance_text: "Reset my password",
            }
          : { detail: "Deletion failed" };
      mockFetch.mockResolvedValue(
        new Response(JSON.stringify(result), {
          status,
          headers: { "content-type": "application/json" },
        }),
      );
      const response = await DELETE(
        request(
          "http://studio.test/api/studio/skills/skill-1/utterances/utterance-1",
          {
            method: "DELETE",
          },
        ),
        {
          params: Promise.resolve({
            path: ["skills", "skill-1", "utterances", "utterance-1"],
          }),
        },
      );
      expect(mockFetch).toHaveBeenCalledWith(
        "https://fastapi.example.test/api/skills/skill-1/utterances/utterance-1",
        expect.objectContaining({ method: "DELETE", body: undefined }),
      );
      expect(response.status).toBe(status);
      await expect(response.json()).resolves.toEqual(result);
    },
  );

  it("forwards non-bodyless request bodies without buffering", async () => {
    mockFetch.mockResolvedValue(new Response(null, { status: 204 }));
    const stream = new ReadableStream<Uint8Array>();

    await POST(
      request("http://studio.test/api/studio/eval/datasets/upload", {
        method: "POST",
        body: stream as BodyInit,
      }),
      { params: Promise.resolve({ path: ["eval", "datasets", "upload"] }) },
    );

    expect(mockFetch.mock.calls[0][1].body).toBe(stream);
  });

  it("forwards only okta1_session from caller cookies", async () => {
    mockFetch.mockResolvedValue(new Response(null, { status: 204 }));

    await GET(
      request("http://studio.test/api/studio/rbac/access", {
        headers: {
          cookie: "theme=dark; okta1_session=session-123; other=value",
        },
      }),
      { params: Promise.resolve({ path: ["rbac", "access"] }) },
    );

    const headers = mockFetch.mock.calls[0][1].headers as Headers;
    expect(headers.get("cookie")).toBe("okta1_session=session-123");
    expect(headers.get("authorization")).toBe("Bearer session-id-token");
  });

  it("drops caller-provided auth and security headers before adding session auth", async () => {
    mockFetch.mockResolvedValue(new Response(null, { status: 204 }));

    await GET(
      request("http://studio.test/api/studio/skills", {
        headers: {
          authorization: "Bearer caller-token",
          "x-api-key": "caller-key",
          cookie: "okta1_session=session-123",
        },
      }),
      { params: Promise.resolve({ path: ["skills"] }) },
    );

    const headers = mockFetch.mock.calls[0][1].headers as Headers;
    expect(headers.get("authorization")).toBe("Bearer session-id-token");
    expect(headers.has("x-api-key")).toBe(false);
    expect(headers.get("cookie")).toBe("okta1_session=session-123");
  });

  it("does not forward caller auth when no session token is available", async () => {
    mockAuth.mockResolvedValue(null);
    mockFetch.mockResolvedValue(new Response(null, { status: 204 }));

    await GET(
      request("http://studio.test/api/studio/skills", {
        headers: {
          authorization: "Bearer caller-token",
          "x-api-key": "caller-key",
        },
      }),
      { params: Promise.resolve({ path: ["skills"] }) },
    );

    const headers = mockFetch.mock.calls[0][1].headers as Headers;
    expect(headers.has("authorization")).toBe(false);
    expect(headers.has("x-api-key")).toBe(false);
  });

  it("returns upstream status and response body", async () => {
    mockFetch.mockResolvedValue(
      new Response("created", {
        status: 201,
        statusText: "Created",
        headers: { "content-type": "text/plain" },
      }),
    );

    const response = await POST(
      request("http://studio.test/api/studio/skills", { method: "POST" }),
      { params: Promise.resolve({ path: ["skills"] }) },
    );

    expect(response.status).toBe(201);
    expect(response.statusText).toBe("Created");
    await expect(response.text()).resolves.toBe("created");
  });

  it("forwards the upstream X-Request-ID, including on an error response", async () => {
    mockFetch.mockResolvedValue(
      new Response(JSON.stringify({ detail: "Internal Server Error" }), {
        status: 500,
        headers: {
          "content-type": "application/json",
          "x-request-id": "req-abc123",
        },
      }),
    );

    const response = await GET(
      request("http://studio.test/api/studio/skills"),
      { params: Promise.resolve({ path: ["skills"] }) },
    );

    expect(response.status).toBe(500);
    expect(response.headers.get("X-Request-ID")).toBe("req-abc123");
  });

  it("forwards allowlisted SVG security headers and drops arbitrary headers", async () => {
    mockFetch.mockResolvedValue(
      new Response("<svg />", {
        status: 200,
        headers: {
          "cache-control": "private, max-age=300",
          "content-security-policy":
            "default-src 'none'; style-src 'unsafe-inline'; sandbox",
          "content-type": "image/svg+xml",
          "set-cookie": "unsafe=value",
          "x-content-type-options": "nosniff",
          "x-upstream-internal": "must-not-leak",
        },
      }),
    );

    const response = await GET(
      request("http://studio.test/api/studio/digital-coworkers/id/logo"),
      {
        params: Promise.resolve({
          path: ["digital-coworkers", "id", "logo"],
        }),
      },
    );

    expect(response.headers.get("Content-Type")).toBe("image/svg+xml");
    expect(response.headers.get("Cache-Control")).toBe("private, max-age=300");
    expect(response.headers.get("Content-Security-Policy")).toBe(
      "default-src 'none'; style-src 'unsafe-inline'; sandbox",
    );
    expect(response.headers.get("X-Content-Type-Options")).toBe("nosniff");
    expect(response.headers.has("Set-Cookie")).toBe(false);
    expect(response.headers.has("X-Upstream-Internal")).toBe(false);
  });

  it("forwards X-Request-ID on a streamed response too", async () => {
    mockFetch.mockResolvedValue(
      new Response("data: hi\n\n", {
        status: 200,
        headers: {
          "content-type": "text/event-stream",
          "x-request-id": "req-stream1",
        },
      }),
    );

    const response = await POST(
      request("http://studio.test/api/studio/skills/generate/stream", {
        method: "POST",
      }),
      { params: Promise.resolve({ path: ["skills", "generate", "stream"] }) },
    );

    expect(response.headers.get("X-Request-ID")).toBe("req-stream1");
    expect(response.headers.get("Cache-Control")).toBe("no-cache");
  });

  it("does not invent an X-Request-ID the upstream did not send", async () => {
    mockFetch.mockResolvedValue(new Response("ok", { status: 200 }));

    const response = await GET(
      request("http://studio.test/api/studio/skills"),
      { params: Promise.resolve({ path: ["skills"] }) },
    );

    expect(response.headers.has("X-Request-ID")).toBe(false);
  });

  it("rejects a traversal segment without calling fetch", async () => {
    // BTGAI-2751 / BTVULN-935: per-segment encodeURIComponent alone does not
    // stop "..", since fetch's URL parser normalizes ../ regardless of what
    // was percent-escaped.
    const response = await GET(
      request("http://studio.test/api/studio/..%2Fskills"),
      { params: Promise.resolve({ path: [".."] }) },
    );

    expect(mockFetch).not.toHaveBeenCalled();
    expect(response.status).toBe(404);
  });
});
