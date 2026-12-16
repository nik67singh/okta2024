import { act, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { OdysseyProvider } from "@okta/odyssey-react-mui";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { NewExperiment } from "./NewExperiment";

jest.mock(
  "@/features/eval-new/dataset-experiments/UploadDatasetDialog",
  () => ({
    UploadDatasetDialog: () => null,
  }),
);

const mockPush = jest.fn();
let mockIsSuperAdmin = false;
let mockHasOwnership = true;
let mockCanUsePolicy = true;
let mockAccessLoading = false;
let mockAccessError: string | null = null;
jest.mock("@/providers/Capability", () => ({
  useCapabilityContext: () => ({
    isSuperAdmin: mockIsSuperAdmin,
    hasOwnership: () => mockHasOwnership,
    canUsePolicy: () => mockCanUsePolicy,
    isLoading: mockAccessLoading,
    error: mockAccessError,
    refresh: jest.fn(),
  }),
}));
jest.mock("next/navigation", () => ({
  useRouter: () => ({ push: mockPush }),
  useSearchParams: () => new URLSearchParams(),
}));
beforeEach(() => {
  mockIsSuperAdmin = false;
  mockHasOwnership = true;
  mockCanUsePolicy = true;
  mockAccessLoading = false;
  mockAccessError = null;
  mockPush.mockClear();
});

function renderForm() {
  return render(
    <QueryClientProvider client={new QueryClient()}>
      <OdysseyProvider>
        <NewExperiment />
      </OdysseyProvider>
    </QueryClientProvider>,
  );
}

it.each(["denied", "loading", "error"])(
  "blocks submission when access is %s",
  (state) => {
    mockCanUsePolicy = state !== "denied";
    mockAccessLoading = state === "loading";
    mockAccessError = state === "error" ? "unavailable" : null;
    renderForm();
    expect(screen.getByRole("status")).toBeVisible();
    expect(
      screen.getByRole("button", { name: "Start the experiment" }),
    ).toHaveAttribute("aria-disabled", "true");
    if (state === "error")
      expect(screen.getByRole("button", { name: "Retry" })).toBeVisible();
  },
);

it("renders the template, keeps submission disabled and returns to datasets", async () => {
  const user = userEvent.setup();
  renderForm();
  expect(
    screen.getByRole("heading", { level: 3, name: "New experiment" }),
  ).toBeVisible();
  const description = screen.getByRole("textbox", { name: /Description/ });
  expect(description).toBeEnabled();
  expect(description.tagName).toBe("TEXTAREA");
  await user.type(description, "Compare agent responses");
  expect(description).toHaveValue("Compare agent responses");
  expect(
    screen.getByRole("button", { name: "Start the experiment" }),
  ).toHaveAttribute("aria-disabled", "true");
  expect(
    screen.getByRole("button", { name: "Select dataset" }),
  ).not.toHaveAttribute("aria-disabled", "true");
  // The coworker skills follow from the dataset, so there is nothing to select before one is chosen.
  expect(
    screen.queryByRole("button", { name: "Select coworker skills" }),
  ).toBeNull();
  expect(screen.queryByText("Coworker skills")).toBeNull();
  expect(screen.getByRole("link", { name: "Cancel" })).toHaveAttribute(
    "href",
    "/datasets",
  );
});

it("offers legacy evaluation methods locally with associated readiness guidance", async () => {
  const user = userEvent.setup();
  renderForm();
  const select = screen.getByRole("combobox", { name: "Evaluation metrics" });
  expect(select).toHaveTextContent("Select an evaluation method");
  expect(select).toHaveAccessibleDescription(
    "Pass criteria per coworker skill: routing ≥ 80% · correctness ≥ 80% · hallucination < 20%",
  );
  await user.click(select);
  expect(
    screen.queryByRole("option", { name: /Full Quality/ }),
  ).not.toBeInTheDocument();
  await user.click(
    screen.getByRole("option", {
      name: "Routing accuracy, answer correctness, and hallucination",
    }),
  );
  expect(select).toHaveTextContent(
    "Routing accuracy, answer correctness, and hallucination",
  );
  await user.click(select);
  await user.click(screen.getByRole("option", { name: "Human in the loop" }));
  expect(select).toHaveAccessibleDescription(
    "Pass criteria per coworker skill: routing ≥ 80% · correctness ≥ 80% · hallucination < 20% Dataset examples need a followup_message column in metadata for the 2-turn follow-up.",
  );
  expect(
    screen.getByRole("button", { name: "Start the experiment" }),
  ).toHaveAttribute("aria-disabled", "true");
});

it("keeps Full Quality out of this workflow for Super Admins too", async () => {
  mockIsSuperAdmin = true;
  renderForm();
  const select = screen.getByRole("combobox", { name: "Evaluation metrics" });
  await userEvent.click(select);
  expect(
    screen.queryByRole("option", { name: /Full Quality/ }),
  ).not.toBeInTheDocument();
  await userEvent.keyboard("{Escape}");
  expect(
    screen.getByRole("button", { name: "Start the experiment" }),
  ).toHaveAttribute("aria-disabled", "true");
});

it("supports keyboard selection and Escape returning focus to the combobox", async () => {
  const user = userEvent.setup();
  renderForm();
  const select = screen.getByRole("combobox", { name: "Evaluation metrics" });
  act(() => select.focus());
  await user.keyboard("{ArrowDown}");
  expect(screen.getByRole("listbox")).toBeVisible();
  await user.keyboard("{ArrowDown}{Enter}");
  expect(select).toHaveTextContent(
    "Routing accuracy, answer correctness, and hallucination",
  );
  await user.keyboard("{ArrowDown}{Escape}");
  expect(select).toHaveFocus();
});
