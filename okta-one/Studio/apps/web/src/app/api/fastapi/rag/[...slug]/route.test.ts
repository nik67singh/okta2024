import { auth } from "@/lib/auth";

jest.mock("@/lib/auth", () => ({
  auth: jest.fn(),
}));

const mockFetch = jest.fn();
const mockAuth = auth as jest.Mock;

global.fetch = mockFetch;
process.env.FASTAPI_BASE_URL = "https://fastapi.example.test";

let GET: typeof import("./route").GET;

function request(url: string) {
  return {
    headers: new Headers(),
    method: "GET",
    nextUrl: new URL(url),
  } as never;
}

describe("/api/fastapi/rag/[...slug] proxy", () => {
  beforeAll(async () => {
    ({ GET } = await import("./route"));
  });

  beforeEach(() => {
    mockFetch.mockReset();
    mockAuth.mockResolvedValue({ idToken: "session-id-token" });
  });

  it("forwards to the rag namespace for an ordinary slug", async () => {
    mockFetch.mockResolvedValue(
      new Response(JSON.stringify({ ok: true }), {
        status: 200,
        headers: { "content-type": "application/json" },
      }),
    );

    await GET(
      request("http://studio.test/api/fastapi/rag/collections?limit=10"),
      { params: Promise.resolve({ slug: ["collections"] }) },
    );

    expect(mockFetch).toHaveBeenCalledWith(
      "https://fastapi.example.test/api/rag/collections?limit=10",
      expect.objectContaining({ method: "GET" }),
    );
  });

  it("rejects a traversal segment without calling fetch", async () => {
    // BTGAI-2751 / BTVULN-935
    const response = await GET(
      request("http://studio.test/api/fastapi/rag/..%2Fskills"),
      { params: Promise.resolve({ slug: [".."] }) },
    );

    expect(mockFetch).not.toHaveBeenCalled();
    expect(response.status).toBe(404);
  });

  it("returns 401 without calling fetch when there is no session", async () => {
    mockAuth.mockResolvedValue(null);

    const response = await GET(
      request("http://studio.test/api/fastapi/rag/collections"),
      { params: Promise.resolve({ slug: ["collections"] }) },
    );

    expect(mockFetch).not.toHaveBeenCalled();
    expect(response.status).toBe(401);
  });
});
