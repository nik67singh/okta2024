import { TOOL_STATUS_VALUES } from "@/types/studio-status";
import { ToolStatus as GeneratedToolStatus } from "@/lib/generated/studio/model";
import {
  getToolStatusFilterLabel,
  getToolStatusFilterOptions,
  getToolStatusLabel,
  getToolStatusSeverity,
  isKnownToolStatus,
} from "./tool-status";

describe("tool status", () => {
  it("covers every status in the generated API enum", () => {
    expect([...TOOL_STATUS_VALUES].sort()).toEqual(
      Object.values(GeneratedToolStatus).sort(),
    );
  });

  it.each([
    ["active", "Active", "success"],
    ["pending", "Pending", "warning"],
    ["disabled", "Disabled", "error"],
  ] as const)("labels %s as %s with %s severity", (status, label, severity) => {
    expect(isKnownToolStatus(status)).toBe(true);
    expect(getToolStatusLabel(status)).toBe(label);
    expect(getToolStatusFilterLabel(status)).toBe(label);
    expect(getToolStatusSeverity(status)).toBe(severity);
  });

  it("reads a padded status the same way", () => {
    expect(getToolStatusSeverity(" Pending ")).toBe("warning");
  });

  it.each(["approved", "draft", "retired"])(
    "shows the unknown %s value as-is with a neutral severity",
    (status) => {
      expect(isKnownToolStatus(status)).toBe(false);
      expect(getToolStatusLabel(status)).toBe(status);
      expect(getToolStatusSeverity(status)).toBe("default");
    },
  );

  it("labels a blank status N/A", () => {
    expect(getToolStatusLabel("")).toBe("N/A");
  });

  it("offers one filter option per status, then any unknown ones from the data", () => {
    expect(getToolStatusFilterOptions(["pending", "retired"])).toEqual([
      ...TOOL_STATUS_VALUES.map((status) => ({
        label: getToolStatusLabel(status),
        value: status,
      })),
      { label: "retired", value: "retired" },
    ]);
  });
});
