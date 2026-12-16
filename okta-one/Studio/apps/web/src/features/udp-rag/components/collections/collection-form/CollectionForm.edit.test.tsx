import type { ReactElement, ReactNode } from "react";
import { render as rtlRender, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { OdysseyProvider } from "@okta/odyssey-react-mui";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { apiClient } from "@/lib/apiClient";
import { trackPendoEvent } from "@/lib/pendo";
import { CollectionForm } from ".";
import type { CollectionDraft } from "../types";

const mockPush = jest.fn();
const mockUpdateCollection = jest.fn();
const mockTransitionCollection = jest.fn();
const mockCreateCollection = jest.fn();
const mockRefreshCapabilities = jest.fn();

let mockSearchParams = new URLSearchParams();

jest.mock("next/navigation", () => ({
  useRouter: () => ({ push: mockPush }),
  useSearchParams: () => mockSearchParams,
}));

jest.mock("@/providers/Auth", () => ({
  useAuthContext: () => ({ user: { email: "creator@okta.com" } }),
}));

jest.mock("@/lib/pendo", () => ({ trackPendoEvent: jest.fn() }));

jest.mock("@/providers/Capability", () => ({
  useCapabilityContext: () => ({ refresh: mockRefreshCapabilities }),
}));

jest.mock("@/lib/apiClient", () => ({
  apiClient: {
    rag: {
      useListDataSources: jest.fn(),
      useCreateCollection: jest.fn(),
      useTransitionCollection: jest.fn(),
      useUpdateCollection: jest.fn(),
    },
  },
  TransitionStatus: {
    active: "active",
    draft: "draft",
    pending_review: "pending_review",
  },
}));

jest.mock("@/components/common/ownership/DefineOwnershipStep", () => ({
  DefineOwnershipStep: ({
    onOwnersChange,
    owners,
  }: {
    onOwnersChange: (owners: CollectionDraft["owners"]) => void;
    owners: CollectionDraft["owners"];
  }) => (
    <button
      onClick={() =>
        onOwnersChange(
          owners.length
            ? []
            : [{ email: "owner@okta.com", id: "owner-1", name: "Owner" }],
        )
      }
    >
      Toggle owner
    </button>
  ),
}));

jest.mock("../sections", () => ({
  DataSourcesSection: ({
    onSelectionChange,
    selectedDataSourceIds,
  }: {
    onSelectionChange: (ids: string[]) => void;
    selectedDataSourceIds: string[];
  }) => (
    <button
      onClick={() =>
        onSelectionChange(selectedDataSourceIds.length ? [] : ["data-source-1"])
      }
    >
      Toggle data source
    </button>
  ),
  SetupSection: ({
    data,
    onChange,
  }: {
    data: Pick<CollectionDraft, "description" | "name">;
    onChange: (update: Partial<CollectionDraft>) => void;
  }) => (
    <>
      <label>
        Collection Name
        <input
          onChange={(event) => onChange({ name: event.target.value })}
          value={data.name}
        />
      </label>
      <label>
        Description
        <input
          onChange={(event) => onChange({ description: event.target.value })}
          value={data.description}
        />
      </label>
    </>
  ),
}));

const queryClient = new QueryClient();
const invalidateQueries = jest.spyOn(queryClient, "invalidateQueries");

function Wrapper({ children }: { children: ReactNode }) {
  return (
    <QueryClientProvider client={queryClient}>
      <OdysseyProvider>{children}</OdysseyProvider>
    </QueryClientProvider>
  );
}

function render(ui: ReactElement) {
  return rtlRender(ui, { wrapper: Wrapper });
}

const initialData: CollectionDraft & { id: string } = {
  id: "collection-1",
  description: "Existing description",
  name: "HR Collection",
  owners: [
    { email: "owner@okta.com", id: "owner-1", isCreator: true, name: "Owner" },
  ],
  selectedDataSourceIds: [],
};

const initialDataWithSource = {
  ...initialData,
  selectedDataSourceIds: ["data-source-1"],
};

beforeEach(() => {
  invalidateQueries.mockClear();
  mockSearchParams = new URLSearchParams();
  mockPush.mockClear();
  mockUpdateCollection.mockReset();
  mockTransitionCollection.mockReset();
  mockTransitionCollection.mockResolvedValue({ id: "collection-1" });
  mockCreateCollection.mockReset();
  mockRefreshCapabilities.mockClear();
  jest.mocked(trackPendoEvent).mockClear();
  jest.mocked(apiClient.rag.useCreateCollection).mockReturnValue({
    createCollection: mockCreateCollection,
  } as never);
  jest.mocked(apiClient.rag.useUpdateCollection).mockReturnValue({
    updateCollection: mockUpdateCollection,
  } as never);
  jest.mocked(apiClient.rag.useTransitionCollection).mockReturnValue({
    transitionCollection: mockTransitionCollection,
  } as never);
  jest.mocked(apiClient.rag.useListDataSources).mockReturnValue({
    data: [{ id: "data-source-1" }],
    isError: false,
    isLoading: false,
  } as never);
});

it("renders prefilled from initialData", () => {
  render(
    <CollectionForm
      initialData={initialData}
      mode="edit"
    />,
  );

  expect(screen.getByDisplayValue("HR Collection")).toBeInTheDocument();
  expect(screen.getByDisplayValue("Existing description")).toBeInTheDocument();
});

it("saves as draft via PATCH without transitioning", async () => {
  mockUpdateCollection.mockResolvedValue({ id: "collection-1" });
  render(
    <CollectionForm
      initialData={initialData}
      mode="edit"
    />,
  );

  await userEvent.click(screen.getByRole("button", { name: "Save as draft" }));

  await waitFor(() =>
    expect(mockUpdateCollection).toHaveBeenCalledWith({
      collectionId: "collection-1",
      body: expect.objectContaining({
        description: "Existing description",
        name: "HR Collection",
        owners: ["owner@okta.com"],
      }),
    }),
  );
  expect(mockTransitionCollection).not.toHaveBeenCalled();
  await waitFor(() =>
    expect(mockPush).toHaveBeenCalledWith(
      "/udp-rag?tab=collections&collection-name=HR+Collection",
    ),
  );
});

it("keeps Edit collection disabled until a data source is selected, without blocking Save as draft", async () => {
  render(
    <CollectionForm
      initialData={initialData}
      mode="edit"
    />,
  );

  const editCollectionButton = screen.getByRole("button", {
    name: "Edit collection",
  });
  expect(editCollectionButton).toHaveAttribute("aria-disabled", "true");
  expect(
    screen.getByRole("button", { name: "Save as draft" }),
  ).not.toHaveAttribute("aria-disabled", "true");

  await userEvent.click(screen.getByText("Toggle data source"));

  expect(editCollectionButton).not.toHaveAttribute("aria-disabled", "true");
});

it("keeps Edit collection disabled when a selected source is no longer active, without blocking Save as draft", () => {
  jest.mocked(apiClient.rag.useListDataSources).mockReturnValue({
    data: [],
    isError: false,
    isLoading: false,
  } as never);
  render(
    <CollectionForm
      initialData={initialDataWithSource}
      mode="edit"
    />,
  );

  expect(
    screen.getByRole("button", { name: "Edit collection" }),
  ).toHaveAttribute("aria-disabled", "true");
  expect(
    screen.getByRole("button", { name: "Save as draft" }),
  ).not.toHaveAttribute("aria-disabled", "true");
});

it("keeps Edit collection disabled while active sources are loading, without blocking Save as draft", () => {
  jest.mocked(apiClient.rag.useListDataSources).mockReturnValue({
    data: undefined,
    isError: false,
    isLoading: true,
  } as never);
  render(
    <CollectionForm
      initialData={initialDataWithSource}
      mode="edit"
    />,
  );

  expect(
    screen.getByRole("button", { name: "Edit collection" }),
  ).toHaveAttribute("aria-disabled", "true");
  expect(
    screen.getByRole("button", { name: "Save as draft" }),
  ).not.toHaveAttribute("aria-disabled", "true");
});

it("keeps Edit collection disabled when active sources fail to load, without blocking Save as draft", () => {
  jest.mocked(apiClient.rag.useListDataSources).mockReturnValue({
    data: undefined,
    isError: true,
    isLoading: false,
  } as never);
  render(
    <CollectionForm
      initialData={initialDataWithSource}
      mode="edit"
    />,
  );

  expect(
    screen.getByRole("button", { name: "Edit collection" }),
  ).toHaveAttribute("aria-disabled", "true");
  expect(
    screen.getByRole("button", { name: "Save as draft" }),
  ).not.toHaveAttribute("aria-disabled", "true");
});

it("submits for review via PATCH then transition", async () => {
  mockUpdateCollection.mockResolvedValue({ id: "collection-1" });
  render(
    <CollectionForm
      initialData={initialDataWithSource}
      mode="edit"
    />,
  );

  await userEvent.click(
    screen.getByRole("button", { name: "Edit collection" }),
  );

  await waitFor(() =>
    expect(mockTransitionCollection).toHaveBeenCalledWith({
      collectionId: "collection-1",
      body: { status: "pending_review" },
    }),
  );
  await waitFor(() => expect(mockPush).toHaveBeenCalled());
});

it("tracks the status the server settles on when submitting an edit", async () => {
  // An edit starts from a draft too, and the transition walks it to active.
  mockUpdateCollection.mockResolvedValue({ id: "collection-1" });
  mockTransitionCollection.mockResolvedValue({
    id: "collection-1",
    status: "active",
  });
  render(
    <CollectionForm
      initialData={initialDataWithSource}
      mode="edit"
    />,
  );

  await userEvent.click(
    screen.getByRole("button", { name: "Edit collection" }),
  );

  await waitFor(() =>
    expect(trackPendoEvent).toHaveBeenCalledWith(
      "data_collection_status_changed",
      expect.objectContaining({
        object_id: "collection-1",
        object_type: "data_collection",
        previous_status: "draft",
        new_status: "active",
      }),
    ),
  );
  expect(trackPendoEvent).toHaveBeenCalledTimes(1);
});

it("does not track when the transition fails", async () => {
  mockUpdateCollection.mockResolvedValue({ id: "collection-1" });
  mockTransitionCollection.mockRejectedValue({
    status: 409,
    detail: "Conflict: linked data source is not active",
  });
  render(
    <CollectionForm
      initialData={initialDataWithSource}
      mode="edit"
    />,
  );

  await userEvent.click(
    screen.getByRole("button", { name: "Edit collection" }),
  );

  expect(await screen.findByRole("alert")).toBeInTheDocument();
  expect(trackPendoEvent).not.toHaveBeenCalled();
});

it("does not track a plain draft save", async () => {
  mockUpdateCollection.mockResolvedValue({ id: "collection-1" });
  render(
    <CollectionForm
      initialData={initialDataWithSource}
      mode="edit"
    />,
  );

  await userEvent.click(screen.getByRole("button", { name: "Save as draft" }));

  await waitFor(() => expect(mockPush).toHaveBeenCalled());
  expect(trackPendoEvent).not.toHaveBeenCalled();
});

it("shows an error and does not navigate when the transition fails after a successful save", async () => {
  mockUpdateCollection.mockResolvedValue({ id: "collection-1" });
  mockTransitionCollection.mockRejectedValue({
    status: 409,
    detail: "Conflict: linked data source is not active",
  });
  render(
    <CollectionForm
      initialData={initialDataWithSource}
      mode="edit"
    />,
  );

  await userEvent.click(
    screen.getByRole("button", { name: "Edit collection" }),
  );

  expect(await screen.findByRole("alert")).toHaveTextContent(
    "Conflict: linked data source is not active",
  );
  expect(mockPush).not.toHaveBeenCalled();
});

it("does not refresh capabilities when the save fails", async () => {
  mockUpdateCollection.mockRejectedValue(new Error("Network error"));
  render(
    <CollectionForm
      initialData={initialData}
      mode="edit"
    />,
  );

  await userEvent.click(screen.getByRole("button", { name: "Save as draft" }));

  expect(await screen.findByRole("alert")).toBeInTheDocument();
  expect(mockRefreshCapabilities).not.toHaveBeenCalled();
});

it("shows an error and does not navigate when the save fails", async () => {
  mockUpdateCollection.mockRejectedValue(new Error("Network error"));
  render(
    <CollectionForm
      initialData={initialData}
      mode="edit"
    />,
  );

  await userEvent.click(screen.getByRole("button", { name: "Save as draft" }));

  expect(await screen.findByRole("alert")).toHaveTextContent("Network error");
  expect(mockPush).not.toHaveBeenCalled();
});

it("returns to the dashboard URL carried in returnTo, keeping its filters", async () => {
  mockSearchParams = new URLSearchParams({
    returnTo: "/udp-rag?tab=collections&status=draft",
  });
  mockUpdateCollection.mockResolvedValue({ id: "collection-1" });
  render(
    <CollectionForm
      initialData={initialData}
      mode="edit"
    />,
  );

  await userEvent.click(screen.getByRole("button", { name: "Save as draft" }));

  await waitFor(() =>
    expect(mockPush).toHaveBeenCalledWith(
      "/udp-rag?tab=collections&status=draft&collection-name=HR+Collection",
    ),
  );
});

it.each(["Save as draft", "Edit collection"])(
  "%s invalidates the RAG queries before navigating, so reopening Edit loads the saved data",
  async (buttonName) => {
    mockUpdateCollection.mockResolvedValue({ id: "collection-1" });
    render(
      <CollectionForm
        initialData={initialDataWithSource}
        mode="edit"
      />,
    );

    await userEvent.click(screen.getByRole("button", { name: buttonName }));

    await waitFor(() => expect(mockPush).toHaveBeenCalled());
    expect(invalidateQueries).toHaveBeenCalledWith({
      queryKey: ["studio", "rag"],
    });
    expect(invalidateQueries.mock.invocationCallOrder[0]).toBeLessThan(
      mockPush.mock.invocationCallOrder[0],
    );
  },
);

it("does not invalidate the RAG queries when the save fails", async () => {
  mockUpdateCollection.mockRejectedValue(new Error("Network error"));
  render(
    <CollectionForm
      initialData={initialData}
      mode="edit"
    />,
  );

  await userEvent.click(screen.getByRole("button", { name: "Save as draft" }));

  await screen.findByRole("alert");
  expect(invalidateQueries).not.toHaveBeenCalled();
});

it("shows the edit copy, updates instead of creating, and refreshes capabilities once", async () => {
  mockUpdateCollection.mockResolvedValue({ id: "collection-1" });
  render(
    <CollectionForm
      initialData={initialDataWithSource}
      mode="edit"
    />,
  );

  expect(
    screen.getByRole("heading", { name: "Edit collection" }),
  ).toBeInTheDocument();
  expect(
    screen.queryByRole("button", { name: "Create collection" }),
  ).not.toBeInTheDocument();

  await userEvent.click(
    screen.getByRole("button", { name: "Edit collection" }),
  );

  await waitFor(() => expect(mockPush).toHaveBeenCalled());
  expect(mockCreateCollection).not.toHaveBeenCalled();
  expect(mockRefreshCapabilities).toHaveBeenCalledTimes(1);
});
