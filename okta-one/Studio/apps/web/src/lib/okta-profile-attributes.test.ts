import { pickProfileAttributes } from "./okta-profile-attributes";

describe("pickProfileAttributes", () => {
  it("reads department, location and workerType", () => {
    expect(
      pickProfileAttributes({
        department: "IT",
        location: "San Francisco",
        workerType: "Employee",
        email: "ada@okta.com",
      }),
    ).toEqual({
      department: "IT",
      location: "San Francisco",
      workerType: "Employee",
    });
  });

  it("prefers earlier sources and falls back to later ones per claim", () => {
    expect(
      pickProfileAttributes(
        { department: "Legal" },
        { department: "IT", workerType: "Contractor" },
      ),
    ).toEqual({ department: "Legal", workerType: "Contractor" });
  });

  it("drops blank and non-string values", () => {
    expect(
      pickProfileAttributes(
        { department: "  ", location: { city: "SF" }, workerType: 3 },
        null,
        undefined,
      ),
    ).toEqual({});
  });
});
