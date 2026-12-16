import { validateObservabilityFilters } from "./observability-filter-model";

const messages = {
  invalidDateOrder: "invalid order",
  missingAgents: "missing agents",
  missingDates: "missing dates",
};

describe("validateObservabilityFilters", () => {
  it("validates the selections required by both observability tabs", () => {
    expect(
      validateObservabilityFilters(
        {
          endDate: "",
          selectedAgentIds: [],
          startDate: "",
          timeZone: "UTC",
        },
        messages,
      ),
    ).toEqual({ agents: "missing agents", dates: "missing dates" });

    expect(
      validateObservabilityFilters(
        {
          endDate: "2026-10-01",
          selectedAgentIds: ["agent-1"],
          startDate: "2026-10-08",
          timeZone: "PT",
        },
        messages,
      ),
    ).toEqual({ dates: "invalid order" });

    expect(
      validateObservabilityFilters(
        {
          endDate: "2026-10-08",
          selectedAgentIds: ["agent-1"],
          startDate: "2026-10-01",
          timeZone: "UTC",
        },
        messages,
      ),
    ).toEqual({});
  });
});
