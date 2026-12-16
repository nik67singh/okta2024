import { act, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { DataGetDataType } from "@okta/odyssey-react-mui/labs";
import { FeedbackTab } from "./feedback-tab";
import { useCapabilityContext } from "@/providers/Capability";
import { apiClient } from "@/lib/apiClient";
import type { SkillResponse, StudioFeedbackRow } from "@/lib/apiClient";
import type { ObservabilityFilters } from "./observability-filter-model";

type FeedbackTabRow = StudioFeedbackRow & { __rowId?: string };
type TableProps = {
  getData: (params: DataGetDataType) => Promise<FeedbackTabRow[]>;
  tableLayoutOptions?: {
    columns?: Array<{
      accessorKey?: string;
      Cell?: (props: { row: { original: FeedbackTabRow } }) => React.ReactNode;
    }>;
  };
};

const mockTable = jest.fn((_props: TableProps) => null);

jest.mock("@/components/common/listing/organisms/ListingDataViewTable", () => ({
  ListingDataViewTable: (props: TableProps) => mockTable(props),
}));

jest.mock("@/providers/Capability", () => ({
  useCapabilityContext: jest.fn(),
}));

jest.mock("@/lib/apiClient", () => {
  const actual = jest.requireActual("@/lib/apiClient");
  return {
    ...actual,
    apiClient: {
      feedback: {
        list: jest.fn(),
      },
    },
  };
});

const mockUseCapabilityContext = useCapabilityContext as jest.MockedFunction<
  typeof useCapabilityContext
>;
const mockList = apiClient.feedback.list as jest.Mock;

const AGENT: SkillResponse = {
  category_display_name: "Kota",
  created_at: "2026-10-01T00:00:00Z",
  skill_description: "Handles payroll questions",
  skill_id: "skill-1",
  skill_name: "Payroll Expert",
  updated_at: "2026-10-01T00:00:00Z",
};

const BENEFITS_AGENT: SkillResponse = {
  ...AGENT,
  category_display_name: "Dex",
  skill_id: "skill-2",
  skill_name: "Benefits Expert",
};

const FILTERS: ObservabilityFilters = {
  endDate: "2026-10-10",
  selectedAgentIds: [AGENT.skill_id],
  startDate: "2026-10-01",
  timeZone: "UTC",
};

function row(overrides: Partial<StudioFeedbackRow> = {}): StudioFeedbackRow {
  return {
    answer: "You have 10 days remaining.",
    channel: "studio",
    correct_skill_name: null,
    created_at: "2026-10-05T12:00:00Z",
    feedback_id: "fb-1",
    helpful: true,
    message_id: "msg-1",
    question: "How many PTO days do I have?",
    routed_skill_name: "Payroll Expert",
    run_id: "run-123",
    source_docs: [{ uri: "https://wiki/pto", title: "PTO Policy" }],
    submitted_by_email: "alice@okta.com",
    submitted_by_user_id: "user-1",
    thread_id: "thread-1",
    updated_at: "2026-10-05T12:00:00Z",
    ...overrides,
  };
}

function renderTab(agents: SkillResponse[] = [AGENT]) {
  return render(
    <FeedbackTab
      agents={agents}
      filters={FILTERS}
      isAgentsError={false}
      isAgentsLoading={false}
    />,
  );
}

async function callGetData(
  overrides: Partial<DataGetDataType> = {},
): Promise<FeedbackTabRow[]> {
  const table = () => mockTable.mock.lastCall![0];
  let result: FeedbackTabRow[] = [];
  await act(async () => {
    result = await table().getData({
      page: 1,
      resultsPerPage: 10,
      search: "",
      filters: [],
      sort: [],
      ...overrides,
    });
  });
  return result;
}

beforeEach(() => {
  mockTable.mockClear();
  mockList.mockReset();
  mockUseCapabilityContext.mockReturnValue({
    access: {
      email: "alice@okta.com",
      isSuperAdmin: true,
      ownership: {},
      policies: { "feedback:read": { allowed: true, filterByOwner: false } },
    },
    assumeRole: jest.fn(),
    canUsePolicy: () => true,
    error: null,
    hasOwnership: () => false,
    isLoading: false,
    isSuperAdmin: true,
    owns: () => false,
    refresh: jest.fn(),
    revertRole: jest.fn(),
  } as unknown as ReturnType<typeof useCapabilityContext>);
});

it("fetches feedback for the selected date range and agents via the Studio API client", async () => {
  mockList.mockResolvedValue({ count: 1, rows: [row()] });
  renderTab();

  const rows = await callGetData();

  expect(mockList).toHaveBeenCalledWith({
    start_date: "2026-10-01",
    end_date: "2026-10-10",
    feedback_type: undefined,
    misrouted_skills: undefined,
    skills: ["Payroll Expert"],
    time_zone: "UTC",
    limit: 100,
    offset: 0,
  });
  expect(rows).toHaveLength(1);
  expect(rows[0].question).toBe("How many PTO days do I have?");
  expect(rows[0].run_id).toBe("run-123");
  expect(rows[0].channel).toBe("studio");
});

it("shows both routed and expected agents for submitted misroutes", () => {
  const misroute = row({
    helpful: false,
    routed_skill_name: "Benefits Advisor",
    correct_skill_name: "Payroll Expert",
  });
  renderTab();
  const columns = mockTable.mock.lastCall![0].tableLayoutOptions?.columns ?? [];
  const routed = columns.find(
    (column) => column.accessorKey === "routed_skill_name",
  );
  const expected = columns.find(
    (column) => column.accessorKey === "correct_skill_name",
  );

  render(
    <>
      {routed?.Cell?.({ row: { original: misroute } })}
      {expected?.Cell?.({ row: { original: misroute } })}
    </>,
  );

  expect(screen.getByText("Benefits Advisor")).toBeVisible();
  expect(screen.getByText("Payroll Expert")).toBeVisible();
});

it("filters already-fetched rows by the free-text search box", async () => {
  mockList.mockResolvedValue({
    count: 2,
    rows: [
      row({ feedback_id: "fb-1", question: "needle question" }),
      row({ feedback_id: "fb-2", question: "unrelated question" }),
    ],
  });
  renderTab();

  const rows = await callGetData({ search: "needle" });

  expect(rows).toHaveLength(1);
  expect(rows[0].feedback_id).toBe("fb-1");
});

it("filters by helpful/not-helpful via the feedback-type filter", async () => {
  mockList.mockResolvedValue({
    count: 2,
    rows: [
      row({ feedback_id: "fb-helpful", helpful: true }),
      row({ feedback_id: "fb-not-helpful", helpful: false }),
    ],
  });
  renderTab();

  const rows = await callGetData({
    filters: [
      { id: "feedback-type", label: "Feedback type", value: ["false"] },
    ],
  });

  expect(rows).toHaveLength(1);
  expect(rows[0].feedback_id).toBe("fb-not-helpful");
});

it("filters misroutes by the expected coworker skill", async () => {
  mockList.mockResolvedValue({
    count: 2,
    rows: [
      row({
        feedback_id: "fb-payroll",
        correct_skill_id: AGENT.skill_id,
        correct_skill_name: "Payroll Expert",
      }),
      row({
        feedback_id: "fb-benefits",
        correct_skill_id: BENEFITS_AGENT.skill_id,
        correct_skill_name: "Benefits Expert",
      }),
    ],
  });
  renderTab([AGENT, BENEFITS_AGENT]);

  const rows = await callGetData({
    filters: [
      {
        id: "misrouted-skills",
        label: "Expected coworker skill",
        value: [AGENT.skill_id],
      },
    ],
  });

  expect(rows).toHaveLength(1);
  expect(rows[0].feedback_id).toBe("fb-payroll");
});

it("filters coworker skills by coworker category before querying feedback", async () => {
  mockList.mockResolvedValue({ count: 1, rows: [row()] });
  renderTab([AGENT, BENEFITS_AGENT]);

  await callGetData({
    filters: [{ id: "coworkers", label: "Coworker", value: ["Dex"] }],
  });

  expect(mockList).toHaveBeenCalledWith(
    expect.objectContaining({ skills: ["Benefits Expert"] }),
  );
});

it("shows the feedback reason, comment, and user ID columns", () => {
  const feedback = row({
    category: "inaccurate",
    detail: "The balance is outdated.",
    submitted_by_user_id: "user-42",
  });
  renderTab();
  const columns = mockTable.mock.lastCall![0].tableLayoutOptions?.columns ?? [];

  render(
    <>
      {columns
        .find((column) => column.accessorKey === "category")
        ?.Cell?.({
          row: { original: feedback },
        })}
      {columns
        .find((column) => column.accessorKey === "detail")
        ?.Cell?.({
          row: { original: feedback },
        })}
      {columns
        .find((column) => column.accessorKey === "submitted_by_user_id")
        ?.Cell?.({ row: { original: feedback } })}
    </>,
  );

  expect(screen.getByText("inaccurate")).toBeVisible();
  expect(screen.getByText("The balance is outdated.")).toBeVisible();
  expect(screen.getByText("user-42")).toBeVisible();
});

it("returns no rows and skips the request when the policy check fails", async () => {
  mockUseCapabilityContext.mockReturnValue({
    access: {
      email: "x@okta.com",
      isSuperAdmin: false,
      ownership: {},
      policies: {},
    },
    assumeRole: jest.fn(),
    canUsePolicy: () => false,
    error: null,
    hasOwnership: () => false,
    isLoading: false,
    isSuperAdmin: false,
    owns: () => false,
    refresh: jest.fn(),
    revertRole: jest.fn(),
  } as unknown as ReturnType<typeof useCapabilityContext>);
  renderTab();

  const rows = await callGetData();

  expect(rows).toEqual([]);
  expect(mockList).not.toHaveBeenCalled();
});

it("exports the currently loaded rows as a CSV download", async () => {
  mockList.mockResolvedValue({ count: 1, rows: [row()] });
  URL.createObjectURL = jest.fn(() => "blob:feedback");
  URL.revokeObjectURL = jest.fn();
  const click = jest
    .spyOn(HTMLAnchorElement.prototype, "click")
    .mockImplementation(() => undefined);

  renderTab();
  // Populate filteredRowsRef, which downloadFeedback reads from, the same way a
  // real table render cycle would.
  await callGetData();

  const downloadButton = screen.getByRole("button", {
    name: /download feedback/i,
  });
  await userEvent.click(downloadButton);

  expect(URL.createObjectURL).toHaveBeenCalledTimes(1);
  expect(click).toHaveBeenCalledTimes(1);
  expect(URL.revokeObjectURL).toHaveBeenCalledWith("blob:feedback");

  click.mockRestore();
});
