import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { OdysseyProvider } from "@okta/odyssey-react-mui";
import { ExperimentResult, ExperimentMetrics } from "./ExperimentMetrics";

jest.mock("@/lib/apiClient", () => ({
  apiClient: { eval: { useExperimentMetrics: () => ({}) } },
}));

it("uses embedded scores and inverts the hallucination delta once", () => {
  render(
    <OdysseyProvider>
      <ExperimentMetrics
        experiment={{
          id: "session",
          metrics: { hallucination: 0.9 },
          previous_eval_id: "previous",
          delta: { hallucination: 0.05 },
        }}
        metric="hallucination"
      />
    </OdysseyProvider>,
  );
  expect(screen.getByText("10%")).toBeVisible();
  expect(screen.getByText("-5 pp vs. previous run")).toBeVisible();
});
it("does not pass the exact 20 percent hallucination boundary", () => {
  render(
    <OdysseyProvider>
      <ExperimentResult
        experiment={{
          id: "session",
          status: "completed",
          metrics: {
            routing_accuracy: 0.9,
            correctness: 0.9,
            hallucination: 0.8,
          },
        }}
      />
    </OdysseyProvider>,
  );
  expect(screen.getByText("Failed")).toBeVisible();
});
it("shows cancelled experiments as failed status tags", () => {
  render(
    <OdysseyProvider>
      <ExperimentResult experiment={{ id: "session", status: "cancelled" }} />
    </OdysseyProvider>,
  );
  expect(screen.getByText("Failed").closest(".MuiChip-root")).toHaveClass(
    "MuiChip-colorError",
  );
});
it.each([
  [0.9, 0.9, "Passed"],
  [0.799, 0.9, "Failed"],
  [0.9, 0.799, "Failed"],
  [0.8, 0.8, "Passed"],
])(
  "checks 80 percent thresholds for routing %s and correctness %s",
  (routing, correctness, expected) => {
    render(
      <OdysseyProvider>
        <ExperimentResult
          experiment={{
            id: "session",
            status: "completed",
            metrics: {
              routing_accuracy: routing,
              correctness,
              hallucination: 0.95,
            },
          }}
        />
      </OdysseyProvider>,
    );
    expect(screen.getByText(expected)).toBeVisible();
  },
);

it("does not show partial metrics for running experiments", () => {
  render(
    <OdysseyProvider>
      <ExperimentMetrics
        experiment={{
          id: "session",
          status: "running",
          metrics: { correctness: 0.9 },
        }}
        metric="correctness"
      />
    </OdysseyProvider>,
  );
  expect(screen.getByText("-")).toBeVisible();
});

it("shows a keyboard-accessible running tooltip and decorative spinner", async () => {
  const user = userEvent.setup();
  render(
    <OdysseyProvider>
      <ExperimentResult
        experiment={{ id: "run", status: "running", completed: 1, total: 5 }}
      />
    </OdysseyProvider>,
  );
  expect(screen.getByText("1 of 5 questions")).toBeVisible();
  expect(screen.getByRole("progressbar", { hidden: true })).toBeVisible();
  expect(screen.queryByRole("progressbar")).not.toBeInTheDocument();
  await user.tab();
  expect(await screen.findByRole("tooltip")).toHaveTextContent("Running");
  expect(document.activeElement).toHaveAttribute("aria-describedby");
});

it.each([
  { completed: -1, total: 5 },
  { completed: 6, total: 5 },
  { completed: 0, total: 0 },
  {},
])("omits invalid progress %j", (progress) => {
  render(
    <OdysseyProvider>
      <ExperimentResult
        experiment={{ id: "run", status: "running", ...progress }}
      />
    </OdysseyProvider>,
  );
  expect(screen.getByText("Running")).toBeVisible();
  expect(screen.queryByText(/of .* questions/)).not.toBeInTheDocument();
});

it("labels a queued run as waiting to start", () => {
  render(
    <OdysseyProvider>
      <ExperimentResult experiment={{ id: "run", status: "queued" }} />
    </OdysseyProvider>,
  );
  expect(screen.getByText("Waiting to start")).toBeVisible();
});
