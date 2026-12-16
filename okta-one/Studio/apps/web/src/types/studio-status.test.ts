import { toRagDisplayStatus } from "@/types/studio-status";

describe("toRagDisplayStatus", () => {
  it.each([
    ["draft", "draft"],
    ["pending_review", "pending"],
    ["approved", "pending"],
    ["active", "active"],
    ["rejected", "failed"],
    ["failed", "failed"],
  ])("maps backend status %s to display status %s", (backend, display) => {
    expect(toRagDisplayStatus(backend)).toBe(display);
  });

  it("normalizes case and surrounding whitespace", () => {
    expect(toRagDisplayStatus(" Active ")).toBe("active");
  });

  it("returns undefined for empty or unknown values", () => {
    expect(toRagDisplayStatus(null)).toBeUndefined();
    expect(toRagDisplayStatus("")).toBeUndefined();
    expect(toRagDisplayStatus("constructor")).toBeUndefined();
  });

  it("leaves inactive and archived unmapped until the lifecycle defines them", () => {
    expect(toRagDisplayStatus("inactive")).toBeUndefined();
    expect(toRagDisplayStatus("archived")).toBeUndefined();
  });
});
