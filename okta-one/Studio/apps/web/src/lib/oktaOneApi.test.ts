import {
  isOktaOneSessionMissing,
  OktaOneApiError,
  oktaOneApi,
  oktaOneFetch,
} from "./oktaOneApi";

const mockFetch = jest.fn();
global.fetch = mockFetch;

function ok(body: unknown = { ok: true }) {
  return {
    ok: true,
    status: 200,
    headers: new Headers({ "content-type": "application/json" }),
    json: async () => body,
    text: async () => JSON.stringify(body),
  } as unknown as Response;
}

function err(status: number, body: unknown) {
  return {
    ok: false,
    status,
    statusText: "Request failed",
    headers: new Headers({ "content-type": "application/json" }),
    json: async () => body,
    text: async () => JSON.stringify(body),
  } as unknown as Response;
}

/** Builds a fake streaming Response whose body replays `sse`. */
function streamRes(sse: string): Response {
  const encoder = new TextEncoder();
  const body = new ReadableStream({
    start(controller) {
      controller.enqueue(encoder.encode(sse));
      controller.close();
    },
  });
  return { ok: true, status: 200, body } as unknown as Response;
}

function thinkingFrame(...steps: string[]): string {
  const payload = {
    ui: [
      { name: "thinking", props: { steps: steps.map((text) => ({ text })) } },
    ],
  };
  return `event: values\ndata: ${JSON.stringify(payload)}\n\n`;
}

async function collectStream(
  threadId: string,
  body: {
    message: string;
    pinned_skill_ids?: string[];
    form_values?: Record<string, string>;
  },
): Promise<string[]> {
  const out: string[] = [];
  for await (const label of oktaOneApi.streamRun(threadId, body)) {
    out.push(label);
  }
  return out;
}

beforeEach(() => {
  mockFetch.mockReset();
  mockFetch.mockResolvedValue(ok());
});

describe("oktaOneFetch", () => {
  it("prefixes the proxy path and sends same-origin credentials", async () => {
    await oktaOneFetch("auth/me");

    const [url, init] = mockFetch.mock.calls[0];
    expect(url).toBe("/api/okta-one/auth/me");
    // The proxy reads the okta-one cookie itself; this call is same-origin.
    expect(init.credentials).toBe("same-origin");
  });

  it("collapses a leading slash rather than producing a double slash", async () => {
    await oktaOneFetch("/auth/me");

    expect(mockFetch.mock.calls[0][0]).toBe("/api/okta-one/auth/me");
  });

  it("surfaces the proxy's error code on the thrown error", async () => {
    mockFetch.mockResolvedValue(
      err(428, { error: "okta_one_session_missing" }),
    );

    await expect(oktaOneFetch("auth/me")).rejects.toMatchObject({
      status: 428,
      code: "okta_one_session_missing",
    });
  });
});

describe("isOktaOneSessionMissing", () => {
  it("is true only for a 428 from this client", () => {
    expect(isOktaOneSessionMissing(new OktaOneApiError(428, "x"))).toBe(true);
    expect(isOktaOneSessionMissing(new OktaOneApiError(401, "x"))).toBe(false);
    expect(isOktaOneSessionMissing(new Error("428"))).toBe(false);
  });
});

