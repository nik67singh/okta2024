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
const mockCreateCollection = jest.fn();
const mockUpdateCollection = jest.fn();
const mockTransitionCollection = jest.fn();
const mockRefreshCapabilities = jest.fn();

let mockSearchParams = new URLSearchParams();

jest.mock("next/navigation", () => ({
  useRouter: () => ({ push: mockPush }),
  useSearchParams: () => mockSearchParams,
}));

jest.mock("@/lib/pendo", () => ({ trackPendoEvent: jest.fn() }));

jest.mock("@/providers/Capability", () => ({
  useCapabilityContext: () => ({ refresh: mockRefreshCapabilities }),
}));

jest.mock("@/lib/apiClient", () => ({
  apiClient: {
    rag: {
      useCreateCollection: jest.fn(),
      useListDataSources: jest.fn(),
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

let mockUserEmail: string | undefined;
let mockAuthLoading = false;
jest.mock("@/providers/Auth", () => ({
  useAuthContext: () => ({
    isLoading: mockAuthLoading,
    user: mockUserEmail ? { email: mockUserEmail } : undefined,
  }),
}));

jest.mock("@/components/common/ownership/DefineOwnershipStep", () => ({
  DefineOwnershipStep: ({
    currentUserEmail,
    onOwnersChange,
    owners,
  }: {
    currentUserEmail?: string;
    onOwnersChange: (owners: CollectionDraft["owners"]) => void;
    owners: CollectionDraft["owners"];
  }) => (
    <>
      <span data-testid="current-user-email">{currentUserEmail ?? ""}</span>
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
    </>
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

// Name, description, and an owner are the full set required to save a draft -
// no data source selection, since the create API accepts an empty
// data_source_ids list.
async function fillDraftFields() {
  await userEvent.type(
    screen.getByLabelText("Collection Name"),
    "nexus-knowledge-base",
  );
  await userEvent.type(
    screen.getByLabelText("Description"),
    "What data does this source contain?",
  );
  await userEvent.click(screen.getByText("Toggle owner"));
}

// Creating a collection additionally requires a selected data source.
async function fillCreateFields() {
  await fillDraftFields();
  await userEvent.click(screen.getByText("Toggle data source"));
}

beforeEach(() => {
  invalidateQueries.mockClear();
  mockSearchParams = new URLSearchParams();
  mockUserEmail = undefined;
  mockAuthLoading = false;
  mockPush.mockClear();
  mockCreateCollection.mockReset();
  mockUpdateCollection.mockReset();
  mockTransitionCollection.mockReset();
  mockTransitionCollection.mockResolvedValue({ id: "collection-1" });
  mockRefreshCapabilities.mockClear();
  jest.mocked(trackPendoEvent).mockClear();
  jest.mocked(apiClient.rag.useUpdateCollection).mockReturnValue({
    updateCollection: mockUpdateCollection,
  } as never);
  jest.mocked(apiClient.rag.useCreateCollection).mockReturnValue({
    createCollection: mockCreateCollection,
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

it("passes the signed-in user's email to the shared ownership step", () => {
  mockUserEmail = "creator@okta.com";
  render(<CollectionForm />);

  expect(screen.getByTestId("current-user-email")).toHaveTextContent(
    "creator@okta.com",
  );
});

it("disables save as draft until name, description, and an owner are set", async () => {
  mockCreateCollection.mockResolvedValue({ id: "collection-1" });
  render(<CollectionForm />);

  const saveDraft = screen.getByRole("button", { name: "Save as draft" });
  expect(saveDraft).toHaveAttribute("aria-disabled", "true");

  await fillDraftFields();

  expect(saveDraft).not.toHaveAttribute("aria-disabled", "true");
});

it("keeps create collection disabled until a data source is also selected", async () => {
  mockCreateCollection.mockResolvedValue({ id: "collection-1" });
  render(<CollectionForm />);

  const create = screen.getByRole("button", { name: "Create collection" });
  expect(create).toHaveAttribute("aria-disabled", "true");

  await fillDraftFields();
  expect(create).toHaveAttribute("aria-disabled", "true");

  await userEvent.click(screen.getByText("Toggle data source"));
  expect(create).not.toHaveAttribute("aria-disabled", "true");
});

it("keeps create collection disabled when a selected source is no longer active, without blocking save as draft", async () => {
  jest.mocked(apiClient.rag.useListDataSources).mockReturnValue({
    data: [],
    isError: false,
    isLoading: false,
  } as never);
  render(<CollectionForm />);

  await fillCreateFields();

  expect(
    screen.getByRole("button", { name: "Create collection" }),
  ).toHaveAttribute("aria-disabled", "true");
  expect(
    screen.getByRole("button", { name: "Save as draft" }),
  ).not.toHaveAttribute("aria-disabled", "true");
});

it("keeps create collection disabled while active sources are loading, without blocking save as draft", async () => {
  jest.mocked(apiClient.rag.useListDataSources).mockReturnValue({
    data: undefined,
    isError: false,
    isLoading: true,
  } as never);
  render(<CollectionForm />);

  await fillCreateFields();

  expect(
    screen.getByRole("button", { name: "Create collection" }),
  ).toHaveAttribute("aria-disabled", "true");
  expect(
    screen.getByRole("button", { name: "Save as draft" }),
  ).not.toHaveAttribute("aria-disabled", "true");
});

it("keeps create collection disabled when active sources fail to load, without blocking save as draft", async () => {
  jest.mocked(apiClient.rag.useListDataSources).mockReturnValue({
    data: undefined,
    isError: true,
    isLoading: false,
  } as never);
  render(<CollectionForm />);

  await fillCreateFields();

  expect(
    screen.getByRole("button", { name: "Create collection" }),
  ).toHaveAttribute("aria-disabled", "true");
  expect(
    screen.getByRole("button", { name: "Save as draft" }),
  ).not.toHaveAttribute("aria-disabled", "true");
});

it("creates the collection, submits it for review, and navigates to the collections tab with the created name", async () => {
  // The create POST always returns status "draft" - Create collection must
  // additionally transition it to pending_review (the backend auto-approves
  // draft -> pending_review -> approved -> active in that one call), or the
  // collection is left as a draft indistinguishable from Save as draft.
  mockCreateCollection.mockResolvedValue({ id: "collection-1" });
  render(<CollectionForm />);
  await fillCreateFields();

  await userEvent.click(
    screen.getByRole("button", { name: "Create collection" }),
  );

  expect(mockCreateCollection).toHaveBeenCalledWith(
    expect.objectContaining({
      description: "What data does this source contain?",
      name: "nexus-knowledge-base",
      data_source_ids: ["data-source-1"],
      owners: ["owner@okta.com"],
    }),
  );
  await waitFor(() =>
    expect(mockTransitionCollection).toHaveBeenCalledWith({
      collectionId: "collection-1",
      body: { status: "pending_review" },
    }),
  );
  expect(mockPush).toHaveBeenCalledWith(
    "/udp-rag?tab=collections&collection-name=nexus-knowledge-base",
  );
});

it("tracks the status the server settles on when creating", async () => {
  // The backend walks a new draft straight through review to active in the one
  // transition request, so the tracked status is the returned one.
  mockCreateCollection.mockResolvedValue({ id: "collection-1" });
  mockTransitionCollection.mockResolvedValue({
    id: "collection-1",
    status: "active",
  });
  render(<CollectionForm />);
  await fillCreateFields();

  await userEvent.click(
    screen.getByRole("button", { name: "Create collection" }),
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

it("tracks pending_review when the transition response carries no status", async () => {
  mockCreateCollection.mockResolvedValue({ id: "collection-1" });
  mockTransitionCollection.mockResolvedValue({ id: "collection-1" });
  render(<CollectionForm />);
  await fillCreateFields();

  await userEvent.click(
    screen.getByRole("button", { name: "Create collection" }),
  );

  await waitFor(() =>
    expect(trackPendoEvent).toHaveBeenCalledWith(
      "data_collection_status_changed",
      expect.objectContaining({ new_status: "pending_review" }),
    ),
  );
});

it("does not track when the transition fails", async () => {
  mockCreateCollection.mockResolvedValue({ id: "collection-1" });
  mockTransitionCollection.mockRejectedValue({
    status: 409,
    detail: "Conflict: linked data source is not active",
  });
  render(<CollectionForm />);
  await fillCreateFields();

  await userEvent.click(
    screen.getByRole("button", { name: "Create collection" }),
  );

  expect(await screen.findByRole("alert")).toBeInTheDocument();
  expect(trackPendoEvent).not.toHaveBeenCalled();
});

it("does not track a plain draft save", async () => {
  mockCreateCollection.mockResolvedValue({ id: "collection-1" });
  render(<CollectionForm />);
  await fillDraftFields();

  await userEvent.click(screen.getByRole("button", { name: "Save as draft" }));

  await waitFor(() => expect(mockPush).toHaveBeenCalled());
  expect(trackPendoEvent).not.toHaveBeenCalled();
});

it("does not transition when saving as draft", async () => {
  mockCreateCollection.mockResolvedValue({ id: "collection-1" });
  render(<CollectionForm />);
  await fillDraftFields();

  await userEvent.click(screen.getByRole("button", { name: "Save as draft" }));

  await waitFor(() => expect(mockPush).toHaveBeenCalled());
  expect(mockTransitionCollection).not.toHaveBeenCalled();
});

it("shows an error and does not navigate when the transition fails after a successful save", async () => {
  // The collection row already exists as a draft by this point - the error
  // must be distinguishable from a failed save, not silently swallowed.
  mockCreateCollection.mockResolvedValue({ id: "collection-1" });
  mockTransitionCollection.mockRejectedValue({
    status: 409,
    detail: "Conflict: linked data source is not active",
  });
  render(<CollectionForm />);
  await fillCreateFields();

  await userEvent.click(
    screen.getByRole("button", { name: "Create collection" }),
  );

  expect(await screen.findByRole("alert")).toHaveTextContent(
    "Conflict: linked data source is not active",
  );
  expect(mockPush).not.toHaveBeenCalled();
});

it("saves as draft without a data source and navigates the same way as create", async () => {
  mockCreateCollection.mockResolvedValue({ id: "collection-1" });
  render(<CollectionForm />);
  await fillDraftFields();

  await userEvent.click(screen.getByRole("button", { name: "Save as draft" }));

  expect(mockCreateCollection).toHaveBeenCalledWith(
    expect.objectContaining({ data_source_ids: [] }),
  );
  expect(mockPush).toHaveBeenCalledWith(
    "/udp-rag?tab=collections&collection-name=nexus-knowledge-base",
  );
});

it("trims leading and trailing whitespace from name and description before saving", async () => {
  mockCreateCollection.mockResolvedValue({ id: "collection-1" });
  render(<CollectionForm />);
  await userEvent.type(screen.getByLabelText("Collection Name"), "  HR  ");
  await userEvent.type(
    screen.getByLabelText("Description"),
    "  Human resources  ",
  );
  await userEvent.click(screen.getByText("Toggle owner"));

  await userEvent.click(screen.getByRole("button", { name: "Save as draft" }));

  expect(mockCreateCollection).toHaveBeenCalledWith(
    expect.objectContaining({ description: "Human resources", name: "HR" }),
  );
  expect(mockPush).toHaveBeenCalledWith(
    "/udp-rag?tab=collections&collection-name=HR",
  );
});

it("shows an error toast and does not navigate when the save fails", async () => {
  mockCreateCollection.mockRejectedValue(new Error("Network error"));
  render(<CollectionForm />);
  await fillCreateFields();

  await userEvent.click(
    screen.getByRole("button", { name: "Create collection" }),
  );

  expect(await screen.findByRole("alert")).toHaveTextContent("Network error");
  expect(mockPush).not.toHaveBeenCalled();
});

it("refreshes capabilities after creating a collection, before navigating away", async () => {
  // The POST grants ownership of the new collection_id, but the cached
  // /api/rbac/access response predates it - without a refresh, the dashboard's
  // owns("udp_data_collection", ...) check and Mine filter would still treat
  // the collection as unowned/uneditable right after creation.
  mockCreateCollection.mockResolvedValue({ id: "collection-1" });
  render(<CollectionForm />);
  await fillCreateFields();

  await userEvent.click(
    screen.getByRole("button", { name: "Create collection" }),
  );

  await waitFor(() => expect(mockPush).toHaveBeenCalled());
  expect(mockRefreshCapabilities).toHaveBeenCalledTimes(1);
  expect(mockRefreshCapabilities.mock.invocationCallOrder[0]).toBeLessThan(
    mockPush.mock.invocationCallOrder[0],
  );
});

it("refreshes capabilities after saving a draft too", async () => {
  mockCreateCollection.mockResolvedValue({ id: "collection-1" });
  render(<CollectionForm />);
  await fillDraftFields();

  await userEvent.click(screen.getByRole("button", { name: "Save as draft" }));

  await waitFor(() => expect(mockRefreshCapabilities).toHaveBeenCalledTimes(1));
});

it("does not refresh capabilities when collection creation fails", async () => {
  mockCreateCollection.mockRejectedValue(new Error("Network error"));
  render(<CollectionForm />);
  await fillCreateFields();

  await userEvent.click(
    screen.getByRole("button", { name: "Create collection" }),
  );

  expect(await screen.findByRole("alert")).toHaveTextContent("Network error");
  expect(mockRefreshCapabilities).not.toHaveBeenCalled();
});

it.each(["Save as draft", "Create collection"])(
  "%s returns to the dashboard URL carried in returnTo, keeping its filters",
  async (buttonName) => {
    mockSearchParams = new URLSearchParams({
      returnTo: "/udp-rag?tab=collections&status=draft",
    });
    mockCreateCollection.mockResolvedValue({ id: "collection-1" });
    render(<CollectionForm />);
    await fillCreateFields();

    await userEvent.click(screen.getByRole("button", { name: buttonName }));

    await waitFor(() =>
      expect(mockPush).toHaveBeenCalledWith(
        "/udp-rag?tab=collections&status=draft&collection-name=nexus-knowledge-base",
      ),
    );
  },
);

it("ignores a returnTo that points outside the dashboard", async () => {
  mockSearchParams = new URLSearchParams({ returnTo: "https://evil.example" });
  mockCreateCollection.mockResolvedValue({ id: "collection-1" });
  render(<CollectionForm />);
  await fillCreateFields();

  await userEvent.click(screen.getByRole("button", { name: "Save as draft" }));

  await waitFor(() =>
    expect(mockPush).toHaveBeenCalledWith(
      "/udp-rag?tab=collections&collection-name=nexus-knowledge-base",
    ),
  );
});

it.each(["Save as draft", "Create collection"])(
  "%s invalidates the RAG queries before navigating, so the list is not served stale",
  async (buttonName) => {
    mockCreateCollection.mockResolvedValue({ id: "collection-1" });
    render(<CollectionForm />);
    await fillCreateFields();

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

it("does not invalidate the RAG queries when the create fails", async () => {
  mockCreateCollection.mockRejectedValue(new Error("Network error"));
  render(<CollectionForm />);
  await fillCreateFields();

  await userEvent.click(
    screen.getByRole("button", { name: "Create collection" }),
  );

  await screen.findByRole("alert");
  expect(invalidateQueries).not.toHaveBeenCalled();
});

it("shows the page loading state, without the footer actions, while the profile loads", () => {
  mockAuthLoading = true;
  render(<CollectionForm />);

  expect(
    screen.getByRole("status", { name: "Loading user profile..." }),
  ).toBeInTheDocument();
  expect(
    screen.queryByRole("button", { name: "Save as draft" }),
  ).not.toBeInTheDocument();
  expect(
    screen.queryByRole("button", { name: "Create collection" }),
  ).not.toBeInTheDocument();
});

it("does not show the loading state once the profile has loaded", () => {
  render(<CollectionForm />);

  expect(
    screen.queryByRole("status", { name: "Loading user profile..." }),
  ).not.toBeInTheDocument();
  expect(
    screen.getByRole("button", { name: "Save as draft" }),
  ).toBeInTheDocument();
});

it("updates the already-created collection when Create is retried after a failed transition", async () => {
  mockCreateCollection.mockResolvedValue({ id: "collection-1" });
  mockUpdateCollection.mockResolvedValue({ id: "collection-1" });
  mockTransitionCollection
    .mockRejectedValueOnce({ status: 409, detail: "Conflict" })
    .mockResolvedValueOnce({ id: "collection-1" });
  render(<CollectionForm />);
  await fillCreateFields();

  await userEvent.click(
    screen.getByRole("button", { name: "Create collection" }),
  );
  await screen.findByRole("alert");
  await userEvent.click(
    screen.getByRole("button", { name: "Create collection" }),
  );

  await waitFor(() => expect(mockPush).toHaveBeenCalled());
  // One collection is created; the retry updates it and transitions it again.
  expect(mockCreateCollection).toHaveBeenCalledTimes(1);
  expect(mockUpdateCollection).toHaveBeenCalledTimes(1);
  expect(mockUpdateCollection).toHaveBeenCalledWith({
    collectionId: "collection-1",
    body: expect.objectContaining({ name: "nexus-knowledge-base" }),
  });
  expect(mockTransitionCollection).toHaveBeenCalledTimes(2);
  expect(mockTransitionCollection).toHaveBeenLastCalledWith({
    collectionId: "collection-1",
    body: { status: "pending_review" },
  });
  expect(mockRefreshCapabilities).toHaveBeenCalledTimes(2);
});

it("updates the already-created collection when Save as draft follows a failed transition", async () => {
  mockCreateCollection.mockResolvedValue({ id: "collection-1" });
  mockUpdateCollection.mockResolvedValue({ id: "collection-1" });
  mockTransitionCollection.mockRejectedValue({
    status: 409,
    detail: "Conflict",
  });
  render(<CollectionForm />);
  await fillCreateFields();

  await userEvent.click(
    screen.getByRole("button", { name: "Create collection" }),
  );
  await screen.findByRole("alert");
  await userEvent.click(screen.getByRole("button", { name: "Save as draft" }));

  await waitFor(() => expect(mockPush).toHaveBeenCalled());
  expect(mockCreateCollection).toHaveBeenCalledTimes(1);
  expect(mockUpdateCollection).toHaveBeenCalledWith(
    expect.objectContaining({ collectionId: "collection-1" }),
  );
});

it("does not remember an id when the first save fails, so a retry creates again", async () => {
  mockCreateCollection
    .mockRejectedValueOnce(new Error("Network error"))
    .mockResolvedValueOnce({ id: "collection-1" });
  render(<CollectionForm />);
  await fillDraftFields();

  await userEvent.click(screen.getByRole("button", { name: "Save as draft" }));
  await screen.findByRole("alert");
  await userEvent.click(screen.getByRole("button", { name: "Save as draft" }));

  await waitFor(() => expect(mockPush).toHaveBeenCalled());
  expect(mockCreateCollection).toHaveBeenCalledTimes(2);
  expect(mockUpdateCollection).not.toHaveBeenCalled();
});
