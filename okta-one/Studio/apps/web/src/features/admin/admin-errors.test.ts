import { StudioApiError } from "@/lib/apiClient";
import { getAdminErrorText } from "./admin-errors";
import { adminTranslations } from "./translations";

const apiError = (status: number, body: unknown) =>
  new StudioApiError(status, "detail", new Response(null, { status }), body);

describe("getAdminErrorText", () => {
  it("uses the console's own copy for a known error code", () => {
    const error = apiError(409, {
      detail: { code: "LAST_OWNER", message: "server wording" },
    });

    expect(getAdminErrorText(error)).toBe(
      adminTranslations.errors.byCode("LAST_OWNER"),
    );
  });

  it.each([
    ["SKILL_DEACTIVATED", adminTranslations.errors.byCode("SKILL_DEACTIVATED")],
    [
      "STATUS_NOT_ACTIVATABLE",
      adminTranslations.errors.byCode("STATUS_NOT_ACTIVATABLE"),
    ],
    [
      "STATUS_NOT_DRAFTABLE",
      adminTranslations.errors.byCode("STATUS_NOT_DRAFTABLE"),
    ],
    [
      "CANNOT_REVOKE_SELF",
      "You cannot remove your own Super Admin role. Ask another Super Admin.",
    ],
    ["LAST_SUPER_ADMIN", adminTranslations.errors.byCode("LAST_SUPER_ADMIN")],
  ])("maps %s", (code, text) => {
    expect(getAdminErrorText(apiError(409, { detail: { code } }))).toBe(text);
  });

  it("explains a 403 even without a code", () => {
    expect(getAdminErrorText(apiError(403, { detail: "nope" }))).toBe(
      "You need to be a Super Admin to do this.",
    );
  });

  it("falls back to a generic message for an unknown code, never the raw payload", () => {
    const text = getAdminErrorText(
      apiError(500, { detail: { code: "SOMETHING_NEW", message: "secret" } }),
    );

    expect(text).toBe("The action could not be completed.");
    expect(text).not.toContain("secret");
  });

  it("falls back for errors that are not API errors", () => {
    expect(getAdminErrorText(new Error("boom"))).toBe(
      "The action could not be completed.",
    );
    expect(getAdminErrorText(undefined)).toBe(
      "The action could not be completed.",
    );
  });
});
