import { getEditStepId, getEditStepUrl } from "./step-routing";

describe("edit step routing", () => {
  it.each([
    [null, "profile"],
    ["unknown", "profile"],
    ["profile", "profile"],
    ["set-utterances", "utterances"],
    ["set-uttraces", "utterances"],
    ["utterances", "utterances"],
    ["mcp-tools", "mcp-tools"],
    ["data-collections", "data-collections"],
    ["add-user", "ownership"],
    ["ownership", "ownership"],
    ["review", "review"],
  ])("resolves %s to %s", (query, expected) => {
    expect(getEditStepId(query)).toBe(expected);
  });

  it("updates only the step parameter and preserves the route and hash", () => {
    expect(
      getEditStepUrl(
        "http://localhost:3000/coworker-skills/agent-id/edit?source=list&step=profile#details",
        "utterances",
      ),
    ).toBe(
      "/coworker-skills/agent-id/edit?source=list&step=set-utterances#details",
    );
  });

  it("uses the ownership link requested by the edit flow", () => {
    expect(
      getEditStepUrl(
        "http://localhost:3000/coworker-skills/id/edit",
        "ownership",
      ),
    ).toBe("/coworker-skills/id/edit?step=add-user");
  });
});
