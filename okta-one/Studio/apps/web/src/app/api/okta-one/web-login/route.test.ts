import { GET } from "./route";
import { auth } from "@/lib/auth";

jest.mock("@/lib/auth", () => ({
  auth: jest.fn(),
}));

const mockAuth = auth as jest.Mock;

beforeEach(() => {
  process.env.OKTA_ONE_WEB_BASE_URL = "https://one.test/";
  mockAuth.mockResolvedValue({ idToken: "studio-id-token" });
});

it("redirects to the Okta One Web sign-in, tagged as studio-web", async () => {
  const response = await GET();

  expect(response.status).toBe(302);
  const location = new URL(response.headers.get("location") as string);
  expect(`${location.origin}${location.pathname}`).toBe(
    "https://one.test/api/auth/login",
  );
  expect(location.searchParams.get("client")).toBe("studio-web");
  expect(location.searchParams.get("traffic_type")).toBe("organic_testers");
  expect(response.headers.get("cache-control")).toBe("no-store");
});

it("requires a Studio session", async () => {
  mockAuth.mockResolvedValue(null);

  const response = await GET();

  expect(response.status).toBe(401);
});

it("is unavailable when the Okta One Web URL is not configured", async () => {
  process.env.OKTA_ONE_WEB_BASE_URL = "";

  const response = await GET();

  expect(response.status).toBe(503);
});
