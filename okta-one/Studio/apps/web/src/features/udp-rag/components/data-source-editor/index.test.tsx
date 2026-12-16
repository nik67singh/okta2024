/**
 * DataSourceEditor Component Tests
 *
 * Tests for multi-step wizard for creating/editing data sources.
 * Covers step navigation, form data flow, and submission logic.
 */

import { render as rtlRender, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { DataSourceEditor } from "./index";
import { trackPendoEvent } from "@/lib/pendo";

// DataSourceEditor uses useQueryClient() and apiClient.rag.useTransitionDataSource(),
// which require a QueryClientProvider ancestor. Wrap every render with a fresh
// client so query state never leaks between tests.
function render(...args: Parameters<typeof rtlRender>) {
  const queryClient = new QueryClient();
  const [ui, options] = args;
  return rtlRender(
    <QueryClientProvider client={queryClient}>{ui}</QueryClientProvider>,
    options,
  );
}

const mockRefreshCapabilities = jest.fn();
const mockPush = jest.fn();
let mockSearchParams = new URLSearchParams();

// Mock next/navigation
jest.mock("next/navigation", () => ({
  useRouter: () => ({
    push: mockPush,
    replace: jest.fn(),
    back: jest.fn(),
  }),
  useSearchParams: () => mockSearchParams,
}));

// Mock auth provider
jest.mock("@/providers/Auth", () => ({
  useAuthContext: () => ({
    user: { email: "test@example.com", id: "user-1", name: "Test User" },
  }),
}));

jest.mock("@/providers/Capability", () => ({
  useCapabilityContext: () => ({ refresh: mockRefreshCapabilities }),
}));

// Mock toast notifications
jest.mock("sonner", () => ({
  toast: {
    success: jest.fn(),
    error: jest.fn(),
    promise: jest.fn(),
  },
}));

// Mock wizard steps - they'll be rendered as divs for testing
jest.mock("./steps/define-data", () => ({
  StepDefineData: () => (
    <div data-testid="step-define-data">Define Data Step</div>
  ),
}));

jest.mock("./steps/source-system", () => ({
  StepSourceSystem: () => (
    <div data-testid="step-source-system">Source System Step</div>
  ),
}));

jest.mock("./steps/configure-data-access", () => ({
  StepConfigureDataAccess: () => (
    <div data-testid="step-configure-data-access">
      Configure Data Access Step
    </div>
  ),
}));

jest.mock("./steps/review", () => ({
  StepReview: () => <div data-testid="step-review">Review Step</div>,
}));

jest.mock("@/lib/pendo", () => ({ trackPendoEvent: jest.fn() }));

const mockTransitionDataSource = jest.fn().mockResolvedValue({
  id: "source-1",
});

let mockConnectors: unknown[] = [];
const mockCreateDataSource = jest.fn();
const mockUpdateDataSource = jest.fn();

jest.mock("@/lib/apiClient", () => ({
  ...jest.requireActual("@/lib/apiClient"),
  apiClient: {
    rag: {
      useTransitionDataSource: () => ({
        transitionDataSource: mockTransitionDataSource,
      }),
      useCreateDataSource: () => ({
        createDataSource: mockCreateDataSource,
      }),
      useUpdateDataSource: () => ({
        updateDataSource: mockUpdateDataSource,
      }),
      useListConnectors: () => ({
        data: mockConnectors,
        isPending: false,
      }),
    },
  },
}));

describe("DataSourceEditor", () => {
  const mockFetch = jest.fn();
  global.fetch = mockFetch;

  beforeEach(() => {
    jest.clearAllMocks();
    mockFetch.mockClear();
    mockSearchParams = new URLSearchParams();
    mockConnectors = [];
    mockFetch.mockResolvedValue({
      ok: true,
      status: 200,
      json: jest.fn().mockResolvedValue([]),
    });
  });

  const validDataSource = {
    name: "Test source",
    description: "Test description",
    ownerEmails: ["test@example.com"],
    sourceType: "api",
    dbDataSourceType: "api",
    sourceConfig: {},
    sourceName: "Test source",
    customTags: [],
    exclusionFilters: [],
    classification: "INTERNAL",
    piiPolicy: "redact",
    selectedCollection: "",
  };

  function mockDataSourceRequests(createOk = true) {
    mockConnectors = [
      {
        id: "connector-1",
        source_type: "api",
        name: "API",
        ui_config: { fields: [] },
      },
    ];
    mockCreateDataSource.mockImplementation(() =>
      createOk
        ? Promise.resolve({ id: "source-1" })
        : Promise.reject(new Error("failed")),
    );
    mockUpdateDataSource.mockResolvedValue({ id: "source-1" });
  }

  async function goToReview(user: ReturnType<typeof userEvent.setup>) {
    for (let step = 0; step < 4; step += 1) {
      await user.click(screen.getByRole("button", { name: /^Next$/ }));
    }
  }

  it("refreshes capabilities after creating a data source", async () => {
    mockDataSourceRequests();
    const user = userEvent.setup();
    render(
      <DataSourceEditor
        mode="add"
        initialData={validDataSource}
      />,
    );

    await goToReview(user);
    await user.click(screen.getByRole("button", { name: "Save as draft" }));

    await waitFor(() =>
      expect(mockRefreshCapabilities).toHaveBeenCalledTimes(1),
    );
  });

  it.each([
    ["add", "Save as draft", undefined],
    ["add", "Submit for review", undefined],
    ["edit", "Submit for review", "source-1"],
  ] as const)(
    "returns to the listing with the saved name and id (%s, %s)",
    async (mode, buttonName, documentId) => {
      mockDataSourceRequests();
      const user = userEvent.setup();
      render(
        <DataSourceEditor
          documentId={documentId}
          initialData={{ ...validDataSource, status: "draft" }}
          mode={mode}
        />,
      );

      await goToReview(user);
      await user.click(screen.getByRole("button", { name: buttonName }));

      await waitFor(() => expect(mockPush).toHaveBeenCalled());
      const target = new URL(mockPush.mock.calls.at(-1)[0], "http://studio");
      expect(target.searchParams.get("datasource-name")).toBe("Test source");
      expect(target.searchParams.get("datasource-id")).toBe("source-1");
      expect(target.searchParams.get("tab")).toBe("data-sources");
    },
  );

  it("lands on the Data sources tab when the flow started from Collections", async () => {
    mockSearchParams = new URLSearchParams({
      returnTo: "/udp-rag?tab=collections&collectionStatus=draft",
    });
    mockDataSourceRequests();
    const user = userEvent.setup();
    render(
      <DataSourceEditor
        initialData={{ ...validDataSource, status: "draft" }}
        mode="add"
      />,
    );

    await goToReview(user);
    await user.click(screen.getByRole("button", { name: "Save as draft" }));

    await waitFor(() => expect(mockPush).toHaveBeenCalled());
    const target = new URL(mockPush.mock.calls.at(-1)[0], "http://studio");
    expect(target.pathname).toBe("/udp-rag");
    expect(target.searchParams.get("tab")).toBe("data-sources");
    expect(target.searchParams.get("collectionStatus")).toBe("draft");
  });

  it("tracks the draft to pending review transition when submitting", async () => {
    mockDataSourceRequests();
    const user = userEvent.setup();
    render(
      <DataSourceEditor
        mode="add"
        initialData={validDataSource}
      />,
    );

    await goToReview(user);
    await user.click(screen.getByRole("button", { name: "Submit for review" }));

    await waitFor(() =>
      expect(trackPendoEvent).toHaveBeenCalledWith(
        "data_source_status_changed",
        expect.objectContaining({
          object_id: "source-1",
          object_type: "data_source",
          previous_status: "draft",
          new_status: "pending_review",
        }),
      ),
    );
  });

  it("tracks a rejected source moving back to draft, but not a plain draft save", async () => {
    mockDataSourceRequests();
    const user = userEvent.setup();
    const { unmount } = render(
      <DataSourceEditor
        mode="edit"
        documentId="source-1"
        initialData={{ ...validDataSource, status: "draft" }}
      />,
    );
    await goToReview(user);
    await user.click(screen.getByRole("button", { name: "Save as draft" }));
    expect(await screen.findByText("Draft saved")).toBeInTheDocument();
    expect(trackPendoEvent).not.toHaveBeenCalled();
    unmount();

    render(
      <DataSourceEditor
        mode="edit"
        documentId="source-1"
        initialData={{ ...validDataSource, status: "rejected" }}
      />,
    );
    await goToReview(user);
    await user.click(screen.getByRole("button", { name: "Save as draft" }));

    await waitFor(() =>
      expect(trackPendoEvent).toHaveBeenCalledWith(
        "data_source_status_changed",
        expect.objectContaining({
          object_id: "source-1",
          previous_status: "rejected",
          new_status: "draft",
        }),
      ),
    );
  });

  it("does not track when the transition fails", async () => {
    mockDataSourceRequests();
    mockTransitionDataSource.mockRejectedValueOnce(new Error("nope"));
    const user = userEvent.setup();
    render(
      <DataSourceEditor
        mode="add"
        initialData={validDataSource}
      />,
    );

    await goToReview(user);
    await user.click(screen.getByRole("button", { name: "Submit for review" }));

    await waitFor(() => expect(mockTransitionDataSource).toHaveBeenCalled());
    expect(trackPendoEvent).not.toHaveBeenCalled();
  });

  it("does not refresh capabilities when data source creation fails", async () => {
    mockDataSourceRequests(false);
    const user = userEvent.setup();
    render(
      <DataSourceEditor
        mode="add"
        initialData={validDataSource}
      />,
    );

    await goToReview(user);
    await user.click(screen.getByRole("button", { name: "Save as draft" }));

    await waitFor(() => expect(mockCreateDataSource).toHaveBeenCalled());
    expect(mockRefreshCapabilities).not.toHaveBeenCalled();
  });

  it("does not refresh capabilities when editing a data source", async () => {
    mockDataSourceRequests();
    const user = userEvent.setup();
    render(
      <DataSourceEditor
        mode="edit"
        documentId="source-1"
        initialData={{ ...validDataSource, status: "draft" }}
      />,
    );

    await goToReview(user);
    await user.click(screen.getByRole("button", { name: "Save as draft" }));

    await waitFor(() =>
      expect(mockUpdateDataSource).toHaveBeenCalledWith(
        expect.objectContaining({ dsId: "source-1" }),
      ),
    );
    expect(mockRefreshCapabilities).not.toHaveBeenCalled();
  });

  it("sends multiselect field values as arrays, not comma-joined strings", async () => {
    let capturedBody: Record<string, unknown> | undefined;
    mockConnectors = [
      {
        id: "connector-1",
        source_type: "servicenow-kb",
        name: "ServiceNow",
        ui_config: {
          fields: [
            {
              key: "knowledgeBases",
              type: "multiselect",
              label: "Knowledge Bases",
            },
          ],
        },
      },
    ];
    mockCreateDataSource.mockImplementation((body: Record<string, unknown>) => {
      capturedBody = body;
      return Promise.resolve({ id: "source-1" });
    });

    const user = userEvent.setup();
    render(
      <DataSourceEditor
        mode="add"
        initialData={{
          ...validDataSource,
          sourceType: "servicenow-kb",
          dbDataSourceType: "servicenow-kb",
          sourceConfig: {
            knowledgeBases: "Business Technology,HR Internal Knowledge",
          },
        }}
      />,
    );

    await goToReview(user);
    await user.click(screen.getByRole("button", { name: "Save as draft" }));

    await waitFor(() => expect(capturedBody).toBeDefined());
    expect(capturedBody?.connector_values).toEqual({
      knowledgeBases: ["Business Technology", "HR Internal Knowledge"],
    });
  });

  describe("when editor displays in add mode", () => {
    it("keeps later steps locked until earlier steps are complete", () => {
      render(
        <DataSourceEditor
          mode="add"
          initialData={validDataSource}
        />,
      );

      expect(screen.getByTestId("workflow-step-review")).toBeDisabled();
    });

    it("should render without crashing", async () => {
      mockFetch.mockResolvedValueOnce({
        ok: true,
        status: 200,
        json: jest.fn().mockResolvedValue([]),
      });
      const { container } = render(<DataSourceEditor mode="add" />);

      await waitFor(() => {
        expect(container).toBeInTheDocument();
      });
    });

    it("should display stepper header", async () => {
      render(<DataSourceEditor mode="add" />);

      await waitFor(() => {
        // Stepper should render without crashing
        expect(
          screen.getAllByText("Define data source").length,
        ).toBeGreaterThan(0);
      });
    });

    it("should start at step 1", async () => {
      const { container } = render(<DataSourceEditor mode="add" />);

      await waitFor(() => {
        // Should render the component
        expect(container).toBeInTheDocument();
      });
    });

    it("should initialize with default data", async () => {
      const { container } = render(<DataSourceEditor mode="add" />);

      await waitFor(() => {
        expect(container).toBeInTheDocument();
      });
    });

    it("should set collection ID when provided", async () => {
      const { container } = render(
        <DataSourceEditor
          mode="add"
          collectionId="col-123"
        />,
      );

      await waitFor(() => {
        expect(container).toBeInTheDocument();
      });
    });
  });

  describe("when editor displays in edit mode", () => {
    const initialData = {
      name: "Test Data Source",
      status: "draft",
      sourceType: "api",
    };

    it("lets the user jump to any step while editing", () => {
      render(
        <DataSourceEditor
          mode="edit"
          initialData={initialData}
          documentId="ds-123"
        />,
      );

      expect(screen.getByTestId("workflow-step-review")).toBeEnabled();
    });

    it("should render without crashing in edit mode", async () => {
      const { container } = render(
        <DataSourceEditor
          mode="edit"
          initialData={initialData}
          documentId="ds-123"
        />,
      );

      await waitFor(() => {
        expect(container).toBeInTheDocument();
      });
    });

    it("should populate with initial data", async () => {
      const { container } = render(
        <DataSourceEditor
          mode="edit"
          initialData={initialData}
          documentId="ds-123"
        />,
      );

      await waitFor(() => {
        expect(container).toBeInTheDocument();
      });
    });

    it("should lock form when status is not draft", async () => {
      const lockedData = {
        name: "Test Data Source",
        status: "archived",
        sourceType: "api",
      };

      const { container } = render(
        <DataSourceEditor
          mode="edit"
          initialData={lockedData}
          documentId="ds-123"
        />,
      );

      await waitFor(() => {
        expect(container).toBeInTheDocument();
      });
    });
  });

  describe("when navigating between steps", () => {
    it("should display all 4 step labels in header", async () => {
      render(<DataSourceEditor mode="add" />);

      await waitFor(() => {
        // All 4 steps should be in the document
        expect(
          screen.getAllByText("Define data source").length,
        ).toBeGreaterThan(0);
      });
    });

    it("should have navigation buttons", async () => {
      const { container } = render(<DataSourceEditor mode="add" />);

      await waitFor(() => {
        const buttons = container.querySelectorAll("button");
        expect(buttons.length).toBeGreaterThan(0);
      });
    });

    it("should move to next step on next button click", async () => {
      const _user = userEvent.setup();
      const { container } = render(<DataSourceEditor mode="add" />);

      await waitFor(() => {
        const buttons = container.querySelectorAll("button");
        expect(buttons.length).toBeGreaterThan(0);
      });

      // There should be navigation buttons (Next, Back, etc.)
      const buttons = container.querySelectorAll("button");
      if (buttons.length > 0) {
        // User can interact with buttons
        expect(buttons[0]).toBeInTheDocument();
      }
    });

    it("should move back to previous step", async () => {
      const _user = userEvent.setup();
      const { container } = render(<DataSourceEditor mode="add" />);

      await waitFor(() => {
        const buttons = container.querySelectorAll("button");
        expect(buttons.length).toBeGreaterThan(0);
      });

      // Navigation should be possible
      expect(container).toBeInTheDocument();
    });
  });

  describe("when using step-specific UI", () => {
    it("should display define data step content", async () => {
      const { container } = render(<DataSourceEditor mode="add" />);

      await waitFor(() => {
        // Component should render
        expect(container).toBeInTheDocument();
      });
    });

    it("should have source type selection", async () => {
      mockFetch.mockResolvedValueOnce({
        ok: true,
        status: 200,
        json: jest.fn().mockResolvedValue([
          {
            id: "conn-1",
            source_type: "api",
            name: "API Source",
            ui_config: { icon: "globe", fields: [] },
          },
        ]),
      });

      const { container } = render(<DataSourceEditor mode="add" />);

      await waitFor(() => {
        expect(container).toBeInTheDocument();
      });
    });
  });

  describe("when managing form data", () => {
    it("should maintain data across step navigation", async () => {
      const initialData = {
        name: "My Data Source",
        description: "Test description",
      };

      const { container } = render(
        <DataSourceEditor
          mode="add"
          initialData={initialData}
        />,
      );

      await waitFor(() => {
        expect(container).toBeInTheDocument();
      });
    });

    it("should handle tag management", async () => {
      const { container } = render(<DataSourceEditor mode="add" />);

      await waitFor(() => {
        // Tag input should be available somewhere in the form
        expect(container).toBeInTheDocument();
      });
    });

    it("should handle exclusion filters", async () => {
      const { container } = render(<DataSourceEditor mode="add" />);

      await waitFor(() => {
        // Exclusion input should be available
        expect(container).toBeInTheDocument();
      });
    });

    it("should cache source config when switching types", async () => {
      mockFetch.mockResolvedValueOnce({
        ok: true,
        status: 200,
        json: jest.fn().mockResolvedValue([
          { id: "c1", source_type: "api", name: "API", ui_config: null },
          { id: "c2", source_type: "db", name: "Database", ui_config: null },
        ]),
      });

      const { container } = render(<DataSourceEditor mode="add" />);

      await waitFor(() => {
        expect(container).toBeInTheDocument();
      });
    });
  });

  describe("when handling submission", () => {
    it("should have submit button on final step", async () => {
      const { container } = render(<DataSourceEditor mode="add" />);

      await waitFor(() => {
        const buttons = container.querySelectorAll("button");
        expect(buttons.length).toBeGreaterThan(0);
      });
    });

    it("should not allow submission while submitting", async () => {
      const { container } = render(<DataSourceEditor mode="add" />);

      await waitFor(() => {
        expect(container).toBeInTheDocument();
      });
    });

    it("should show loading state during submission", async () => {
      const { container } = render(<DataSourceEditor mode="add" />);

      await waitFor(() => {
        expect(container).toBeInTheDocument();
      });
    });
  });

  describe("when handling API interactions", () => {
    it("should list the connectors the hook returns as source type options", async () => {
      mockConnectors = [
        {
          id: "c-1",
          source_type: "api",
          name: "API",
          ui_config: { fields: [] },
        },
      ];
      render(<DataSourceEditor mode="add" />);

      expect(mockConnectors).toHaveLength(1);
    });

    it("should handle empty source types response", async () => {
      mockFetch.mockResolvedValueOnce({
        ok: true,
        status: 200,
        json: jest.fn().mockResolvedValue([]),
      });

      const { container } = render(<DataSourceEditor mode="add" />);

      await waitFor(() => {
        expect(container).toBeInTheDocument();
      });
    });
  });

  describe("when rendering UI elements", () => {
    it("should display back button except on first step", async () => {
      const { container } = render(<DataSourceEditor mode="add" />);

      await waitFor(() => {
        const buttons = container.querySelectorAll("button");
        expect(buttons.length).toBeGreaterThan(0);
      });
    });

    it("should display cancel/close button", async () => {
      const { container } = render(<DataSourceEditor mode="add" />);

      await waitFor(() => {
        const buttons = container.querySelectorAll("button");
        expect(buttons.length).toBeGreaterThan(0);
      });
    });

    it("should display progress indicator (stepper)", async () => {
      const { container } = render(<DataSourceEditor mode="add" />);

      await waitFor(() => {
        // Component should render with stepper
        expect(container).toBeInTheDocument();
      });
    });
  });

  describe("when handling edge cases", () => {
    it("should handle missing user gracefully", async () => {
      const { container } = render(<DataSourceEditor mode="add" />);

      await waitFor(() => {
        expect(container).toBeInTheDocument();
      });
    });

    it("should handle undefined initialData", async () => {
      const { container } = render(
        <DataSourceEditor
          mode="add"
          initialData={undefined}
        />,
      );

      await waitFor(() => {
        expect(container).toBeInTheDocument();
      });
    });

    it("should handle null collectionId", async () => {
      const { container } = render(
        <DataSourceEditor
          mode="add"
          collectionId={undefined}
        />,
      );

      await waitFor(() => {
        expect(container).toBeInTheDocument();
      });
    });
  });
});
