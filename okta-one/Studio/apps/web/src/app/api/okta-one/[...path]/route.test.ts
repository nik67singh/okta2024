import { DELETE, GET, PATCH, POST, PUT } from "./route";
import { auth } from "@/lib/auth";

jest.mock("@/lib/auth", () => ({
  auth: jest.fn(),
}));

const mockFetch = jest.fn();
const mockAuth = auth as jest.Mock;

global.fetch = mockFetch;

const SESSION_COOKIE = "okta1_session=signed.cookie";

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

function params(...path: string[]) {
  return { params: Promise.resolve({ path }) };
}

function ok(body: unknown = { ok: true }, status = 200) {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "content-type": "application/json" },
  });
}

beforeEach(() => {
  process.env.OKTA_ONE_API_BASE_URL = "https://api.one.test";
  mockFetch.mockReset();
  mockAuth.mockResolvedValue({ idToken: "studio-id-token" });
});

describe("/api/okta-one proxy", () => {
  it("maps the path under /api/v1 and forwards the okta-one cookie", async () => {
    mockFetch.mockResolvedValue(ok());

    const response = await GET(
      request("http://studio.test/api/okta-one/auth/me?verbose=1", {
        headers: { cookie: SESSION_COOKIE, accept: "application/json" },
      }),
      params("auth", "me"),
    );

    expect(response.status).toBe(200);
    const [url, init] = mockFetch.mock.calls[0];
    expect(url).toBe("https://api.one.test/api/v1/auth/me?verbose=1");
    expect((init.headers as Headers).get("Cookie")).toBe(SESSION_COOKIE);
    expect((init.headers as Headers).get("Accept")).toBe("application/json");
  });

  it("tags forwarded requests as studio-web / organic_testers", async () => {
    mockFetch.mockResolvedValue(ok());

    await GET(
      request("http://studio.test/api/okta-one/auth/me", {
        headers: { cookie: SESSION_COOKIE },
      }),
      params("auth", "me"),
    );

    const forwarded = mockFetch.mock.calls[0][1].headers as Headers;
    expect(forwarded.get("X-Okta-One-Client")).toBe("studio-web");
    expect(forwarded.get("X-Okta-One-Traffic")).toBe("organic_testers");
  });

  it("ignores browser-supplied client/traffic headers", async () => {
    mockFetch.mockResolvedValue(ok());

    await GET(
      request("http://studio.test/api/okta-one/auth/me", {
        headers: {
          cookie: SESSION_COOKIE,
          "x-okta-one-client": "okta-one-web",
          "x-okta-one-traffic": "organic",
        },
      }),
      params("auth", "me"),
    );

    const forwarded = mockFetch.mock.calls[0][1].headers as Headers;
    expect(forwarded.get("X-Okta-One-Client")).toBe("studio-web");
    expect(forwarded.get("X-Okta-One-Traffic")).toBe("organic_testers");
  });

  it("never forwards an Authorization header", async () => {
    // okta-one tries its Bearer adapter first and pins `cid` to its own client, so
    // forwarding Studio's token would make it 401 and ignore the cookie entirely.
    mockFetch.mockResolvedValue(ok());

    await GET(
      request("http://studio.test/api/okta-one/auth/me", {
        headers: {
          cookie: SESSION_COOKIE,
          authorization: "Bearer studio-token",
        },
      }),
      params("auth", "me"),
    );

    expect(
      (mockFetch.mock.calls[0][1].headers as Headers).has("Authorization"),
    ).toBe(false);
  });

  it("passes the upstream status straight through", async () => {
    mockFetch.mockResolvedValue(ok({ detail: "nope" }, 403));

    const response = await POST(
      request("http://studio.test/api/okta-one/langgraph/threads", {
        method: "POST",
        headers: { cookie: SESSION_COOKIE, "content-type": "application/json" },
        body: JSON.stringify({ metadata: {} }),
      }),
      params("langgraph", "threads"),
    );

    expect(response.status).toBe(403);
    expect(
      (mockFetch.mock.calls[0][1].headers as Headers).get("Content-Type"),
    ).toBe("application/json");
  });

  it("returns 428 when the browser has no okta-one session", async () => {
    const response = await GET(
      request("http://studio.test/api/okta-one/auth/me"),
      params("auth", "me"),
    );

    expect(response.status).toBe(428);
    expect(await response.json()).toEqual({
      error: "okta_one_session_missing",
    });
    expect(mockFetch).not.toHaveBeenCalled();
  });

  it("requires a Studio session", async () => {
    mockAuth.mockResolvedValue(null);

    const response = await GET(
      request("http://studio.test/api/okta-one/auth/me", {
        headers: { cookie: SESSION_COOKIE },
      }),
      params("auth", "me"),
    );

    expect(response.status).toBe(401);
    expect(mockFetch).not.toHaveBeenCalled();
  });

  it("refuses session-mutating auth endpoints", async () => {
    for (const path of [
      ["auth", "login"],
      ["auth", "callback"],
      ["auth", "logout"],
      ["auth", "exchange-code"],
    ]) {
      const response = await POST(
        request(`http://studio.test/api/okta-one/${path.join("/")}`, {
          method: "POST",
          headers: { cookie: SESSION_COOKIE },
        }),
        params(...path),
      );

      expect(response.status).toBe(400);
    }
    expect(mockFetch).not.toHaveBeenCalled();
  });

  it("proxies every operation Studio uses", async () => {
    const allowed: Array<[string, string[], string]> = [
      ["GET", ["auth", "me"], "/api/v1/auth/me"],
      ["GET", ["langgraph", "threads"], "/api/v1/langgraph/threads"],
      ["POST", ["langgraph", "threads"], "/api/v1/langgraph/threads"],
      [
        "GET",
        ["langgraph", "threads", "t1", "history"],
        "/api/v1/langgraph/threads/t1/history",
      ],
      [
        "POST",
        ["v2", "langgraph", "threads", "t1", "runs", "stream"],
        "/api/v2/langgraph/threads/t1/runs/stream",
      ],
      [
        "GET",
        ["v2", "langgraph", "threads", "t1", "interrupt"],
        "/api/v2/langgraph/threads/t1/interrupt",
      ],
    ];

    for (const [method, path, upstreamPath] of allowed) {
      mockFetch.mockReset();
      mockFetch.mockResolvedValue(ok());
      const handler = method === "POST" ? POST : GET;

      const response = await handler(
        request(`http://studio.test/api/okta-one/${path.join("/")}`, {
          method,
          headers: { cookie: SESSION_COOKIE },
        }),
        params(...path),
      );

      expect(response.status).toBe(200);
      expect(mockFetch.mock.calls[0][0]).toBe(
        `https://api.one.test${upstreamPath}`,
      );
    }
  });

  it("refuses every path outside the allowlist", async () => {
    for (const path of [
      ["auth", "resolve-agent-token"],
      ["v2", "auth", "resolve-agent-token"],
      ["langgraph", "feedback"],
      ["langgraph", "threads", "t1"],
      ["langgraph", "threads", "t1", "history", "extra"],
      ["langgraph", "threads", "a", "b", "history"],
      ["langgraph", "threads", "t1", "runs", "stream"],
      ["v2", "langgraph", "threads", "t1", "history"],
      ["v2", "langgraph", "threads"],
      ["auth", "me", "extra"],
      ["admin"],
    ]) {
      const response = await POST(
        request(`http://studio.test/api/okta-one/${path.join("/")}`, {
          method: "POST",
          headers: { cookie: SESSION_COOKIE },
        }),
        params(...path),
      );

      expect(response.status).toBe(400);
      expect(await response.json()).toEqual({ error: "path_not_proxyable" });
    }
    expect(mockFetch).not.toHaveBeenCalled();
  });

  it("refuses traversal and empty segments", async () => {
    for (const path of [["auth", ".."], ["."], [""], []]) {
      const response = await GET(
        request("http://studio.test/api/okta-one/x", {
          headers: { cookie: SESSION_COOKIE },
        }),
        params(...path),
      );

      expect(response.status).toBe(400);
    }
    expect(mockFetch).not.toHaveBeenCalled();
  });

  it("routes a leading v2 segment to okta-one's v2 api", async () => {
    mockFetch.mockResolvedValue(ok());

    const response = await GET(
      request(
        "http://studio.test/api/okta-one/v2/langgraph/threads/t1/interrupt",
        { headers: { cookie: SESSION_COOKIE } },
      ),
      params("v2", "langgraph", "threads", "t1", "interrupt"),
    );

    expect(response.status).toBe(200);
    expect(mockFetch.mock.calls[0][0]).toBe(
      "https://api.one.test/api/v2/langgraph/threads/t1/interrupt",
    );
  });

  it("still defaults to v1 when the path has no leading v2 segment", async () => {
    mockFetch.mockResolvedValue(ok());

    await GET(
      request("http://studio.test/api/okta-one/langgraph/threads", {
        headers: { cookie: SESSION_COOKIE },
      }),
      params("langgraph", "threads"),
    );

    expect(mockFetch.mock.calls[0][0]).toBe(
      "https://api.one.test/api/v1/langgraph/threads",
    );
  });

  it("refuses a bare v2 segment with nothing after it", async () => {
    const response = await GET(
      request("http://studio.test/api/okta-one/v2", {
        headers: { cookie: SESSION_COOKIE },
      }),
      params("v2"),
    );

    expect(response.status).toBe(400);
    expect(mockFetch).not.toHaveBeenCalled();
  });

  it("still blocks session-mutating auth endpoints under a v2 prefix", async () => {
    const response = await POST(
      request("http://studio.test/api/okta-one/v2/auth/login", {
        method: "POST",
        headers: { cookie: SESSION_COOKIE },
      }),
      params("v2", "auth", "login"),
    );

    expect(response.status).toBe(400);
    expect(mockFetch).not.toHaveBeenCalled();
  });

  it("is unavailable when okta-one's base URL is unset", async () => {
    delete process.env.OKTA_ONE_API_BASE_URL;

    const response = await GET(
      request("http://studio.test/api/okta-one/auth/me", {
        headers: { cookie: SESSION_COOKIE },
      }),
      params("auth", "me"),
    );

    expect(response.status).toBe(503);
    expect(mockFetch).not.toHaveBeenCalled();
  });

  it("reports a 502 when okta-one is unreachable", async () => {
    mockFetch.mockRejectedValue(new Error("ECONNREFUSED"));

    const response = await POST(
      request("http://studio.test/api/okta-one/langgraph/threads", {
        method: "POST",
        headers: { cookie: SESSION_COOKIE },
        body: JSON.stringify({ prompt: "hi" }),
      }),
      params("langgraph", "threads"),
    );

    expect(response.status).toBe(502);
  });

  it("refuses verbs an allowlisted path is not used with, before any upstream call", async () => {
    const cases: Array<[typeof GET, string, string[]]> = [
      [DELETE, "DELETE", ["auth", "me"]],
      [PUT, "PUT", ["auth", "me"]],
      [PATCH, "PATCH", ["langgraph", "threads"]],
      [POST, "POST", ["langgraph", "threads", "t1", "history"]],
      [GET, "GET", ["v2", "langgraph", "threads", "t1", "runs", "stream"]],
      [POST, "POST", ["v2", "langgraph", "threads", "t1", "interrupt"]],
    ];

    for (const [handler, method, path] of cases) {
      const response = await handler(
        request(`http://studio.test/api/okta-one/${path.join("/")}`, {
          method,
          headers: { cookie: SESSION_COOKIE },
        }),
        params(...path),
      );
      expect(response.status).toBe(405);
    }
    expect(mockFetch).not.toHaveBeenCalled();
  });

  it("logs the hop without ever writing the cookie value", async () => {
    // The cookie is a live session credential. Logs get shipped, tailed and pasted into
    // tickets, so only a fingerprint may appear — this is the assertion that keeps it so.
    const info = jest.spyOn(console, "log").mockImplementation(() => {});
    mockFetch.mockResolvedValue(ok());

    try {
      await GET(
        request("http://studio.test/api/okta-one/auth/me", {
          headers: { cookie: SESSION_COOKIE },
        }),
        params("auth", "me"),
      );

      const logged = JSON.stringify(info.mock.calls);
      expect(logged).not.toContain("signed.cookie");
      expect(info).toHaveBeenCalledWith(
        "okta_one_proxy_request",
        expect.objectContaining({
          method: "GET",
          upstream: "https://api.one.test/api/v1/auth/me",
          forwarded_authorization: false,
          cookie_fp: expect.stringMatching(/^[0-9a-f]{8}$/),
        }),
      );
      expect(info).toHaveBeenCalledWith(
        "okta_one_proxy_response",
        expect.objectContaining({ status: 200 }),
      );
    } finally {
      info.mockRestore();
    }
  });

  it("rejects credential-named query parameters instead of forwarding them upstream", async () => {
    for (const name of [
      "token",
      "access_token",
      "bff_access_token",
      "api_key",
      "Authorization",
    ]) {
      mockFetch.mockClear();
      const response = await GET(
        request(
          `http://studio.test/api/okta-one/auth/me?${name}=secret-value`,
          {
            headers: { cookie: SESSION_COOKIE },
          },
        ),
        params("auth", "me"),
      );

      expect(response.status).toBe(400);
      expect(await response.json()).toEqual({
        error: "credential_in_query_rejected",
      });
      expect(mockFetch).not.toHaveBeenCalled();
    }
  });

  it("still forwards ordinary query parameters, without logging the query string", async () => {
    const info = jest.spyOn(console, "log").mockImplementation(() => {});
    mockFetch.mockResolvedValue(ok());

    try {
      await GET(
        request(
          "http://studio.test/api/okta-one/langgraph/threads?limit=5&skills=Payroll",
          { headers: { cookie: SESSION_COOKIE } },
        ),
        params("langgraph", "threads"),
      );

      expect(mockFetch.mock.calls[0][0]).toBe(
        "https://api.one.test/api/v1/langgraph/threads?limit=5&skills=Payroll",
      );
      expect(JSON.stringify(info.mock.calls)).not.toContain("skills=Payroll");
      expect(info).toHaveBeenCalledWith(
        "okta_one_proxy_request",
        expect.objectContaining({
          upstream: "https://api.one.test/api/v1/langgraph/threads",
        }),
      );
    } finally {
      info.mockRestore();
    }
  });

  it("does not relay Set-Cookie from upstream", async () => {
    mockFetch.mockResolvedValue(
      new Response("{}", {
        status: 200,
        headers: {
          "content-type": "application/json",
          "set-cookie": "okta1_session=rotated; Path=/",
        },
      }),
    );

    const response = await GET(
      request("http://studio.test/api/okta-one/auth/me", {
        headers: { cookie: SESSION_COOKIE },
      }),
      params("auth", "me"),
    );

    expect(response.headers.get("set-cookie")).toBeNull();
  });
});
