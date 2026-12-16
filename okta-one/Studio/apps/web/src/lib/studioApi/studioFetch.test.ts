import { studioFetch, studioFetchRaw, StudioApiError } from "./studioFetch";

const mockFetch = jest.fn();

global.fetch = mockFetch;

describe("studioFetch", () => {
  it.each([200, 404, 422, 403])(
    "does not parse empty HEAD bodies with JSON headers (%i)",
    async (status) => {
      const response = new Response(null, {
        status,
        headers: { "content-type": "application/json" },
      });
      const parse = jest.spyOn(response, "json");
      mockFetch.mockResolvedValue(response);
      const request = studioFetch(
        "/api/skills/name-exists?skill_name=Support",
        { method: "HEAD" },
      );
      if (status === 200) {
        await expect(request).resolves.toMatchObject({
          data: undefined,
          status,
        });
      } else {
        await expect(request).rejects.toMatchObject({
          name: "StudioApiError",
          status,
        });
      }
      expect(parse).not.toHaveBeenCalled();
    },
  );

  beforeEach(() => {
    mockFetch.mockReset();
  });

  it("rewrites generated API paths to the Studio proxy", async () => {
    mockFetch.mockResolvedValue(
      new Response(JSON.stringify([{ id: "skill-1" }]), {
        status: 200,
        headers: { "content-type": "application/json" },
      }),
    );

    await studioFetch("/api/skills");

    expect(mockFetch).toHaveBeenCalledWith(
      "/api/studio/skills",
      expect.objectContaining({ method: "GET" }),
    );
  });

  it("does not rewrite paths that already target the Studio proxy", async () => {
    mockFetch.mockResolvedValue(new Response(null, { status: 204 }));

    await studioFetch("/api/studio/skills", {
      params: { limit: 25 },
    });

    expect(mockFetch.mock.calls[0][0]).toBe("/api/studio/skills?limit=25");
  });

  it("serializes JSON bodies and removes caller security headers", async () => {
    mockFetch.mockResolvedValue(
      new Response(JSON.stringify({ id: "skill-1" }), {
        status: 201,
        headers: { "content-type": "application/json" },
      }),
    );

    await studioFetch("/api/skills", {
      method: "POST",
      headers: {
        Authorization: "Bearer caller-token",
        Cookie: "okta1_session=caller-cookie",
      },
      body: { name: "Expense approval" } as unknown as BodyInit,
    });

    const request = mockFetch.mock.calls[0][1];
    const headers = request.headers as Headers;
    expect(request.body).toBe(JSON.stringify({ name: "Expense approval" }));
    expect("params" in request).toBe(false);
    expect(headers.get("content-type")).toBe("application/json");
    expect(headers.has("authorization")).toBe(false);
    expect(headers.has("cookie")).toBe(false);
  });

  it("does not force JSON content type for body init values", async () => {
    mockFetch.mockResolvedValue(new Response(null, { status: 204 }));
    const body = new URLSearchParams({ name: "Expense approval" });

    await studioFetch("/api/skills", {
      method: "POST",
      body,
    });

    const request = mockFetch.mock.calls[0][1];
    expect(request.body).toBe(body);
    expect((request.headers as Headers).has("content-type")).toBe(false);
  });

  it("preserves query params from URLs and request options", async () => {
    mockFetch.mockResolvedValue(new Response(null, { status: 204 }));

    await studioFetch("/api/rag/data-sources?limit=10", {
      params: { cursor: "abc", filter: ["owned", "active"] },
    });

    expect(mockFetch.mock.calls[0][0]).toBe(
      "/api/studio/rag/data-sources?limit=10&cursor=abc&filter=owned&filter=active",
    );
  });

  it("supports multipart form bodies without forcing a JSON content type", async () => {
    mockFetch.mockResolvedValue(
      new Response(JSON.stringify({ uploaded: true }), {
        status: 200,
        headers: { "content-type": "application/json" },
      }),
    );
    const formData = new FormData();
    formData.append("file", new Blob(["csv"]), "dataset.csv");

    await studioFetch("/api/eval/datasets/upload", {
      method: "POST",
      body: formData,
    });

    const request = mockFetch.mock.calls[0][1];
    expect(request.body).toBe(formData);
    expect((request.headers as Headers).has("content-type")).toBe(false);
  });

  it("throws normalized API errors", async () => {
    mockFetch.mockResolvedValue(
      new Response(JSON.stringify({ message: "No access" }), {
        status: 403,
        statusText: "Forbidden",
        headers: { "content-type": "application/json" },
      }),
    );

    await expect(studioFetch("/api/rbac/access")).rejects.toMatchObject({
      name: "StudioApiError",
      status: 403,
      detail: "No access",
      body: { message: "No access" },
    } satisfies Partial<StudioApiError>);
  });

  it("returns an unconsumed streaming response through the Studio proxy", async () => {
    const response = new Response("event: values\ndata: {}\n\n", {
      status: 200,
      headers: { "content-type": "text/event-stream" },
    });
    mockFetch.mockResolvedValue(response);

    await expect(
      studioFetchRaw("/api/reviewer-chat/threads/thread-1/runs/stream", {
        method: "POST",
        body: { message: "hello" },
      }),
    ).resolves.toBe(response);
    expect(mockFetch.mock.calls[0][0]).toBe(
      "/api/studio/reviewer-chat/threads/thread-1/runs/stream",
    );
    expect(await response.text()).toContain("event: values");
  });

  it("normalizes errors before returning a raw response", async () => {
    mockFetch.mockResolvedValue(
      new Response(JSON.stringify({ detail: "Reviewer access is required." }), {
        status: 403,
        headers: { "content-type": "application/json" },
      }),
    );

    await expect(
      studioFetchRaw("/api/reviewer-chat/threads", { method: "POST" }),
    ).rejects.toMatchObject({
      name: "StudioApiError",
      status: 403,
      detail: "Reviewer access is required.",
    });
  });
});
