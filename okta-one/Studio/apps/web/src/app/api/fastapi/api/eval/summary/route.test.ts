import { auth } from "@/lib/auth";

jest.mock("@/lib/auth", () => ({
  auth: jest.fn(),
}));

const mockFetch = jest.fn();
const mockAuth = auth as jest.Mock;

global.fetch = mockFetch;
global.Request = class Request {} as never;
process.env.FASTAPI_BASE_URL = "https://fastapi.example.test";
(global.Response as unknown as { json: typeof Response.json }).json = (
  data: unknown,
  init?: ResponseInit,
) =>
  new Response(JSON.stringify(data), {
    ...init,
    headers: { "content-type": "application/json", ...init?.headers },
  });

let GET: typeof import("./route").GET;

describe("/api/fastapi/api/eval/summary proxy", () => {
  beforeAll(async () => {
    ({ GET } = await import("./route"));
  });

  beforeEach(() => {
    mockFetch.mockReset();
    mockAuth.mockResolvedValue({ idToken: "session-id-token" });
  });

  it("forwards the session ID token to FastAPI", async () => {
    mockFetch.mockResolvedValue(
      new Response(JSON.stringify({ datasets_count: 1 }), {
        status: 200,
        headers: { "content-type": "application/json" },
      }),
    );

    const response = await GET(new Request("http://studio.test") as never);

    expect(mockFetch).toHaveBeenCalledWith(
      "https://fastapi.example.test/api/eval/summary",
      expect.objectContaining({ method: "GET" }),
    );
    expect(mockFetch.mock.calls[0][1].headers.Authorization).toBe(
      "Bearer session-id-token",
    );
    await expect(response.json()).resolves.toEqual({ datasets_count: 1 });
  });

  it("preserves upstream error status and body", async () => {
    mockFetch.mockResolvedValue(
      new Response(
        JSON.stringify({
          detail: {
            code: "NOT_AUTHENTICATED",
            message: "A valid Okta bearer token is required.",
          },
        }),
        {
          status: 401,
          headers: { "content-type": "application/json" },
        },
      ),
    );

    const response = await GET(new Request("http://studio.test") as never);

    expect(response.status).toBe(401);
    await expect(response.json()).resolves.toEqual({
      detail: {
        code: "NOT_AUTHENTICATED",
        message: "A valid Okta bearer token is required.",
      },
    });
  });
});
