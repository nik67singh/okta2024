import { auth } from "@/lib/auth";

jest.mock("@/lib/auth", () => ({
  auth: jest.fn(),
}));

const mockFetch = jest.fn();
const mockAuth = auth as jest.Mock;

global.fetch = mockFetch;
global.Request = class Request {} as never;
(global.Response as unknown as { json: typeof Response.json }).json = (
  data: unknown,
  init?: ResponseInit,
) =>
  new Response(JSON.stringify(data), {
    ...init,
    headers: { "content-type": "application/json", ...init?.headers },
  });

const SESSION_COOKIE = "okta1_session=signed.cookie";

function request(body: unknown, cookie?: string) {
  return {
    json: async () => body,
    cookies: {
      get: (name: string) => {
        const value = cookie
          ?.split(";")
          .map((c) => c.trim())
          .find((c) => c.startsWith(`${name}=`))
          ?.slice(name.length + 1);
        return value ? { value } : undefined;
      },
    },
  } as never;
}

function ok(body: unknown = { eval_id: "eval-1", status: "running" }) {
  return new Response(JSON.stringify(body), {
    status: 200,
    headers: { "content-type": "application/json" },
  });
}

let POST: typeof import("./route").POST;

describe("/api/fastapi/api/eval/run-routing proxy", () => {
  beforeAll(async () => {
    ({ POST } = await import("./route"));
  });

  beforeEach(() => {
    mockFetch.mockReset();
    mockAuth.mockResolvedValue({
      user: { email: "test@okta.com" },
      idToken: "studio-id-token",
    });
  });

  it("forwards the studio id token and the okta-one session cookie", async () => {
    mockFetch.mockResolvedValue(ok());

    await POST(
      request(
        { skill_ids: ["skill-1"], dataset_id: "dataset-1" },
        SESSION_COOKIE,
      ),
    );

    const [, init] = mockFetch.mock.calls[0];
    expect(init.headers.Authorization).toBe("Bearer studio-id-token");
    expect(init.headers.Cookie).toBe(SESSION_COOKIE);
  });

  it("omits the Cookie header entirely when there is no okta-one session yet", async () => {
    mockFetch.mockResolvedValue(ok());

    await POST(request({ skill_ids: ["skill-1"], dataset_id: "dataset-1" }));

    const [, init] = mockFetch.mock.calls[0];
    expect(init.headers.Cookie).toBeUndefined();
  });

  it("does not send the caller's own accessToken to FastAPI", async () => {
    // The old (broken) plumbing forwarded a Studio-issued access_token as
    // bff_access_token so the background job could present it to the Okta
    // One BFF — which always rejected it (cid pinned to okta-one's own
    // client). That field is gone: the cookie above is the only channel now.
    mockAuth.mockResolvedValue({
      idToken: "studio-id-token",
      accessToken: "studio-access-token",
    });
    mockFetch.mockResolvedValue(ok());

    await POST(
      request(
        { skill_ids: ["skill-1"], dataset_id: "dataset-1" },
        SESSION_COOKIE,
      ),
    );

    const [, init] = mockFetch.mock.calls[0];
    const sentBody = JSON.parse(init.body);
    expect(sentBody.bff_access_token).toBeUndefined();
  });

  it("relays a 428 (no okta-one session) from FastAPI as-is", async () => {
    mockFetch.mockResolvedValue(
      new Response(
        JSON.stringify({
          detail: "Connect Okta One Agents before running an evaluation.",
        }),
        { status: 428, headers: { "content-type": "application/json" } },
      ),
    );

    const response = await POST(
      request({ skill_ids: ["skill-1"], dataset_id: "dataset-1" }),
    );

    expect(response.status).toBe(428);
    await expect(response.json()).resolves.toEqual({
      error: "Connect Okta One Agents before running an evaluation.",
    });
  });
});
