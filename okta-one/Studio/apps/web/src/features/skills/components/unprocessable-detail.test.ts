import { StudioApiError } from "@/lib/studioApi/studioFetch";
import { getUnprefixedUnprocessableDetail } from "./unprocessable-detail";

describe("getUnprefixedUnprocessableDetail", () => {
  it("returns the bare detail for a 422 so the prefixed message is not shown", () => {
    const error = new StudioApiError(
      422,
      "Skill has 2000 utterances; adding 3 more would exceed the limit of 2000.",
      new Response(null, { status: 422 }),
    );

    expect(getUnprefixedUnprocessableDetail(error)).toBe(
      "Skill has 2000 utterances; adding 3 more would exceed the limit of 2000.",
    );
    // The class's own message keeps the prefix we are avoiding.
    expect(error.message).toContain("Studio API error 422:");
  });

  it("ignores non-422 API errors so their normal handling still applies", () => {
    const error = new StudioApiError(
      500,
      "Internal Server Error",
      new Response(null, { status: 500 }),
    );

    expect(getUnprefixedUnprocessableDetail(error)).toBeUndefined();
  });

  it("matches a duck-typed 422 even when StudioApiError is mocked away", () => {
    expect(
      getUnprefixedUnprocessableDetail({
        status: 422,
        detail: "Over the cap.",
      }),
    ).toBe("Over the cap.");
  });

  it.each([
    ["a plain Error", new Error("Save request failed")],
    ["null", null],
    ["undefined", undefined],
    ["a string", "boom"],
    ["a 422 with no detail", { status: 422 }],
    ["a 422 with a blank detail", { status: 422, detail: "   " }],
    ["a 422 with a non-string detail", { status: 422, detail: { nested: 1 } }],
  ])("returns undefined for %s", (_label, value) => {
    expect(getUnprefixedUnprocessableDetail(value)).toBeUndefined();
  });
});
