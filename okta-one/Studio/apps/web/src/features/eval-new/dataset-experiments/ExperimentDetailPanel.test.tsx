import { render, screen, within } from "@testing-library/react";
import { OdysseyProvider } from "@okta/odyssey-react-mui";
import type { DatasetExperiment } from "@/lib/studioApi/eval-datasets";
import { ExperimentDetailPanel } from "./ExperimentDetailPanel";

const mockConfiguration = jest.fn();
jest.mock("@/lib/apiClient", () => ({
  apiClient: {
    eval: {
      useExperimentConfiguration: (...args: unknown[]) =>
        mockConfiguration(...args),
    },
  },
}));
beforeEach(() => mockConfiguration.mockReset().mockReturnValue({}));

// BTGAI-3912: the expanded row shows, in full, the values the experiments table cuts off.
const longName =
  "Employee-support-routing-evaluation-with-a-long-descriptive-name-for-layout-validation";
const longCreator =
  "someone.with.a.very.long.email.address@subdomain.example.test";

const experiment = (overrides: Partial<DatasetExperiment> = {}) =>
  ({
    id: "session-1",
    eval_id: "run-1",
    name: longName,
    description: "Checks routing on the golden set",
    created_by: longCreator,
    eval_type: "routing_quality",
    skill_names: ["Support agent", "Payroll agent"],
    start_time: "2026-09-01T12:00:00Z",
    ...overrides,
  }) as DatasetExperiment;

const setup = (value: DatasetExperiment) =>
  render(
    <OdysseyProvider>
      <ExperimentDetailPanel experiment={value} />
    </OdysseyProvider>,
  );

const valueOf = (label: string) => {
  const term = screen.getByText(label, { selector: "dt" });
  return within(term.parentElement!).getByText(/./, { selector: "dd" });
};

it("shows every value the table shortens, in full", () => {
  setup(experiment());

  expect(valueOf("Experiment")).toHaveTextContent(longName);
  expect(valueOf("Description")).toHaveTextContent(
    "Checks routing on the golden set",
  );
  expect(valueOf("Run by")).toHaveTextContent(longCreator);
  expect(valueOf("Evaluation Metrics")).toHaveTextContent(/Routing accuracy/);
  expect(valueOf("Coworker skills tested")).toHaveTextContent(
    "Support agent, Payroll agent",
  );
  expect(valueOf("Created")).toHaveTextContent(/2026/);
});

it("shows the missing marker for a value the experiment does not have", () => {
  setup(
    experiment({
      description: undefined,
      created_by: undefined,
      eval_type: undefined,
      skill_names: undefined,
      start_time: undefined,
    }),
  );

  for (const label of [
    "Description",
    "Run by",
    "Evaluation Metrics",
    "Coworker skills tested",
    "Created",
  ]) {
    expect(valueOf(label)).toHaveTextContent("-");
  }
});

it("does not invent a metric label for an unknown evaluation type", () => {
  setup(experiment({ eval_type: "not-a-method" as never }));

  expect(valueOf("Evaluation Metrics")).toHaveTextContent("-");
});

it("is a labelled description list, so a screen reader reads each label with its value", () => {
  setup(experiment());

  const list = screen.getByLabelText(longName);
  expect(list.tagName).toBe("DL");
  expect(within(list).getAllByText(/./, { selector: "dt" })).toHaveLength(6);
});

// Copilot review: the panel must show what the table cells resolve, not only the list payload.
describe("values that come from the per-run lookup", () => {
  const withoutInlineConfig = (overrides: Partial<DatasetExperiment> = {}) =>
    experiment({
      eval_type: undefined,
      skill_ids: undefined,
      skill_names: undefined,
      ...overrides,
    });

  it("shows the evaluation method and skills the lookup returns", () => {
    mockConfiguration.mockReturnValue({
      data: {
        eval_type: "routing_quality",
        skill_ids: ["a", "b"],
        skill_names: ["Looked-up agent", "Another looked-up agent"],
      },
    });
    setup(withoutInlineConfig());

    expect(valueOf("Evaluation Metrics")).toHaveTextContent(/Routing accuracy/);
    expect(valueOf("Coworker skills tested")).toHaveTextContent(
      "Looked-up agent, Another looked-up agent",
    );
  });

  it("asks for the lookup when the list payload lacks the configuration", () => {
    setup(withoutInlineConfig());

    expect(mockConfiguration).toHaveBeenCalledWith("run-1", true);
  });

  it("does not ask for it when the list payload already has everything", () => {
    setup(experiment({ skill_ids: ["a", "b"] }));

    expect(mockConfiguration).toHaveBeenCalledWith("run-1", false);
  });

  it("falls back to the id for a skill that has no name, as the table does", () => {
    setup(
      experiment({
        skill_ids: ["named", "unnamed-id"],
        skill_names: ["Named agent", ""],
      }),
    );

    expect(valueOf("Coworker skills tested")).toHaveTextContent(
      "Named agent, unnamed-id",
    );
  });

  it("keeps legacy names when only names are known", () => {
    setup(withoutInlineConfig({ skill_names: ["Legacy agent"] }));

    expect(valueOf("Coworker skills tested")).toHaveTextContent("Legacy agent");
  });
});
