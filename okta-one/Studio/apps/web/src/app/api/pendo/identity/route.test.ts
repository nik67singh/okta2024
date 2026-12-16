/** @jest-environment node */
import { createHmac } from "node:crypto";
import { GET } from "./route";
import { auth } from "@/lib/auth";

jest.mock("@/lib/auth", () => ({
  auth: jest.fn(),
}));

const mockAuth = auth as jest.Mock;
const KEY = "test-hmac-key";

beforeEach(() => {
  process.env.PENDO_VISITOR_HMAC_KEY = KEY;
});

afterEach(() => {
  delete process.env.PENDO_VISITOR_HMAC_KEY;
  jest.clearAllMocks();
});

describe("/api/pendo/identity", () => {
  it("returns an HMAC-SHA256 of the normalized email, never the email", async () => {
    mockAuth.mockResolvedValue({ user: { email: " Ada@Okta.com " } });

    const response = await GET();
    const body = await response.json();

    expect(response.status).toBe(200);
    expect(body).toEqual({
      visitorId: createHmac("sha256", KEY).update("ada@okta.com").digest("hex"),
      profileAttributes: {},
    });
    expect(JSON.stringify(body)).not.toMatch(/ada/i);
  });

  it("returns the profile attributes captured at sign-in", async () => {
    mockAuth.mockResolvedValue({
      user: { email: "ada@okta.com" },
      profileAttributes: { department: "IT", workerType: "Employee" },
    });

    const body = await (await GET()).json();

    expect(body.profileAttributes).toEqual({
      department: "IT",
      workerType: "Employee",
    });
  });

  it("rejects a request with no signed-in user", async () => {
    mockAuth.mockResolvedValue(null);

    const response = await GET();

    expect(response.status).toBe(401);
  });

  it("reports Pendo as unconfigured when the key is missing", async () => {
    delete process.env.PENDO_VISITOR_HMAC_KEY;

    const response = await GET();

    expect(response.status).toBe(503);
    expect(mockAuth).not.toHaveBeenCalled();
  });
});