describe("oktaOneApi chat flow", () => {
  it("creates a thread with the first prompt", async () => {
    await oktaOneApi.createThread("hello");

    const [url, init] = mockFetch.mock.calls[0];
    expect(url).toBe("/api/okta-one/langgraph/threads");
    expect(init.method).toBe("POST");
    expect(JSON.parse(init.body)).toEqual({ prompt: "hello" });
  });

  it("creates a thread with pinned skill ids so history can show them later", async () => {
    await oktaOneApi.createThread("hello", ["skill-1", "skill-2"]);

    const [, init] = mockFetch.mock.calls[0];
    expect(JSON.parse(init.body)).toEqual({
      prompt: "hello",
      pinned_skill_ids: ["skill-1", "skill-2"],
    });
  });

  it("creates reviewer threads without browser-supplied skill ids", async () => {
    await oktaOneApi.createReviewerThread("hello");

    const [url, init] = mockFetch.mock.calls[0];
    expect(url).toBe("/api/studio/reviewer-chat/threads");
    expect(JSON.parse(init.body)).toEqual({ prompt: "hello" });
  });

  it("streams reviewer runs without browser-supplied skill ids", async () => {
    mockFetch.mockResolvedValue(streamRes("event: values\ndata: {}\n\n"));

    const out: string[] = [];
    for await (const label of oktaOneApi.streamReviewerRun("t-1", {
      message: "hello",
    })) {
      out.push(label);
    }

    const [url, init] = mockFetch.mock.calls[0];
    expect(url).toBe("/api/studio/reviewer-chat/threads/t-1/runs/stream");
    expect(JSON.parse(init.body)).toEqual({ message: "hello" });
    expect(out).toEqual([]);
  });

  it("streams a pinned run on the created thread via okta-one's v2 api", async () => {
    mockFetch.mockResolvedValue(streamRes("event: values\ndata: {}\n\n"));

    await collectStream("t-1", {
      message: "hello",
      pinned_skill_ids: ["s-1", "s-2"],
    });

    const [url, init] = mockFetch.mock.calls[0];
    expect(url).toBe("/api/okta-one/v2/langgraph/threads/t-1/runs/stream");
    expect(init.method).toBe("POST");
    expect(JSON.parse(init.body)).toEqual({
      message: "hello",
      pinned_skill_ids: ["s-1", "s-2"],
    });
  });

  it("sends form_values when resuming a paused HITL form", async () => {
    mockFetch.mockResolvedValue(streamRes("event: values\ndata: {}\n\n"));

    await collectStream("t-1", {
      message: "submit",
      form_values: { environment: "prod" },
    });

    const [, init] = mockFetch.mock.calls[0];
    expect(JSON.parse(init.body)).toEqual({
      message: "submit",
      form_values: { environment: "prod" },
    });
  });

  it("yields the latest thinking-step label from each values frame", async () => {
    mockFetch.mockResolvedValue(
      streamRes(
        thinkingFrame("Looking it up") +
          thinkingFrame("Looking it up", "Drafting"),
      ),
    );

    await expect(collectStream("t-1", { message: "hello" })).resolves.toEqual([
      "Looking it up",
      "Drafting",
    ]);
  });

  it("de-dupes identical consecutive labels", async () => {
    mockFetch.mockResolvedValue(
      streamRes(
        thinkingFrame("Same") + thinkingFrame("Same") + thinkingFrame("Same"),
      ),
    );

    await expect(collectStream("t-1", { message: "hello" })).resolves.toEqual([
      "Same",
    ]);
  });

  it("rejects an SSE error frame", async () => {
    mockFetch.mockResolvedValue(
      streamRes(
        'event: error\ndata: {"status": 500, "detail": "run failed"}\n\n',
      ),
    );

    await expect(
      collectStream("t-1", { message: "hello" }),
    ).rejects.toMatchObject({ status: 500, code: "run failed" });
  });
});

describe("oktaOneApi.threadHistory", () => {
  it("reads the thread's history path", async () => {
    await oktaOneApi.threadHistory("thread-7");

    expect(mockFetch.mock.calls[0][0]).toBe(
      "/api/okta-one/langgraph/threads/thread-7/history",
    );
  });

  it("encodes the thread id so it cannot climb the proxy path", async () => {
    await oktaOneApi.threadHistory("../../auth/logout");

    expect(mockFetch.mock.calls[0][0]).toBe(
      "/api/okta-one/langgraph/threads/..%2F..%2Fauth%2Flogout/history",
    );
  });
});

describe("oktaOneApi.searchThreads", () => {
  it("requests server-side keyword and coworker-skill filtering", async () => {
    await oktaOneApi.searchThreads({
      query: "  dental benefits  ",
      skillId: "skill-1",
      limit: 50,
    });

    expect(mockFetch.mock.calls[0][0]).toBe(
      "/api/okta-one/langgraph/threads/search?q=dental+benefits&skill_id=skill-1&limit=50",
    );
  });
});

describe("oktaOneApi.getThreadInterrupt", () => {
  it("reads the thread's v2 interrupt path", async () => {
    mockFetch.mockResolvedValue(ok({ type: "ask_user", prompt: "Which env?" }));

    const interrupt = await oktaOneApi.getThreadInterrupt("thread-7");

    expect(mockFetch.mock.calls[0][0]).toBe(
      "/api/okta-one/v2/langgraph/threads/thread-7/interrupt",
    );
    expect(interrupt).toEqual({ type: "ask_user", prompt: "Which env?" });
  });

  it("returns null when the thread is not paused (200 with null body)", async () => {
    mockFetch.mockResolvedValue(ok(null));

    await expect(oktaOneApi.getThreadInterrupt("thread-7")).resolves.toBeNull();
  });

  it("returns null on a 404 from an older okta-one", async () => {
    mockFetch.mockResolvedValue(err(404, { detail: "Thread is not paused" }));

    await expect(oktaOneApi.getThreadInterrupt("thread-7")).resolves.toBeNull();
  });

  it("rethrows a non-404 failure instead of masking it as not-paused", async () => {
    mockFetch.mockResolvedValue(err(500, { detail: "boom" }));

    await expect(
      oktaOneApi.getThreadInterrupt("thread-7"),
    ).rejects.toMatchObject({ status: 500 });
  });
});
