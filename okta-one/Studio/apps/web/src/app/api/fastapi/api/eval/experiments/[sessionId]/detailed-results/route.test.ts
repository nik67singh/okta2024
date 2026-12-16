import { auth } from "@/lib/auth";

jest.mock("@/lib/auth", () => ({ auth: jest.fn() }));
const mockFetch = jest.fn();
global.fetch = mockFetch;
global.Request = class Request {} as never;
process.env.FASTAPI_BASE_URL = "https://fastapi.example.test";
(global.Response as unknown as { json: typeof Response.json }).json = (
  data: unknown,
  init?: ResponseInit,
) => new Response(JSON.stringify(data), init);

let GET: typeof import("./route").GET;
beforeAll(async () => {
  ({ GET } = await import("./route"));
});
beforeEach(() => {
  mockFetch.mockReset();
  (auth as jest.Mock).mockResolvedValue({
    user: { id: "user" },
    idToken: "test-token",
  });
});

it.each(["", "?limit=500&offset=0", "?limit=500&offset=500"])(
  "forwards detailed-results pagination %s without changing the response",
  async (search) => {
    const body = {
      session_id: "session",
      total_runs: 501,
      runs: [{ run_id: search }],
    };
    mockFetch.mockResolvedValue(new Response(JSON.stringify(body)));
    const response = await GET(
      {
        nextUrl: new URL(
          `http://studio.test/api/fastapi/api/eval/experiments/session/detailed-results${search}`,
        ),
      } as never,
      { params: Promise.resolve({ sessionId: "session" }) },
    );
    expect(mockFetch).toHaveBeenCalledWith(
      `https://fastapi.example.test/api/eval/experiments/session/detailed-results${search}`,
      {
        method: "GET",
        headers: {
          "Content-Type": "application/json",
          Authorization: "Bearer test-token",
        },
      },
    );
    await expect(response.json()).resolves.toEqual(body);
  },
);
