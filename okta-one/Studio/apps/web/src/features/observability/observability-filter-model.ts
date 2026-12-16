export type ObservabilityFilters = {
  endDate: string;
  selectedAgentIds: string[];
  startDate: string;
  timeZone: "UTC" | "PT";
};

export type ObservabilityFilterErrors = {
  agents?: string;
  dates?: string;
};

export function validateObservabilityFilters(
  filters: ObservabilityFilters,
  messages: {
    invalidDateOrder: string;
    missingAgents: string;
    missingDates: string;
  },
): ObservabilityFilterErrors {
  const errors: ObservabilityFilterErrors = {};
  if (filters.selectedAgentIds.length === 0) {
    errors.agents = messages.missingAgents;
  }
  if (!filters.startDate || !filters.endDate) {
    errors.dates = messages.missingDates;
  } else if (filters.startDate > filters.endDate) {
    errors.dates = messages.invalidDateOrder;
  }
  return errors;
}
