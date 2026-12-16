import { fireEvent, render, screen } from "@testing-library/react";
import { OdysseyProvider, Button } from "@okta/odyssey-react-mui";
import { DetailPageTemplate } from "./DetailPageTemplate";
const mockPush = jest.fn();
jest.mock("next/navigation", () => ({
  usePathname: () => "/details/diagnostics",
  useRouter: () => ({ push: mockPush }),
  useSearchParams: () => new URLSearchParams("filter=mine"),
}));

const tabs = [
  { id: "diagnostics", label: "Diagnostics", content: <p>Diagnostic data</p> },
  { id: "questions", label: "Questions", content: <p>Question data</p> },
];

it("shows one loading announcement, retains the back link and reveals data when ready", () => {
  const view = (isLoading: boolean) => (
    <OdysseyProvider>
      <DetailPageTemplate
        title="Dataset"
        isLoading={isLoading}
        loadingLabel="Loading dataset"
        backLink={{ href: "/datasets", label: "Back to datasets" }}
        tabs={tabs}
        tabsLabel="Views"
        activeTabId="diagnostics"
        onTabChange={jest.fn()}
        primaryAction={
          <Button
            label="Edit"
            variant="primary"
          />
        }
      />
    </OdysseyProvider>
  );
  const { rerender } = render(view(true));
  expect(screen.getAllByRole("status")).toHaveLength(1);
  expect(
    screen.getByRole("status", { name: "Loading dataset" }),
  ).toBeInTheDocument();
  expect(
    screen.getByRole("region", { name: "Loading dataset" }),
  ).toHaveAttribute("aria-busy", "true");
  expect(screen.getByRole("link", { name: "Back to datasets" })).toBeVisible();
  expect(screen.queryByRole("tablist")).not.toBeInTheDocument();
  expect(
    screen.queryByRole("button", { name: "Edit" }),
  ).not.toBeInTheDocument();
  expect(screen.queryByText("Diagnostic data")).not.toBeInTheDocument();
  rerender(view(false));
  expect(screen.queryByRole("status")).not.toBeInTheDocument();
  expect(screen.getByRole("region", { name: "Dataset" })).toHaveAttribute(
    "aria-busy",
    "false",
  );
  expect(screen.getByText("Diagnostic data")).toBeVisible();
});

it("accepts a feature-specific skeleton without mounting page content or footer", () => {
  render(
    <OdysseyProvider>
      <DetailPageTemplate
        title="Details"
        isLoading
        loadingContent={<div>Custom skeleton</div>}
        footer={<button>Save</button>}
      >
        Loaded content
      </DetailPageTemplate>
    </OdysseyProvider>,
  );
  expect(
    screen.getByText("Custom skeleton").closest('[aria-hidden="true"]'),
  ).not.toBeNull();
  expect(screen.queryByText("Loaded content")).not.toBeInTheDocument();
  expect(
    screen.queryByRole("button", { name: "Save" }),
  ).not.toBeInTheDocument();
});

it("renders secondary before primary and supports controlled accessible tabs", () => {
  const change = jest.fn();
  render(
    <OdysseyProvider>
      <DetailPageTemplate
        title="Experiment"
        metadata="6 agents"
        primaryAction={
          <Button
            label="Rerun"
            variant="primary"
          />
        }
        secondaryAction={
          <Button
            label="Export"
            variant="secondary"
          />
        }
        tabs={tabs}
        tabsLabel="Experiment views"
        activeTabId="diagnostics"
        onTabChange={change}
      />
    </OdysseyProvider>,
  );
  expect(
    screen.getAllByRole("button").map((button) => button.textContent),
  ).toEqual(["Export", "Rerun"]);
  expect(screen.getByText("6 agents")).toBeVisible();
  expect(
    screen.getByRole("tablist", { name: "Experiment views" }),
  ).toBeVisible();
  expect(
    screen.getByRole("tabpanel", { name: "Diagnostics" }),
  ).toHaveTextContent("Diagnostic data");
  fireEvent.click(screen.getByRole("tab", { name: "Questions" }));
  expect(change).toHaveBeenCalledWith("questions");
});

it("supports path tabs and preserves query parameters", () => {
  render(
    <OdysseyProvider>
      <DetailPageTemplate
        title="Experiment"
        tabs={tabs}
        tabsLabel="Views"
        tabBasePath="/details"
        contentVariant="unframed"
      />
    </OdysseyProvider>,
  );
  fireEvent.click(screen.getByRole("tab", { name: "Questions" }));
  expect(mockPush).toHaveBeenCalledWith("/details/questions?filter=mine", {
    scroll: false,
  });
});

it("renders accessible header, navigation, content and action slots", () => {
  render(
    <OdysseyProvider>
      <DetailPageTemplate
        title="Resource details"
        description={<span>Resource description</span>}
        backLink={{ href: "/resources", label: "Back to resources" }}
        headerActions={
          <Button
            label="Edit"
            variant="secondary"
          />
        }
        notice={<div role="status">Saved</div>}
        footer={
          <Button
            label="Save"
            variant="primary"
            isDisabled
          />
        }
      >
        <p>Resource content</p>
      </DetailPageTemplate>
    </OdysseyProvider>,
  );
  expect(
    screen.getByRole("heading", { level: 1, name: "Resource details" }),
  ).toBeVisible();
  expect(
    screen.getByRole("region", { name: "Resource details" }),
  ).toBeVisible();
  expect(
    screen.getByRole("link", { name: "Back to resources" }),
  ).toHaveAttribute("href", "/resources");
  expect(screen.getByText("Resource description")).toBeVisible();
  expect(screen.getByText("Resource content")).toBeVisible();
  expect(screen.getByRole("status")).toHaveTextContent("Saved");
  expect(screen.getByRole("button", { name: "Edit" })).toBeVisible();
  expect(screen.getByRole("button", { name: "Save" })).toHaveAttribute(
    "aria-disabled",
    "true",
  );
});

it("omits optional navigation and footer", () => {
  const { container } = render(
    <OdysseyProvider>
      <DetailPageTemplate title="Details">Content</DetailPageTemplate>
    </OdysseyProvider>,
  );
  expect(screen.queryByRole("link")).not.toBeInTheDocument();
  expect(container.querySelector("footer")).toBeNull();
});

it("renders a level-three title when requested", () => {
  render(
    <OdysseyProvider>
      <DetailPageTemplate
        title="New experiment"
        titleHeadingLevel={3}
      >
        Content
      </DetailPageTemplate>
    </OdysseyProvider>,
  );
  expect(
    screen.getByRole("heading", { level: 3, name: "New experiment" }),
  ).toBeVisible();
  expect(screen.getByRole("region", { name: "New experiment" })).toBeVisible();
});
