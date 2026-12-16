import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { OdysseyProvider } from "@okta/odyssey-react-mui";
import { ExperimentConfigurationCell } from "./ExperimentConfigurationCell";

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

it("shows only the count link and lists all agent names on hover and focus", async () => {
  const user = userEvent.setup();
  render(
    <OdysseyProvider>
      <ExperimentConfigurationCell
        experiment={{
          id: "large",
          skill_ids: Array.from(
            { length: 100 },
            (_, index) => `agent-${index}`,
          ),
          skill_names: Array.from(
            { length: 100 },
            (_, index) => `Agent ${index}`,
          ),
        }}
        field="agents"
        agentHref="/datasets/dataset/experiments/large"
      />
    </OdysseyProvider>,
  );
  const count = screen.getByRole("link", { name: "100" });
  expect(count).toHaveAttribute("href", "/datasets/dataset/experiments/large");
  expect(screen.queryByText("Agent 99")).not.toBeInTheDocument();
  await user.hover(count);
  const tooltip = await screen.findByRole("tooltip");
  expect(within(tooltip).getAllByRole("listitem")).toHaveLength(100);
  expect(within(tooltip).getByText("Agent 99")).toBeVisible();
  expect(within(tooltip).getByRole("list")).toHaveStyle({
    maxHeight: "12rem",
    overflowY: "auto",
  });
  await user.unhover(count);
  await user.tab();
  expect(count).toHaveFocus();
  expect(await screen.findByRole("tooltip")).toHaveTextContent("Agent 99");
});

it("lists legacy names without inventing agent links", async () => {
  const user = userEvent.setup();
  render(
    <OdysseyProvider>
      <ExperimentConfigurationCell
        field="agents"
        agentHref="/datasets/dataset/experiments/legacy"
        experiment={{
          id: "legacy",
          skill_names: ["One", "Two", "Three", "Four"],
        }}
      />
    </OdysseyProvider>,
  );
  await user.hover(screen.getByRole("link", { name: "4" }));
  expect(
    within(await screen.findByRole("tooltip")).getAllByRole("listitem"),
  ).toHaveLength(4);
  expect(screen.getAllByRole("link")).toHaveLength(1);
});

it("prefers provided configuration without enabling lookups", async () => {
  const user = userEvent.setup();
  render(
    <OdysseyProvider>
      <ExperimentConfigurationCell
        experiment={{
          id: "session",
          eval_id: "eval",
          skill_ids: ["agent"],
          skill_names: ["Support"],
        }}
        field="agents"
        agentHref="/datasets/dataset/experiments/session"
      />
    </OdysseyProvider>,
  );
  expect(mockConfiguration).toHaveBeenCalledWith("eval", false);
  await user.hover(screen.getByRole("link", { name: "1" }));
  expect(await screen.findByRole("tooltip")).toHaveTextContent("Support");
});

it("uses status configuration without matching names to unrelated IDs", async () => {
  mockConfiguration.mockReturnValue({
    data: { skill_ids: ["agent"], skill_names: ["Original name"] },
  });
  const user = userEvent.setup();
  render(
    <OdysseyProvider>
      <ExperimentConfigurationCell
        experiment={{
          id: "session",
          eval_id: "eval",
          skill_names: ["Unrelated"],
        }}
        field="agents"
        agentHref="/datasets/dataset/experiments/session"
      />
    </OdysseyProvider>,
  );
  expect(mockConfiguration).toHaveBeenCalledWith("eval", true);
  await user.hover(screen.getByRole("link", { name: "1" }));
  const tooltip = await screen.findByRole("tooltip");
  expect(tooltip).toHaveTextContent("Original name");
  expect(tooltip).not.toHaveTextContent("Unrelated");
});

it("keeps legacy names available after lookup failure", async () => {
  mockConfiguration.mockReturnValue({ isError: true });
  const user = userEvent.setup();
  render(
    <OdysseyProvider>
      <ExperimentConfigurationCell
        experiment={{ id: "session", eval_id: "eval", skill_names: ["Legacy"] }}
        field="agents"
        agentHref="/datasets/dataset/experiments/session"
      />
    </OdysseyProvider>,
  );
  await user.hover(screen.getByRole("link", { name: "1" }));
  expect(await screen.findByRole("tooltip")).toHaveTextContent("Legacy");
});

it("does not infer selected metrics from scores", () => {
  render(
    <OdysseyProvider>
      <ExperimentConfigurationCell
        experiment={{ id: "session", metrics: { correctness: 1 } }}
        field="metrics"
      />
    </OdysseyProvider>,
  );
  expect(screen.getByText("-")).toBeVisible();
});

// BTGAI-3912: the evaluation method goes through the shared one-line trigger (its ellipsis comes
// from a CSS module, which jsdom does not load, so the styling itself is checked in Storybook),
// and the whole label is available on hover.
it("shows the evaluation method in the truncating trigger with the full label on hover", async () => {
  const user = userEvent.setup();
  render(
    <OdysseyProvider>
      <ExperimentConfigurationCell
        experiment={{ id: "session", eval_type: "routing_quality" }}
        field="metrics"
      />
    </OdysseyProvider>,
  );
  const label = screen.getByText(/Routing accuracy/);
  // Focusable, so the full text is reachable from the keyboard as well as by hover.
  expect(label).toHaveAttribute("tabindex", "0");
  await user.hover(label);
  expect(await screen.findByRole("tooltip")).toHaveTextContent(
    label.textContent!,
  );
});

it("shows nothing but the missing marker when the evaluation method is unknown", () => {
  render(
    <OdysseyProvider>
      <ExperimentConfigurationCell
        experiment={{ id: "session", eval_type: "not-a-method" }}
        field="metrics"
      />
    </OdysseyProvider>,
  );
  expect(screen.getByText("-")).toBeVisible();
  expect(screen.queryByRole("tooltip")).toBeNull();
});
