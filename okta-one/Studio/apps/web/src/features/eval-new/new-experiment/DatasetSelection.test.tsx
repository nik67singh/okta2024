import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { OdysseyProvider } from "@okta/odyssey-react-mui";
import { DatasetSelection } from "./DatasetSelection";

const mockListDatasets = jest.fn();
jest.mock("@/lib/apiClient", () => ({
  apiClient: {
    eval: {
      useListDatasets: (...args: unknown[]) => mockListDatasets(...args),
    },
  },
}));
jest.mock("./DatasetPicker", () => ({
  DatasetPicker: ({
    selected,
    onConfirm,
  }: {
    selected?: { name: string };
    onConfirm: (dataset: { id: string; name: string }) => void;
  }) => (
    <button
      onClick={() => onConfirm({ id: "dataset-1", name: "Evaluation dataset" })}
    >
      {selected ? `Change ${selected.name}` : "Choose dataset"}
    </button>
  ),
}));

it("switches from Select to Update after choosing a dataset in the drawer", async () => {
  const user = userEvent.setup();
  mockListDatasets.mockReturnValue({ data: [], isSuccess: true });
  render(
    <OdysseyProvider>
      <DatasetSelection />
    </OdysseyProvider>,
  );

  const select = screen.getByRole("button", { name: "Select dataset" });
  expect(getComputedStyle(select.parentElement!).display).toBe("flex");
  expect(getComputedStyle(select).marginLeft).not.toBe("auto");
  await user.click(screen.getByRole("button", { name: "Select dataset" }));
  await user.click(screen.getByRole("button", { name: "Choose dataset" }));
  expect(screen.getByRole("textbox", { name: "Dataset" })).toHaveValue(
    "Evaluation dataset",
  );
  await user.click(screen.getByRole("button", { name: "Update dataset" }));
  expect(
    screen.getByRole("button", { name: "Change Evaluation dataset" }),
  ).toBeVisible();
  expect(
    screen.queryByRole("button", { name: "Select dataset" }),
  ).not.toBeInTheDocument();
});

it("allows updating a dataset chosen after a URL dataset could not be found", async () => {
  const user = userEvent.setup();
  mockListDatasets.mockReturnValue({ data: [], isSuccess: true });
  render(
    <OdysseyProvider>
      <DatasetSelection datasetId="missing-dataset" />
    </OdysseyProvider>,
  );

  await user.click(screen.getByRole("button", { name: "Select dataset" }));
  await user.click(screen.getByRole("button", { name: "Choose dataset" }));
  expect(screen.getByRole("button", { name: "Update dataset" })).toBeVisible();
});

it("shows a preselected dataset as read-only without an update action", () => {
  mockListDatasets.mockReturnValue({
    data: [{ id: "dataset-1", name: "Evaluation dataset" }],
    isSuccess: true,
  });
  render(
    <OdysseyProvider>
      <DatasetSelection datasetId="dataset-1" />
    </OdysseyProvider>,
  );

  expect(screen.getByRole("textbox", { name: "Dataset" })).toHaveValue(
    "Evaluation dataset",
  );
  expect(screen.getAllByText("Dataset")).toHaveLength(1);
  const guidance = screen.getByText(
    "Choose the test cases used and selected coworker skills accordingly.",
  );
  const textbox = screen.getByRole("textbox", { name: "Dataset" });
  expect(textbox).toHaveAccessibleDescription(guidance.textContent ?? "");
  expect(screen.getByText("Dataset").compareDocumentPosition(guidance)).toBe(
    Node.DOCUMENT_POSITION_FOLLOWING,
  );
  expect(guidance.compareDocumentPosition(textbox)).toBe(
    Node.DOCUMENT_POSITION_FOLLOWING,
  );
  expect(screen.getByRole("textbox", { name: "Dataset" })).toHaveAttribute(
    "readonly",
  );
  expect(
    screen.queryByRole("button", { name: /update|select dataset/i }),
  ).toBeNull();
});
