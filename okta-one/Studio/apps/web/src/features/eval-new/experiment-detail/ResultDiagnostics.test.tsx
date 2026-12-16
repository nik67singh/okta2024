import { act, cleanup, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { OdysseyProvider } from "@okta/odyssey-react-mui";
import { PerformanceTable, FailureTable } from "./ResultDiagnostics";

let styles: Set<Element>;
beforeEach(() => {
  styles = new Set(document.head.querySelectorAll("style[data-emotion]"));
});
afterEach(() => {
  cleanup();
  document.head.querySelectorAll("style[data-emotion]").forEach((style) => {
    if (!styles.has(style)) style.remove();
  });
});

it.each([true, false])(
  "shows the scoring note only for missing scores: %s",
  async (missing) => {
    render(
      <OdysseyProvider>
        <PerformanceTable
          pool={["Support"]}
          rows={[
            {
              question: "Help",
              expected_skill: "Support",
              match: true,
              correctness_score: missing ? undefined : 0,
              hallucination_score: missing ? undefined : 1,
            },
          ]}
        />
      </OdysseyProvider>,
    );
    await screen.findByText("Support");
    const note = screen.queryByText(/Not scored: no usable scores/);
    if (missing) {
      expect(note).toBeVisible();
      expect(note?.parentElement?.querySelector("svg")).toHaveAttribute(
        "aria-hidden",
        "true",
      );
      expect(note).not.toHaveTextContent(/^- /);
    } else expect(note).not.toBeInTheDocument();
  },
);

it("uses the DataView empty placeholder when no agent information is available", async () => {
  render(
    <OdysseyProvider>
      <PerformanceTable
        rows={[]}
        pool={[]}
      />
    </OdysseyProvider>,
  );
  const region = screen.getByRole("region", {
    name: "Coworker skill performance",
  });
  expect(
    await within(region).findByRole("heading", {
      name: "No coworker skill information is available.",
    }),
  ).toBeVisible();
  expect(
    within(region).getByText(
      "This experiment's results do not include coworker skill information.",
    ),
  ).toBeVisible();
  expect(
    within(region).queryByRole("button", { name: "Primary" }),
  ).not.toBeInTheDocument();
});

it("renders API-derived agent scores in the DataView table", async () => {
  const onSelect = jest.fn();
  const user = userEvent.setup();
  render(
    <OdysseyProvider>
      <PerformanceTable
        rows={[{ question: "Help", expected_skill: "Support", match: true }]}
        pool={["Support"]}
        onSelect={onSelect}
      />
    </OdysseyProvider>,
  );
  expect(await screen.findByText("100%")).toBeVisible();
  const table = screen.getByRole("table");
  expect(within(table).getAllByRole("columnheader")).toHaveLength(6);
  const agentButtons = within(table).getAllByRole("button", {
    name: "View 1 question for Support",
  });
  expect(agentButtons).toHaveLength(2);
  act(() => agentButtons[0].focus());
  await user.keyboard("{Enter}");
  expect(onSelect).toHaveBeenCalledWith({ agent: "Support" });
  expect(
    screen.queryByRole("link", { name: "Support" }),
  ).not.toBeInTheDocument();
  expect(
    screen.queryByText("No coworker skill information is available."),
  ).not.toBeInTheDocument();
});

it("uses the shared DataView for failure counts, including zero counts", async () => {
  render(
    <OdysseyProvider>
      <FailureTable
        rows={[
          { question: "a", error: "Timeout" },
          { question: "b", match: false, is_retrieval_gap: false },
        ]}
      />
    </OdysseyProvider>,
  );
  const execution = await within(
    screen.getByRole("region", { name: "System error" }),
  ).findByText("System error");
  expect(execution.closest("tr")).toHaveTextContent("1");
  expect(
    screen.getByText("Answer not in the docs").closest("tr"),
  ).toHaveTextContent("0");
  expect(
    within(screen.getByRole("region", { name: "Failure modes" })).getAllByRole(
      "table",
    ),
  ).toHaveLength(3);
  expect(
    screen.getByRole("heading", { name: "Routing accuracy", level: 2 }),
  ).toBeVisible();
  expect(
    screen.getByRole("heading", {
      name: "Correctness & Hallucination",
      level: 2,
    }),
  ).toBeVisible();
  expect(
    screen.getByText("Wrong coworker skill answered").closest("tr"),
  ).toHaveTextContent("-");
});

it("shows missing counts as plain text without an info icon", async () => {
  render(
    <OdysseyProvider>
      <FailureTable rows={[{ question: "a" }]} />
    </OdysseyProvider>,
  );
  const system = within(screen.getByRole("region", { name: "System error" }));
  await system.findByText("System error");
  expect(
    screen.queryByRole("img", { name: "About question counts" }),
  ).not.toBeInTheDocument();
  expect(
    screen.queryByRole("img", {
      name: "Not enough data to calculate this count.",
    }),
  ).not.toBeInTheDocument();
});

it("renders the agent name as plain text when no onSelect handler is provided", async () => {
  render(
    <OdysseyProvider>
      <PerformanceTable
        rows={[]}
        pool={["Support"]}
      />
    </OdysseyProvider>,
  );
  expect(await screen.findByText("Support")).toBeVisible();
  expect(
    screen.queryByRole("button", { name: /Support/ }),
  ).not.toBeInTheDocument();
  expect(
    screen.queryByRole("link", { name: "Support" }),
  ).not.toBeInTheDocument();
});
