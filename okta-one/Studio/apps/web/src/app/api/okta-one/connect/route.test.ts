import { GET } from "./route";
import { auth } from "@/lib/auth";

jest.mock("@/lib/auth", () => ({
  auth: jest.fn(),
}));

const mockAuth = auth as jest.Mock;

function request(url: string) {
  return { nextUrl: new URL(url) } as never;
}

beforeEach(() => {
  process.env.OKTA_ONE_API_BASE_URL = "https://api.one.test/";
  process.env.OKTA_ONE_CONNECT_ON_SIGNIN = "true";
  mockAuth.mockResolvedValue({ idToken: "studio-id-token" });
});

describe("/api/okta-one/connect after the Studio sign-in", () => {
  const afterSignin =
    "http://studio.test/api/okta-one/connect?return_to=%2Fdatasets&from=signin";

  it("runs the agent login when connect-on-sign-in is on", async () => {
    const response = await GET(request(afterSignin));

    expect(response.status).toBe(302);
    const location = new URL(response.headers.get("location") as string);
    expect(`${location.origin}${location.pathname}`).toBe(
      "https://api.one.test/api/v1/auth/agent/login",
    );
    expect(location.searchParams.get("return_to")).toBe("/datasets");
    expect(location.searchParams.get("prompt")).toBe("auto");
    // `from` is Studio-only; okta-one never sees it.
    expect(location.searchParams.has("from")).toBe(false);
  });

  it.each([undefined, "false"])(
    "goes straight to the page when connect-on-sign-in is %p",
    async (flag) => {
      if (flag === undefined) delete process.env.OKTA_ONE_CONNECT_ON_SIGNIN;
      else process.env.OKTA_ONE_CONNECT_ON_SIGNIN = flag;

      const response = await GET(request(afterSignin));

      expect(response.status).toBe(302);
      expect(response.headers.get("location")).toBe("/datasets");
    },
  );

  it("still validates return_to before skipping", async () => {
    const response = await GET(
      request(
        "http://studio.test/api/okta-one/connect?return_to=%2F%2Fevil.example&from=signin",
      ),
    );

    expect(response.status).toBe(400);
  });

  it.each([undefined, "false"])(
    "keeps the Connect button in Studio when the flag is %p",
    async (flag) => {
      // okta-one's agent login is not deployed there and would answer 404,
      // leaving the user on an okta-one error page with no way back.
      if (flag === undefined) delete process.env.OKTA_ONE_CONNECT_ON_SIGNIN;
      else process.env.OKTA_ONE_CONNECT_ON_SIGNIN = flag;

      const response = await GET(
        request("http://studio.test/api/okta-one/connect?return_to=%2Fplay"),
      );

      expect(response.status).toBe(302);
      expect(response.headers.get("location")).toBe(
        "/play?okta_one=error&okta_one_reason=agent_login_unavailable",
      );
    },
  );
});

describe("/api/okta-one/connect", () => {
  it("redirects to okta-one's agent login as studio-web with the return path and prompt", async () => {
    const response = await GET(
      request(
        "http://studio.test/api/okta-one/connect?return_to=%2Ftest%3Ftab%3Dchat&prompt=login",
      ),
    );

    expect(response.status).toBe(302);
    const location = new URL(response.headers.get("location") as string);
    expect(`${location.origin}${location.pathname}`).toBe(
      "https://api.one.test/api/v1/auth/agent/login",
    );
    expect(location.searchParams.get("client")).toBe("studio-web");
    expect(location.searchParams.get("return_to")).toBe("/test?tab=chat");
    expect(location.searchParams.get("prompt")).toBe("login");
    expect(response.headers.get("cache-control")).toBe("no-store");
  });

  it("defaults to letting Okta's policy decide, returning to the root", async () => {
    const response = await GET(
      request("http://studio.test/api/okta-one/connect"),
    );

    const location = new URL(response.headers.get("location") as string);
    expect(location.searchParams.get("return_to")).toBe("/");
    expect(location.searchParams.get("prompt")).toBe("auto");
  });

  it.each([
    "https://evil.example/",
    "//evil.example/",
    "/\\evil.example",
    "javascript:alert(1)",
    "/test path",
    // Dot segments that normalize to a protocol-relative path.
    "/.//evil.example/",
    "/a/..//evil.example/",
  ])("rejects a return_to of %p", async (returnTo) => {
    const response = await GET(
      request(
        `http://studio.test/api/okta-one/connect?return_to=${encodeURIComponent(returnTo)}`,
      ),
    );

    expect(response.status).toBe(400);
  });

  it("passes on return_to in normalized form", async () => {
    const response = await GET(
      request(
        `http://studio.test/api/okta-one/connect?return_to=${encodeURIComponent("/a/../play?tab=chat#top")}`,
      ),
    );

    const location = new URL(response.headers.get("location") as string);
    expect(location.searchParams.get("return_to")).toBe("/play?tab=chat#top");
  });

  it("rejects an unknown prompt", async () => {
    const response = await GET(
      request("http://studio.test/api/okta-one/connect?prompt=consent"),
    );

    expect(response.status).toBe(400);
  });

  it("requires a Studio session", async () => {
    mockAuth.mockResolvedValue(null);

    const response = await GET(
      request("http://studio.test/api/okta-one/connect"),
    );

    expect(response.status).toBe(401);
  });

  it("returns to the page with an error when okta-one is not configured", async () => {
    process.env.OKTA_ONE_API_BASE_URL = "";

    const response = await GET(
      request("http://studio.test/api/okta-one/connect?return_to=%2Ftest"),
    );

    expect(response.status).toBe(302);
    expect(response.headers.get("location")).toBe(
      "/test?okta_one=error&okta_one_reason=not_configured",
    );
  });
});
