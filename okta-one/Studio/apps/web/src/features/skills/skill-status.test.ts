import { SKILL_STATUS_VALUES } from "@/types/studio-status";
import { SkillStatus as GeneratedSkillStatus } from "@/lib/generated/studio/model";
import {
  getSkillStatus,
  getSkillStatusFilterOptions,
  getSkillStatusLabel,
  getSkillStatusSeverity,
  isKnownSkillStatus,
  parseSkillStatus,
} from "./skill-status";

describe("skill status", () => {
  it("covers every status in the generated API enum", () => {
    expect([...SKILL_STATUS_VALUES].sort()).toEqual(
      Object.values(GeneratedSkillStatus).sort(),
    );
  });

  it.each([
    ["draft", "Draft", "default"],
    ["staging", "Staging", "info"],
    ["pending", "Pending", "warning"],
    ["active", "Active", "success"],
    ["failed", "Failed", "error"],
    ["deactivated", "Deactivated", "default"],
  ] as const)("labels %s as %s with %s severity", (status, label, severity) => {
    expect(isKnownSkillStatus(status)).toBe(true);
    expect(getSkillStatusLabel(status)).toBe(label);
    expect(getSkillStatusSeverity(status)).toBe(severity);
  });

  it.each(["approved", "ready", "deprecated", "archived", "disabled"])(
    "shows the retired %s value as-is with a neutral severity",
    (status) => {
      expect(isKnownSkillStatus(status)).toBe(false);
      expect(getSkillStatusLabel(status)).toBe(status);
      expect(getSkillStatusSeverity(status)).toBe("default");
    },
  );

  it("labels a blank status as a draft", () => {
    expect(getSkillStatusLabel("  ")).toBe("Draft");
  });

  it.each([
    [undefined, "draft"],
    [null, "draft"],
    ["", "draft"],
    [" Staging ", "staging"],
  ])("normalizes %j to %s", (status, expected) => {
    expect(getSkillStatus({ status })).toBe(expected);
  });

  it.each([
    [" Active ", "active"],
    [undefined, "draft"],
    ["ready", undefined],
    ["approved", undefined],
    ["bogus", undefined],
  ])("parses %j as the lifecycle status %j", (status, expected) => {
    expect(parseSkillStatus({ status })).toBe(expected);
  });

  it("offers one filter option per status, in SKILL_STATUS_VALUES order", () => {
    expect(getSkillStatusFilterOptions()).toEqual(
      SKILL_STATUS_VALUES.map((status) => ({
        label: getSkillStatusLabel(status),
        value: status,
      })),
    );
  });

  it("limits filter options to the requested statuses", () => {
    expect(
      getSkillStatusFilterOptions(["active", "draft", "pending"]).map(
        (option) => option.value,
      ),
    ).toEqual(["active", "draft", "pending"]);
  });
});
